import hashlib
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Protocol
from uuid import uuid4

import boto3
import pymupdf
from botocore.config import Config

from .config import settings


class ServiceError(Exception):
    """Safe actionable message for operational failures."""


class DocumentStorageProvider(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...


class DocumentProcessingProvider(Protocol):
    def inspect(self, data: bytes, rules) -> dict: ...


def aws(service):
    return boto3.Session(
        profile_name=settings.aws_profile or None, region_name=settings.aws_region
    ).client(
        service, config=Config(connect_timeout=4, read_timeout=35, retries={"total_max_attempts": 2})
    )


class LocalStorageProvider:
    def __init__(self, root):
        self.root = Path(root).resolve()

    def path(self, key):
        if not re.fullmatch(r"(intake|quarantine)/[a-f0-9]{64}\.pdf", key):
            raise ServiceError("Invalid storage reference.")
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ServiceError("Invalid storage path.")
        return path

    def put(self, key, data):
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix("." + uuid4().hex)
        try:
            temp.write_bytes(data)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)

    def get(self, key):
        return self.path(key).read_bytes()


class S3StorageProvider:
    def put(self, key, data):
        try:
            aws("s3").put_object(
                Bucket=settings.s3_bucket_name, Key=key, Body=data, ContentType="application/pdf"
            )
        except Exception as exc:
            raise ServiceError(
                "S3 write failed. Check bucket, region, profile and PutObject access."
            ) from exc

    def get(self, key):
        try:
            response = aws("s3").get_object(Bucket=settings.s3_bucket_name, Key=key)
            with response["Body"] as stream:
                return stream.read()
        except Exception as exc:
            raise ServiceError(
                "S3 read failed. Check bucket, region, profile and GetObject access."
            ) from exc


@lru_cache
def storage() -> DocumentStorageProvider:
    return (
        LocalStorageProvider(settings.local_storage_path)
        if settings.storage_provider == "local"
        else S3StorageProvider()
    )


def read_document(location, digest=None):
    content = _read_location(location)
    if digest is not None and hashlib.sha256(content).hexdigest() != digest:
        raise ServiceError(
            "Stored PDF failed its integrity check. Restore the original version before retrying."
        )
    return content


def _read_location(location):
    kind, sep, key = location.partition(":")
    if not sep:
        return LocalStorageProvider(settings.local_storage_path).get(location)
    if kind == "local":
        return LocalStorageProvider(settings.local_storage_path).get(key)
    if kind == "s3":
        return S3StorageProvider().get(key)
    raise ServiceError("Unknown stored document provider.")


def preview_page(data, number, box=None):
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass or not 1 <= number <= len(doc):
                raise ValueError("Preview unavailable")
            page = doc[number - 1]
            if box:
                rect = pymupdf.Rect(box) & page.rect
                if not rect.is_empty:
                    page.draw_rect(
                        rect, color=(0.79, 0.48, 0.05), fill=(1, 0.82, 0.2), fill_opacity=0.2, width=1.5
                    )
            scale = min(2, 1400 / max(page.rect.width, page.rect.height, 1))
            return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
    except (RuntimeError, ValueError, pymupdf.FileDataError) as exc:
        raise ValueError("This source page cannot be previewed.") from exc


def visual_pages(data, count):
    if not count:
        return []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        images = []
        for index in range(min(count, len(doc))):
            page = doc[index]
            scale = min(1.5, 1000 / max(page.rect.width, page.rect.height, 1))
            images.append(
                page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
            )
        return images


def document_processor() -> DocumentProcessingProvider:
    return LocalPDF()


class LocalPDF:
    def inspect(self, data, rules):
        metrics = {
            "pages": 0,
            "chars": 0,
            "blank_ratio": 1.0,
            "text_density": 0.0,
            "ocr_chars": 0,
            "bytes": len(data),
        }

        def result(ok, cause, lines=None):
            return {"ok": ok, "cause": cause, "metrics": metrics, "lines": lines or []}

        if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:
            return result(False, "Missing PDF header or end marker")
        try:
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                metrics["pages"] = len(doc)
                metrics["pdf_format"] = (doc.metadata or {}).get("format")
                metrics["encrypted"] = bool(doc.needs_pass)
                metrics["repaired"] = bool(doc.is_repaired)
                if doc.needs_pass or doc.is_repaired or not 0 < len(doc) <= rules.max_pages:
                    return result(False, "Encrypted, damaged or outside page limit")
                lines = []
                blank = 0
                area = 0.0
                for page in doc:
                    area += page.rect.get_area()
                    tp = page.get_textpage()
                    if len(tp.extractText().strip()) < rules.min_chars and (
                        page.get_images() or page.get_drawings()
                    ):
                        # A white scanned sheet must not require an OCR service.
                        scale = 128 / max(page.rect.width, page.rect.height, 1)
                        thumb = page.get_pixmap(
                            matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY, alpha=False
                        )
                        if (
                            not tp.extractText().strip()
                            and min(thumb.samples, default=255) >= rules.blank_white_level
                        ):
                            blank += 1
                            continue
                        if settings.document_processor_provider == "local_ocr":
                            if page.rect.get_area() > 2_000_000:
                                return result(False, "Scanned page dimensions exceed OCR safety limit")
                            try:
                                tp = page.get_textpage_ocr(
                                    language=settings.ocr_language, full=True, dpi=150
                                )
                            except Exception as exc:
                                raise ServiceError(
                                    "OCR failed. Check Tesseract language data and retry."
                                ) from exc
                            count = len(tp.extractText().strip())
                            metrics["ocr_chars"] += count
                            if count < rules.min_ocr_chars:
                                return result(False, "OCR character yield below floor")
                        elif not tp.extractText().strip():
                            raise ServiceError(
                                "Scanned PDF needs OCR. Enable local_ocr and configure Tesseract, then retry."
                            )
                    chars = len(tp.extractText().strip())
                    blank += chars < rules.min_chars
                    metrics["chars"] += chars
                    for block in tp.extractDICT()["blocks"]:
                        for line in block.get("lines", []):
                            txt = "".join(s["text"] for s in line["spans"]).strip()
                            if txt:
                                lines.append(
                                    {
                                        "page_number": page.number + 1,
                                        "bounding_box": list(line["bbox"]),
                                        "source_text": txt,
                                    }
                                )
                    if metrics["chars"] > 180000:
                        return result(False, "Text volume exceeds safe processing limit")
                metrics.update(
                    blank_ratio=blank / len(doc), text_density=metrics["chars"] / max(area, 1)
                )
                ok = (
                    metrics["chars"] >= rules.min_chars
                    and metrics["blank_ratio"] <= rules.max_blank_ratio
                    and metrics["text_density"] >= rules.min_density
                )
                return result(
                    ok,
                    "Legible PDF" if ok else "Text yield, density or blank-page ratio outside limits",
                    lines,
                )
        except (pymupdf.FileDataError, RuntimeError, ValueError):
            return result(False, "PDF cannot be parsed")
