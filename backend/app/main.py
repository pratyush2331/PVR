import csv
import io
import json
import secrets
import time
from collections import Counter, deque
from datetime import date
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from . import db as m
from . import services as svc
from .auth import current, hashed, limit, need, password_hash, permits, verify
from .config import DATA, settings
from .contracts import CaseDetail, CasePage, Dashboard
from .evaluations import EvalOptions, Record, evaluate
from .intake_http import UploadBodyLimit
from .policy import CATEGORIES, PERMISSIONS, SCHEMAS, CategoryId, Rules, Strict
from .providers import ServiceError, preview_page, read_document
from .seed import publish
from .telemetry import context, event, requests, timed

app = FastAPI(
    title="PVR INOX ComplyIQ", version="1.0", docs_url="/api/docs", openapi_url="/api/openapi.json"
)
API = "/api/v1"
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)
app.add_middleware(UploadBodyLimit)
DB = Depends(m.db_session)


@app.middleware("http")
async def monitor(request, call_next):
    rid = m.uid()
    token = context.set({"request_id": rid})
    try:
        with timed("http"):
            if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get(
                "origin"
            ) not in [None, *origins]:
                response = JSONResponse({"detail": "Untrusted request origin."}, 403)
            else:
                response = await call_next(request)
            requests.labels(request.method, str(response.status_code)).inc()
            response.headers.update(
                {"X-Request-ID": rid, "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"}
            )
            return response
    finally:
        context.reset(token)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(
        {
            "detail": "Invalid input. "
            + "; ".join(".".join(map(str, e["loc"])) + " " + e["msg"] for e in exc.errors()[:4])
        },
        422,
    )


@app.exception_handler(IntegrityError)
@app.exception_handler(StaleDataError)
async def conflict(request, exc):
    return JSONResponse(
        {"detail": "A conflicting change or duplicate was detected. Refresh and try again."}, 409
    )


@app.exception_handler(Exception)
async def unexpected(request, exc):
    event("api", level="ERROR", error_code=type(exc).__name__)
    return JSONResponse(
        {
            "detail": str(exc)
            if isinstance(exc, ServiceError)
            else "Operation failed. Check the local operational log."
        },
        503,
    )


class Login(Strict):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class Identity(BaseModel):
    username: str
    role: str
    permissions: list[str]


def identity(db, user):
    return {"username": user.id, "role": user.role, "permissions": permits(db, user)}


@app.post(API + "/auth/login", response_model=Identity)
def login(body: Login, request: Request, response: Response, db=DB):
    limit(("login", request.client.host if request.client else "local"))
    user = db.get(m.User, body.username)
    if not user or not user.active or not verify(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect username or password.")
    raw = secrets.token_urlsafe(32)
    db.execute(delete(m.SessionToken).where(m.SessionToken.expires < time.time()))
    db.add(
        m.SessionToken(
            id=hashed(raw),
            user=user.id,
            expires=time.time() + svc.system_values(db)["session_minutes"] * 60,
        )
    )
    m.audit(db, user.id, "Signed in", user.id)
    db.commit()
    response.set_cookie(
        "comply_session",
        raw,
        max_age=svc.system_values(db)["session_minutes"] * 60,
        httponly=True,
        samesite="strict",
        secure=settings.app_env == "production",
        path="/api",
    )
    return identity(db, user)


@app.get(API + "/auth/me", response_model=Identity)
def me(user=Depends(current), db=DB):
    return identity(db, user)


@app.post(API + "/auth/logout")
def logout(request: Request, response: Response, user=Depends(current), db=DB):
    db.execute(
        delete(m.SessionToken).where(m.SessionToken.id == hashed(request.cookies["comply_session"]))
    )
    db.commit()
    response.delete_cookie("comply_session", path="/api")
    return {"signed_out": True}


@app.get(API + "/health")
def health(db=DB):
    db.execute(text("select 1"))
    return {"status": "Online", "database": m.engine.dialect.name}


@app.get(API + "/categories")
def categories(user=Depends(current)):
    return CATEGORIES


@app.get(API + "/properties")
def properties(user=Depends(need("registry")), db=DB):
    props = svc.rows(db, m.Property)
    allowed = svc.assigned(db, user)
    return [
        svc.registry(db, p) for p in props if user.role == "Compliance Administrator" or p.id in allowed
    ]


class PropertyBody(Strict):
    name: str = Field(min_length=1, max_length=200)
    address: str = Field(min_length=1, max_length=400)
    locality: str = Field(min_length=1, max_length=160)
    city: str = Field(min_length=1, max_length=160)
    state: str = Field(min_length=1, max_length=160)
    region: str = Field(min_length=1, max_length=100)
    entity: str = Field(min_length=1, max_length=200)
    aliases: list[str] = Field(default_factory=list, max_length=30)
    version: int = Field(0, ge=0)


@app.put(API + "/properties/{code}")
def save_property(code: str, body: PropertyBody, user=Depends(need("configure")), db=DB):
    import re

    if not re.fullmatch("[A-Za-z0-9_-]{1,40}", code):
        raise HTTPException(422, "Invalid property code.")
    p = db.get(m.Property, code)
    before = svc.registry(db, p) if p else None
    if body.version != (p.version if p else 0):
        raise HTTPException(409, "Property version changed.")
    details = body.model_dump(exclude={"aliases", "version"})
    if not p:
        p = m.Property(id=code, details=details, version=1)
        db.add(p)
        db.flush()
    else:
        p.details = {**p.details, **details}
        p.version += 1
    db.execute(delete(m.Alias).where(m.Alias.property == code))
    db.add_all([m.Alias(property=code, name=v.strip()) for v in body.aliases if v.strip()])
    db.flush()
    after = svc.registry(db, p)
    m.audit(db, user.id, "Registry published", code, before=before, after=after)
    db.commit()
    return after


@app.post(API + "/documents", response_model=CaseDetail)
def upload(
    file: UploadFile = File(),
    property: str = Form(),
    category: CategoryId = Form(),
    case_id: str | None = Form(None),
    synthetic: bool = Form(False),
    user=Depends(need("submit")),
    db=DB,
):
    limit(("upload", user.id), 30)
    data = file.file.read(100 * 1024**2 + 1)
    if len(data) > 100 * 1024**2:
        raise HTTPException(
            413, "The transport limit is 100 MiB per file. Split the submission before uploading."
        )
    with timed("upload"):
        return svc.detail(
            db, svc.submit(db, user, property, category, data, file.filename, case_id, synthetic)
        )


@app.get(API + "/cases/{cid}", response_model=CaseDetail)
def case_detail(cid: str, run: str | None = None, user=Depends(need("cases")), db=DB):
    return svc.detail(db, svc.access(db, user, cid), run)


@app.get(API + "/cases/{cid}/source")
def source(cid: str, run: str | None = None, user=Depends(need("cases")), db=DB):
    item = svc.detail(db, svc.access(db, user, cid), run)
    doc = db.get(m.Document, item["document"]["id"])
    return Response(
        read_document(doc.location, doc.digest),
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="certificate.pdf"',
            "Content-Security-Policy": "sandbox",
        },
    )


@app.get(API + "/cases/{cid}/preview")
def preview(
    cid: str,
    page: int = Query(1, ge=1, le=100),
    run: str | None = None,
    field: str = "",
    user=Depends(need("cases")),
    db=DB,
):
    item = svc.detail(db, svc.access(db, user, cid), run)
    doc = db.get(m.Document, item["document"]["id"])
    evidence = item["fields"].get(field, {}).get("evidence") or {}
    box = evidence.get("bounding_box") if evidence.get("page_number") == page else None
    data = read_document(doc.location, doc.digest)
    try:
        return Response(preview_page(data, page, box), media_type="image/png")
    except ValueError as exc:
        raise HTTPException(422, "This source page cannot be previewed.") from exc


@app.post(API + "/cases/{cid}/retry", response_model=CaseDetail)
def retry(cid: str, user=Depends(need("cases")), db=DB):
    return svc.detail(db, svc.retry(db, user, svc.access(db, user, cid)))


class Decision(Strict):
    action: Literal["Approve", "Reject", "Override", "Return"]
    reason: str = Field(min_length=3, max_length=1000, pattern=r"\S")
    run: str
    previous: str


@app.post(API + "/cases/{cid}/reviews", response_model=CaseDetail)
def decide(cid: str, body: Decision, user=Depends(need("review")), db=DB):
    case = svc.access(db, user, cid)
    if (
        case.current_run != body.run
        or case.status != body.previous
        or case.status in ("Processing", "Processing error", "Received")
    ):
        raise HTTPException(409, "Refresh the case and inspect the latest completed run.")
    if body.action == "Approve" and case.status != "Validated":
        raise HTTPException(
            409, "Approval requires validation. Use a justified override for an exception."
        )
    if body.action == "Override" and case.status not in ("Rejected", "Manual review", "Returned"):
        raise HTTPException(409, "Only an exception can be overridden.")
    before = {"status": case.status, "reason": case.reason}
    case.status = {
        "Approve": "Approved",
        "Override": "Approved",
        "Reject": "Rejected",
        "Return": "Returned",
    }[body.action]
    if case.status == before["status"] and body.action != "Reject":
        raise HTTPException(409, "Decision already recorded.")
    case.reason = (
        (case.reason if case.reason in ("RC-BLANK", "RC-CATEGORY", "RC-PROPERTY") else "RC-REVIEW")
        if case.status in ("Rejected", "Returned")
        else None
    )
    case.updated = m.now()
    run = db.get(m.Run, body.run)
    decision = {
        **body.model_dump(),
        "before": before,
        "after": {"status": case.status, "reason": case.reason},
        "release": run.snapshot["release"],
        "registry_version": run.snapshot["property"]["version"],
        "evidence_document": db.get(m.Version, run.version).document,
    }
    db.add(m.Review(case=cid, run=body.run, actor=user.id, decision=decision))
    if case.status == "Rejected":
        db.add(m.Rejection(run=body.run, reason=case.reason, message=body.reason))
    m.audit(db, user.id, body.action, cid, decision=decision)
    db.commit()
    return svc.detail(db, case)


class Filters(Strict):
    q: str = ""
    property: str = ""
    category: str = ""
    region: str = ""
    status: str = ""
    quarter: str = ""
    expiry: str = ""
    population: Literal["all", "demo", "actual"] = "all"
    expiry_from: date | None = None
    expiry_to: date | None = None
    sort: Literal["updated", "created", "property", "status", "until"] = "updated"
    descending: bool = True
    page: int = Field(1, ge=1)
    size: int = Field(25, ge=1, le=200)


def filtered(db, user, f):
    result = []
    for case in db.scalars(svc.scoped(db, user)):
        item = svc.summary(db, case)
        if any(
            getattr(f, k) and item[k] != getattr(f, k)
            for k in ("property", "category", "region", "status", "quarter")
        ):
            continue
        if (
            f.expiry
            and item["validity"] != f.expiry
            or f.population != "all"
            and item["synthetic"] != (f.population == "demo")
        ):
            continue
        if (
            f.expiry_from
            and (item["until"] or "") < str(f.expiry_from)
            or f.expiry_to
            and (not item["until"] or item["until"] > str(f.expiry_to))
        ):
            continue
        if (
            f.q.casefold()
            not in " ".join(
                str(item[k] or "")
                for k in ("id", "property_name", "property", "number", "category", "reason")
            ).casefold()
        ):
            continue
        result.append(item)
    return sorted(result, key=lambda i: i[f.sort] or "", reverse=f.descending)


def paged(items, f):
    return {
        "items": items[(f.page - 1) * f.size : f.page * f.size],
        "total": len(items),
        "page": f.page,
        "size": f.size,
    }


@app.get(API + "/cases", response_model=CasePage)
def case_list(f: Annotated[Filters, Query()], user=Depends(need("cases")), db=DB):
    return paged(filtered(db, user, f), f)


@app.get(API + "/rejections", response_model=CasePage)
def rejections(f: Annotated[Filters, Query()], user=Depends(need("cases")), db=DB):
    return paged([c for c in filtered(db, user, f) if c["status"] in ("Rejected", "Returned")], f)


@app.get(API + "/expiry", response_model=CasePage)
def expiry(f: Annotated[Filters, Query()], user=Depends(need("cases")), db=DB):
    return paged(
        [c for c in filtered(db, user, f) if c["until"] and c["status"] in ("Validated", "Approved")], f
    )


@app.get(API + "/reports/export")
def export(f: Annotated[Filters, Query()], user=Depends(need("export")), db=DB):
    output = io.StringIO()
    keys = "id property property_name category quarter number until validity status reason synthetic".split()
    writer = csv.writer(output)
    writer.writerow(keys)
    for record in filtered(db, user, f):
        writer.writerow(
            [
                (
                    "'" + v
                    if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r"))
                    else v
                )
                for k in keys
                for v in [record[k]]
            ]
        )
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=compliance-report.csv"},
    )


@app.get(API + "/dashboard", response_model=Dashboard)
def dashboard(f: Annotated[Filters, Query()], user=Depends(need("cases")), db=DB):
    items = filtered(db, user, f)

    def count(k):
        return dict(Counter(i[k] for i in items))

    outcomes = Counter((i["reason"] if i["status"] == "Rejected" else i["status"]) for i in items)

    def shares(key):
        return [
            {
                "name": v,
                "total": n,
                "validated": sum(
                    i[key] == v and i["status"] in ("Validated", "Approved") for i in items
                ),
            }
            for v, n in count(key).items()
        ]

    latest = db.scalar(select(m.Evaluation).order_by(m.Evaluation.created.desc()).limit(1))
    horizons = Counter()
    for i in items:
        if i["until"] and i["status"] in ("Validated", "Approved"):
            days = (date.fromisoformat(i["until"]) - date.today()).days
            horizons[
                "Expired"
                if days < 0
                else "0–30 days"
                if days <= 30
                else "31–60 days"
                if days <= 60
                else "61–90 days"
                if days <= 90
                else "Beyond 90 days"
            ] += 1
    runs = [
        r
        for i in items
        for v in svc.rows(db, m.Version, case=i["id"])
        for r in svc.rows(db, m.Run, version=v.id)
    ]
    return {
        "total": len(items),
        "processed": len(runs),
        "demo": sum(i["synthetic"] for i in items),
        "benchmark": latest.result["metrics"] if latest else {},
        "benchmark_synthetic": latest.result["synthetic"] if latest else None,
        "straight_through": sum(r.outcome["status"] in ("Validated", "Rejected") for r in runs)
        / len(runs)
        if runs
        else None,
        "outcomes": outcomes,
        "categories": shares("category"),
        "properties": shares("property_name"),
        "quarters": sorted(shares("quarter"), key=lambda x: x["name"]),
        "expiry": horizons,
        "recent": items[:6],
    }


@app.get(API + "/configuration")
def configuration(user=Depends(need("configure")), db=DB):
    item = svc.release(db)
    return {
        "version": item.id,
        "rules": Rules(**item.rules).model_dump(),
        "schemas": {s.category: s.fields for s in svc.rows(db, m.Schema, release=item.id)},
        "mappings": {s.category: s.detected for s in svc.rows(db, m.Mapping, release=item.id)},
        "reasons": Rules(**item.rules).messages,
    }


class ConfigBody(Strict):
    version: str
    rules: Rules
    schemas: dict[CategoryId, dict[str, str]]
    mappings: dict[CategoryId, CategoryId]
    justification: str = Field(min_length=3, max_length=500)


@app.post(API + "/configuration")
def configure(body: ConfigBody, user=Depends(need("configure")), db=DB):
    if body.version != svc.release(db).id:
        raise HTTPException(409, "Refresh and review the latest release.")
    if (
        set(body.schemas) != set(CATEGORIES)
        or set(body.mappings) != set(CATEGORIES)
        or set(body.mappings.values()) != set(CATEGORIES)
    ):
        raise HTTPException(422, "Supply all four schemas and a one-to-one mapping.")
    for cat, labels in body.schemas.items():
        if (
            not set(SCHEMAS[cat]) <= set(labels)
            or len(labels) > 40
            or any(not k.isidentifier() or len(k) > 60 or not v.strip() for k, v in labels.items())
        ):
            raise HTTPException(422, "Keep required fields and use valid field identifiers and labels.")
    item = publish(db, body.rules.model_dump(), body.schemas, body.mappings)
    m.audit(
        db,
        user.id,
        "Configuration released",
        item.id,
        before=body.version,
        after=item.id,
        reason=body.justification,
    )
    db.commit()
    return configuration(user, db)


@app.get(API + "/audit")
def audit(f: Annotated[Filters, Query()], user=Depends(need("audit")), db=DB):
    events = [
        {
            "actor": a.actor,
            "action": a.action,
            "entity": a.entity,
            "timestamp": a.created,
            "details": a.details,
        }
        for a in db.scalars(select(m.Audit).order_by(m.Audit.created.desc()))
    ]
    return paged([a for a in events if f.q.casefold() in str(a).casefold()], f)


@app.get(API + "/roles")
def roles(user=Depends(need("users"))):
    return PERMISSIONS


@app.get(API + "/users")
def users(user=Depends(need("users")), db=DB):
    return [
        {"username": u.id, "role": u.role, "active": u.active, "properties": svc.assigned(db, u)}
        for u in svc.rows(db, m.User)
    ]


class UserBody(Strict):
    role: str
    password: str | None = Field(None, min_length=10, max_length=256)
    active: bool = True
    properties: list[str]


@app.put(API + "/users/{username}")
def update_user(username: str, body: UserBody, user=Depends(need("users")), db=DB):
    if (
        username == user.id
        or not username.isidentifier()
        or len(username) > 64
        or body.role not in PERMISSIONS
        or any(not db.get(m.Property, p) for p in body.properties)
    ):
        raise HTTPException(
            422,
            "Check username, role and property codes. Use a separate administrator to edit your account.",
        )
    target = db.get(m.User, username)
    before = (
        {"role": target.role, "active": target.active, "properties": svc.assigned(db, target)}
        if target
        else None
    )
    if not target and not body.password:
        raise HTTPException(422, "Supply a password for the new account.")
    if not target:
        target = m.User(id=username)
        db.add(target)
    target.role, target.active = body.role, body.active
    if body.password:
        target.password_hash = password_hash(body.password)
    db.flush()
    db.execute(delete(m.Assignment).where(m.Assignment.user == username))
    db.execute(delete(m.SessionToken).where(m.SessionToken.user == username))
    db.add_all([m.Assignment(user=username, property=p) for p in set(body.properties)])
    m.audit(
        db,
        user.id,
        "User updated",
        username,
        before=before,
        after=body.model_dump(exclude={"password"}),
    )
    db.commit()
    return {"username": username}


@app.get(API + "/evaluations/datasets")
def datasets(user=Depends(need("evaluate")), db=DB):
    return [
        {
            "id": d.id,
            "name": d.name,
            "synthetic": d.synthetic,
            "count": len(d.records),
            "records": d.records,
        }
        for d in svc.rows(db, m.Dataset)
    ]


class DatasetBody(Strict):
    name: str = Field(min_length=1, max_length=100)
    synthetic: bool
    records: list[Record] = Field(min_length=1, max_length=500)


@app.post(API + "/evaluations/datasets")
def new_dataset(body: DatasetBody, user=Depends(need("evaluate")), db=DB):
    if any(
        not db.get(m.Document, r.document_id) or not db.get(m.Property, r.property)
        for r in body.records
    ):
        raise HTTPException(422, "Each benchmark needs a stored document and registered property.")
    data = m.Dataset(**body.model_dump())
    db.add(data)
    db.flush()
    m.audit(db, user.id, "Benchmark dataset registered", data.id)
    db.commit()
    return {"id": data.id}


@app.post(API + "/evaluations/datasets/{did}/run")
def run_eval(did: str, body: EvalOptions, user=Depends(need("evaluate")), db=DB):
    d = db.get(m.Dataset, did)
    if not d:
        raise HTTPException(404, "Dataset unavailable.")
    return {"id": evaluate(db, d, user.id, body).id}


@app.get(API + "/evaluations/runs")
def eval_runs(user=Depends(need("evaluate")), db=DB):
    return [
        {"id": r.id, "dataset": r.dataset, "created": r.created, **r.result}
        for r in db.scalars(select(m.Evaluation).order_by(m.Evaluation.created.desc()))
    ]


@app.get(API + "/observability")
def operations(user=Depends(need("operations")), db=DB):
    def tail(name):
        path = DATA / (name + ".jsonl")
        if not path.exists():
            return []
        with path.open(encoding="utf8") as f:
            return [json.loads(line) for line in reversed(deque(f, maxlen=80))]

    from prometheus_client import REGISTRY

    def total(metric):
        return round(
            sum(s.value for family in REGISTRY.collect() for s in family.samples if s.name == metric), 3
        )

    http = total("compliance_http_requests_total")
    http_errors = sum(
        s.value
        for f in REGISTRY.collect()
        for s in f.samples
        if s.name == "compliance_http_requests_total" and int(s.labels["status"]) >= 400
    )
    aggregate = {
        "API requests": http,
        "API error rate": f"{http_errors / max(http, 1):.1%}",
        "Model calls": total("compliance_model_calls_total"),
        "Model tokens": total("compliance_model_tokens_total"),
        "Agent retries": total("compliance_retries_total"),
        "Processing failures": total("compliance_errors_total"),
    }
    return {
        "summary": aggregate,
        "health": health(db),
        "provider": settings.llm_provider,
        "storage": settings.storage_provider,
        "processor": settings.document_processor_provider,
        **svc.system_values(db),
        "logs": tail("operations"),
        "traces": tail("traces"),
    }


class SystemSettings(Strict):
    max_upload_mb: int = Field(ge=1, le=100)
    session_minutes: int = Field(ge=1, le=1440)
    reason: str = Field(min_length=3, max_length=500)


@app.put(API + "/system/settings")
def save_system(body: SystemSettings, user=Depends(need("operations")), db=DB):
    before = svc.system_values(db)
    item = db.get(m.SystemConfig, "local")
    if not item:
        item = m.SystemConfig(id="local")
        db.add(item)
    item.values = body.model_dump(exclude={"reason"})
    m.audit(
        db,
        user.id,
        "System settings updated",
        "local",
        before=before,
        after=item.values,
        reason=body.reason,
    )
    db.commit()
    return item.values


@app.get(API + "/metrics")
def metrics(user=Depends(need("operations"))):
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
