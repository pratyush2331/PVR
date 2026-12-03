import hashlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter

from fastapi import HTTPException
from sqlalchemy import select

from . import db as m
from .config import settings
from .policy import Rules, quarter, validity
from .providers import ServiceError, document_processor, read_document, storage
from .telemetry import context, event, timed
from .workflow import build_graph, inspect_intake, outcome


def rows(db, model, **filters):
    return list(db.scalars(select(model).filter_by(**filters)))


def registry(db, p):
    return {
        "code": p.id,
        **p.details,
        "version": p.version,
        "aliases": [a.name for a in rows(db, m.Alias, property=p.id)],
    }


def assigned(db, user):
    return [x.property for x in rows(db, m.Assignment, user=user.id)]


def scoped(db, user):
    q = select(m.Case)
    if user.role == "Cinema Manager":
        q = q.where(m.Case.owner == user.id, m.Case.property.in_(assigned(db, user)))
    if user.role == "Regional Head":
        q = q.where(m.Case.property.in_(assigned(db, user)))
    return q


def access(db, user, cid):
    case = db.scalar(scoped(db, user).where(m.Case.id == cid))
    if not case:
        raise HTTPException(404, "Case unavailable.")
    return case


def system_values(db):
    value = db.get(m.SystemConfig, "local")
    return (
        value.values
        if value
        else {"max_upload_mb": settings.max_upload_mb, "session_minutes": settings.session_minutes}
    )


def release(db):
    return db.scalar(select(m.Release).order_by(m.Release.created.desc()).limit(1))


def snapshot(db, prop, category):
    config = release(db)
    if not config:
        raise HTTPException(503, "Initialize the registry and publish a configuration.")
    schema = db.scalar(select(m.Schema).filter_by(release=config.id, category=category))
    if not schema:
        raise HTTPException(422, "Category has no published schema.")
    return {
        "property": registry(db, prop),
        "category": category,
        "release": config.id,
        "fields": schema.fields,
        "rules": Rules(**config.rules).model_dump(),
        "mapping": {x.category: x.detected for x in rows(db, m.Mapping, release=config.id)},
        "llm_provider": settings.llm_provider,
        "model": settings.llm_model_id if settings.llm_provider == "bedrock" else "fixture-reader-v1",
        "max_upload_mb": system_values(db)["max_upload_mb"],
        "processor": settings.document_processor_provider,
        "prompts": ["classifier-v1", "extractor-v1", "normalizer-v1"],
    }


def run_case(db, case, version, data, snap, actor, preflight=None):
    doc = db.get(m.Document, version.document)
    run = m.Run(
        version=version.id,
        snapshot=snap,
        outcome=outcome("Processing", message="Processing certificate."),
    )
    db.add(run)
    db.flush()
    case.current_run = run.id
    case.status = "Processing"
    case.reason = None
    case.updated = m.now()
    m.audit(db, actor, "Processing started", case.id, run=run.id, version=version.id)
    db.commit()
    token = context.set({**context.get(), "run_id": run.id, "document_id": doc.id})
    try:
        with timed("document_processing"):
            state = build_graph().invoke(
                {
                    "data": data,
                    "filename": doc.filename,
                    "snapshot": snap,
                    "steps": [],
                    "intake_info": preflight or {},
                }
            )
            if state["reason"] == "RC-BLANK" and "quarantine/" not in doc.location:
                key = "quarantine/" + doc.digest + ".pdf"
                storage().put(key, data)
                doc.location = settings.storage_provider + ":" + key
            with timed("persistence"):
                for step in state["steps"]:
                    db.add(m.Gate(run=run.id, step=step["step"], result=step))
                fields = state.get("attributes", {})
                for name, value in fields.items():
                    db.add(m.Attribute(run=run.id, name=name, result=value))
                if "match" in state:
                    db.add(m.Match(run=run.id, result=state["match"]))
                run.outcome = {k: state[k] for k in ("status", "reason", "message")}
                run.outcome = {
                    **run.outcome,
                    "number": fields.get("number", {}).get("value"),
                    "until": fields.get("until", {}).get("value"),
                    "classification": state.get("classification"),
                }
                case.status, case.reason = state["status"], state["reason"]
                if case.status == "Rejected":
                    db.add(m.Rejection(run=run.id, reason=case.reason, message=state["message"]))
                case.updated = m.now()
                m.audit(
                    db,
                    actor,
                    "Validation completed",
                    case.id,
                    run=run.id,
                    after=run.outcome,
                    release=snap["release"],
                )
                db.commit()
    except Exception as exc:
        db.rollback()
        if case.current_run != run.id:
            raise HTTPException(409, "Another version was processed.") from exc
        run.outcome = outcome(
            "Processing error", "RC-SERVICE", str(exc) if isinstance(exc, ServiceError) else None
        )
        case.status, case.reason = "Processing error", "RC-SERVICE"
        m.audit(db, actor, "Processing failed", case.id, run=run.id, error=type(exc).__name__)
        db.commit()
        event("processing", level="ERROR", error_code=type(exc).__name__)
    finally:
        context.reset(token)
    return case


def submit(db, user, property_id, category, data, filename, case_id=None, synthetic=False, day=None):
    prop = db.get(m.Property, property_id)
    if not prop or property_id not in assigned(db, user):
        raise HTTPException(403, "Select an assigned cinema property.")
    snap = snapshot(db, prop, category)
    fiscal = quarter(day or date.today(), Rules(**snap["rules"]))
    case = access(db, user, case_id) if case_id else None
    if case and (case.status not in ("Rejected", "Returned", "Manual review", "Processing error")):
        raise HTTPException(409, "Select the original case category and property for a correction.")
    digest = hashlib.sha256(data).hexdigest()
    doc = db.scalar(select(m.Document).filter_by(digest=digest))
    declaration_changed = bool(case and (case.property != property_id or case.category != category))
    reuse = bool(
        doc
        and declaration_changed
        and any(v.document == doc.id for v in rows(db, m.Version, case=case.id))
    )
    if doc and not reuse:
        raise HTTPException(
            409,
            "This file has already been submitted. Inspect the existing case or upload a corrected PDF.",
        )
    if not case:
        existing = db.scalar(
            select(m.Case).filter_by(property=property_id, category=category, quarter=fiscal)
        )
        if existing:
            raise HTTPException(
                409,
                "A case already exists for this property, category and quarter. Open its workbench to submit a correction.",
            )
        case = m.Case(
            id="CC-" + m.uid()[:10].upper(),
            property=property_id,
            category=category,
            owner=user.id,
            quarter=fiscal,
            status="Received",
            synthetic=synthetic,
        )
        db.add(case)
        db.flush()
    # Document storage precedes the DB reference. Content-addressed writes are retry-safe.
    if case_id:
        case.synthetic = synthetic
    snap["synthetic"] = case.synthetic
    snap["matching_algorithm"] = "sorted-token-sequence-v1"
    if declaration_changed:
        before = {"property": case.property, "category": case.category}
        case.property, case.category = property_id, category
        m.audit(
            db,
            user.id,
            "Declaration corrected",
            case.id,
            before=before,
            after={"property": property_id, "category": category},
        )
    if reuse:
        version = m.Version(case=case.id, document=doc.id, actor=user.id)
        db.add(version)
        db.flush()
        return run_case(db, case, version, data, snap, user.id)
    start = perf_counter()
    try:
        with timed("intake_inspection"):
            preflight = inspect_intake(document_processor(), data, filename or "", snap)
    except ServiceError as exc:
        preflight = {"error": str(exc)}
    except Exception as exc:
        preflight = {"error": "PDF inspection failed. Check the document processor and retry."}
        event("intake_inspection", level="ERROR", error_code=type(exc).__name__)
    preflight["inspection_ms"] = round((perf_counter() - start) * 1000, 2)
    destination = "quarantine" if preflight.get("ok") is False else "intake"
    key = f"{destination}/{digest}.pdf"
    try:
        storage().put(key, data)
    except (ServiceError, OSError) as exc:
        raise HTTPException(
            503, "Document could not be stored. Check storage configuration and submit again."
        ) from exc
    doc = m.Document(
        location=settings.storage_provider + ":" + key,
        filename=Path(filename or "upload").name[:180],
        size=len(data),
        digest=digest,
    )
    db.add(doc)
    db.flush()
    version = m.Version(case=case.id, document=doc.id, actor=user.id)
    db.add(version)
    db.flush()
    m.audit(db, user.id, "Certificate uploaded", case.id, version=version.id, sha256=digest)
    return run_case(db, case, version, data, snap, user.id, preflight)


def retry(db, user, case):
    if case.status == "Processing":
        if datetime.now(timezone.utc) - datetime.fromisoformat(case.updated) < timedelta(minutes=10):
            raise HTTPException(409, "Processing is in progress.")
    elif case.status != "Processing error":
        raise HTTPException(409, "Only interrupted or failed runs can be retried.")
    run = db.get(m.Run, case.current_run)
    version = db.get(m.Version, run.version)
    doc = db.get(m.Document, version.document)
    return run_case(
        db,
        case,
        version,
        read_document(doc.location, doc.digest),
        snapshot(db, db.get(m.Property, case.property), case.category),
        user.id,
    )


def summary(db, case):
    run = db.get(m.Run, case.current_run)
    result = run.outcome
    return {
        "id": case.id,
        "property": case.property,
        "property_name": run.snapshot["property"]["name"],
        "region": run.snapshot["property"]["region"],
        "category": case.category,
        "quarter": case.quarter,
        "owner": case.owner,
        "status": case.status,
        "automated": result["status"],
        "reason": case.reason,
        "number": result.get("number"),
        "until": result.get("until"),
        "validity": validity(result.get("until"), run.snapshot["rules"]["near_days"]),
        "created": case.created,
        "updated": case.updated,
        "synthetic": case.synthetic,
        "run": run.id,
    }


def detail(db, case, run_id=None):
    versions = rows(db, m.Version, case=case.id)
    runs = list(
        db.scalars(
            select(m.Run)
            .where(m.Run.version.in_([v.id for v in versions]))
            .order_by(m.Run.created.desc())
        )
    )
    run = next((r for r in runs if r.id == (run_id or case.current_run)), None)
    if not run:
        raise HTTPException(404, "Run unavailable.")
    version = db.get(m.Version, run.version)
    doc = db.get(m.Document, version.document)
    gates = sorted(
        rows(db, m.Gate, run=run.id),
        key=lambda g: [
            "intake",
            "classification",
            "conformance",
            "extraction",
            "normalization",
            "property_match",
            "status_assignment",
        ].index(g.step),
    )
    matches = rows(db, m.Match, run=run.id)
    return {
        **summary(db, case),
        "selected_category": run.snapshot["category"],
        "selected_property": run.snapshot["property"]["code"],
        "selected_run": run.id,
        "runs": [{"id": r.id, "created": r.created, "status": r.outcome["status"]} for r in runs],
        "snapshot": run.snapshot,
        "outcome": run.outcome,
        "document": {"id": doc.id, "filename": doc.filename, "digest": doc.digest, "size": doc.size},
        "steps": [g.result for g in gates],
        "fields": {a.name: a.result for a in rows(db, m.Attribute, run=run.id)},
        "match": matches[0].result if matches else None,
        "audit": [
            {"actor": a.actor, "action": a.action, "at": a.created, "details": a.details}
            for a in sorted(rows(db, m.Audit, entity=case.id), key=lambda a: a.created)
        ],
    }
