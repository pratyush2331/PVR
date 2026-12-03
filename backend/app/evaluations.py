from collections import defaultdict
from datetime import date
from difflib import SequenceMatcher
from typing import Annotated, Literal

from pydantic import Field, field_validator

from . import db as m
from .policy import CategoryId, Strict
from .providers import read_document
from .services import snapshot
from .telemetry import context, timed
from .workflow import build_graph

TARGETS = {
    "classification": 0.95,
    "blank_detection": 0.95,
    "extraction": 0.95,
    "property_matching": 0.9,
    "straight_through": 0.75,
    "outcome_coverage": 1.0,
    "rejection_completeness": 1.0,
    "processing_completeness": 1.0,
    "traceability": 1.0,
}


class Expected(Strict):
    category: CategoryId | None
    attributes: dict[str, str | None] = Field(default_factory=dict)
    property_code: str | None = None
    property_verdict: Literal["MATCH", "PARTIAL_MATCH", "MISMATCH"] | None = None
    status: Literal["Validated", "Rejected", "Manual review"]
    reason: str | None = None


class Record(Strict):
    document_id: str
    property: str
    declared: CategoryId
    expected: Expected


class EvalOptions(Strict):
    casefold: bool = True
    text_similarity: float = Field(1, gt=0, le=1)
    date_tolerance_days: int = Field(0, ge=0, le=365)
    targets: dict[str, Annotated[float, Field(ge=0, le=1)]] = Field(
        default_factory=lambda: TARGETS.copy()
    )

    @field_validator("targets")
    @classmethod
    def known_targets(cls, value):
        if not set(value) <= set(TARGETS):
            raise ValueError("Unknown benchmark target.")
        return {**TARGETS, **value}


def equivalent(a, b, k, options):
    if a is None or b is None:
        return a == b
    if k in ("issued", "until"):
        try:
            return (
                abs((date.fromisoformat(a) - date.fromisoformat(b)).days) <= options.date_tolerance_days
            )
        except ValueError:
            return False

    def clean(s):
        return " ".join((s.casefold() if options.casefold else s).split())

    return SequenceMatcher(None, clean(a), clean(b)).ratio() >= options.text_similarity


def evaluate(db, dataset, actor, options=None):
    options = options or EvalOptions()
    counts = defaultdict(lambda: [0, 0])
    reports = []
    graph = build_graph()
    eid = m.uid()
    for raw in dataset.records:
        record = Record.model_validate(raw)
        exp = record.expected
        doc = db.get(m.Document, record.document_id)
        diffs = []

        def measure(metric, ok, field=None, expected=None, actual=None):
            counts[metric][0] += int(ok)
            counts[metric][1] += 1
            if not ok:
                diffs.append({"check": field or metric, "expected": expected, "actual": actual})

        result = {}
        token = context.set({**context.get(), "evaluation_id": eid, "document_id": record.document_id})
        snap = {}
        try:
            snap = snapshot(db, db.get(m.Property, record.property), record.declared)
            data = read_document(doc.location, doc.digest)
            with timed("evaluation_record"):
                result = graph.invoke(
                    {"data": data, "filename": doc.filename, "snapshot": snap, "steps": []}
                )
            traceable = bool(result["steps"]) and all(
                f["evidence"] for f in result.get("attributes", {}).values() if f["value"]
            )
        except Exception as exc:
            traceable = False
            diffs.append({"check": "processing", "actual": type(exc).__name__})
        finally:
            context.reset(token)
        status = result.get("status")
        reason = result.get("reason")
        cat = result.get("classification", {}).get("certificate_type")
        measure(
            "classification",
            reason == "RC-BLANK" if exp.reason == "RC-BLANK" else cat == exp.category,
            "category",
            exp.category,
            cat,
        )
        if exp.reason == "RC-BLANK":
            measure("blank_detection", reason == "RC-BLANK")
        for k, v in exp.attributes.items():
            actual = result.get("attributes", {}).get(k, {}).get("value")
            measure(
                "extraction",
                k in result.get("attributes", {}) and equivalent(actual, v, k, options),
                k,
                v,
                actual,
            )
        if exp.property_verdict:
            actual = result.get("match", {}).get("verdict")
            identity_ok = exp.property_code is None or (
                (exp.property_code == record.property) == (actual == "MATCH")
            )
            measure(
                "property_matching",
                identity_ok and actual == exp.property_verdict,
                "property_verdict",
                exp.property_verdict,
                actual,
            )
        measure("processing_completeness", status in ("Validated", "Rejected", "Manual review"))
        measure("outcome_coverage", status == "Validated" or status == "Rejected" and bool(reason))
        measure("straight_through", status in ("Validated", "Rejected"))
        if status == "Rejected":
            measure("rejection_completeness", reason in ("RC-BLANK", "RC-CATEGORY", "RC-PROPERTY"))
        measure("traceability", traceable)
        if (exp.status, exp.reason) != (status, reason):
            diffs.append(
                {"check": "decision", "expected": [exp.status, exp.reason], "actual": [status, reason]}
            )
        reports.append(
            {
                "expected": exp.model_dump(),
                "predicted_fields": {k: f["value"] for k, f in result.get("attributes", {}).items()},
                "predicted_category": cat,
                "property_verdict": result.get("match", {}).get("verdict"),
                "steps": result.get("steps", []),
                "document_id": record.document_id,
                "declared": record.declared,
                "status": status,
                "reason": reason,
                "differences": diffs,
                "release": snap.get("release"),
                "model": snap.get("model"),
                "prompts": snap.get("prompts"),
                "registry_version": snap.get("property", {}).get("version"),
            }
        )
    metrics = {
        k: {
            "correct": counts[k][0],
            "total": counts[k][1],
            "value": counts[k][0] / counts[k][1] if counts[k][1] else None,
            "target": options.targets.get(k),
        }
        for k in TARGETS
    }
    run = m.Evaluation(
        id=eid,
        dataset=dataset.id,
        result={
            "metrics": metrics,
            "records": reports,
            "options": options.model_dump(),
            "synthetic": dataset.synthetic,
        },
    )
    db.add(run)
    db.flush()
    m.audit(db, actor, "Benchmark executed", run.id, dataset=dataset.id)
    db.commit()
    return run
