from typing import Any

from pydantic import BaseModel


class CaseSummary(BaseModel):
    id: str
    property: str
    property_name: str
    region: str
    category: str
    quarter: str
    owner: str
    status: str
    automated: str
    reason: str | None
    number: str | None
    until: str | None
    validity: str
    created: str
    updated: str
    synthetic: bool
    run: str


class RunSummary(BaseModel):
    id: str
    created: str
    status: str


class StepResult(BaseModel):
    step: str
    state: str
    duration_ms: float
    details: dict[str, Any]


class SourceDocument(BaseModel):
    id: str
    filename: str
    digest: str
    size: int


class CaseDetail(CaseSummary):
    selected_category: str
    selected_property: str
    selected_run: str
    runs: list[RunSummary]
    snapshot: dict[str, Any]
    outcome: dict[str, Any]
    document: SourceDocument
    steps: list[StepResult]
    fields: dict[str, Any]
    match: dict[str, Any] | None
    audit: list[dict[str, Any]]


class CasePage(BaseModel):
    items: list[CaseSummary]
    total: int
    page: int
    size: int


class Share(BaseModel):
    name: str
    total: int
    validated: int


class Dashboard(BaseModel):
    total: int
    processed: int
    demo: int
    benchmark: dict[str, Any]
    benchmark_synthetic: bool | None
    straight_through: float | None
    outcomes: dict[str, int]
    categories: list[Share]
    properties: list[Share]
    quarters: list[Share]
    expiry: dict[str, int]
    recent: list[CaseSummary]
