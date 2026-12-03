from time import perf_counter

from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from .agents import BedrockLLMProvider, Classifier, Extractor, MockLLMProvider, Normalizer
from .config import settings
from .policy import MESSAGES, Rules, match_property
from .providers import ServiceError, document_processor, visual_pages
from .telemetry import event, failures, timed


class State(TypedDict, total=False):
    data: bytes
    filename: str
    snapshot: dict
    steps: list
    intake_info: dict
    lines: list
    classification: dict
    attributes: dict
    match: dict
    normalized: dict
    status: str
    reason: str | None
    message: str


def outcome(status, reason=None, message=None):
    return {
        "status": status,
        "reason": reason,
        "message": message or MESSAGES.get(reason, "Ready for regional approval."),
    }


def inspect_intake(processor, data, filename, snapshot):
    if len(data) > snapshot.get(
        "max_upload_mb", settings.max_upload_mb
    ) * 1024**2 or not filename.lower().endswith(".pdf"):
        return {
            "ok": False,
            "cause": "Unsupported extension or file size",
            "metrics": {"bytes": len(data)},
            "lines": [],
        }
    return processor.inspect(data, Rules(**snapshot["rules"]))


def build_graph(llm=None, processor=None):
    llm = llm or (MockLLMProvider() if settings.llm_provider == "mock" else BedrockLLMProvider())
    processor = processor or document_processor()

    def intake(s, p, r):
        info = dict(s.get("intake_info") or inspect_intake(processor, s["data"], s["filename"], p))
        if info.get("error"):
            raise ServiceError(info["error"])
        lines = info.pop("lines")
        return ({"lines": lines} if info["ok"] else outcome("Rejected", "RC-BLANK")), info

    def classify(s, p, r):
        images = (
            visual_pages(s["data"], settings.bedrock_visual_pages)
            if isinstance(llm, BedrockLLMProvider)
            else []
        )
        result = Classifier(llm).run(s["lines"], images)
        update = {"classification": result}
        if result["confidence"] < r.classification:
            update.update(outcome("Manual review", "RC-CONFIDENCE"))
        return update, result

    def conform(s, p, r):
        detected = s["classification"]["certificate_type"]
        declared = p["category"]
        ok = p["mapping"][declared] == detected
        return ({} if ok else outcome("Rejected", "RC-CATEGORY")), {
            "declared": declared,
            "detected": detected,
            "mapping_version": p["release"],
        }

    def extract(s, p, r):
        fields = Extractor(llm).run(s["lines"], p["fields"])
        missing = [
            k
            for k, f in fields.items()
            if k != "category_detail" and (f["state"] != "present" or f["confidence"] < r.extraction)
        ]
        uncertain = [
            k
            for k, f in fields.items()
            if f["value"] and (f["confidence"] < r.extraction or f["state"] != "present")
        ]
        update = {"attributes": fields}
        if missing or uncertain:
            update.update(outcome("Manual review", "RC-INCOMPLETE"))
        return update, {
            "requires_review": sorted(set(missing + uncertain)),
            "prompt_version": "extractor-v1",
            "schema_version": p["release"],
            "model_version": llm.model,
        }

    def normalize(s, p, r):
        values = Normalizer(llm).run(s["attributes"])
        return {"normalized": values}, {"prompt_version": "normalizer-v1", "model_version": llm.model}

    def match(s, p, r):
        result = match_property(s["normalized"], p["property"], r)
        update = {"match": result}
        if result["verdict"] != "MATCH":
            update.update(outcome("Rejected", "RC-PROPERTY"))
        return update, {"verdict": result["verdict"], "score": result["score"], "threshold": r.match}

    def finish(s, p, r):
        return outcome("Validated"), {}

    graph = StateGraph(State)
    stages = [
        ("intake", intake),
        ("classification", classify),
        ("conformance", conform),
        ("extraction", extract),
        ("normalization", normalize),
        ("property_match", match),
        ("status_assignment", finish),
    ]

    def wrap(name, fn):
        def node(s):
            start = perf_counter()
            with timed(name):
                try:
                    update, details = fn(s, s["snapshot"], Rules(**s["snapshot"]["rules"]))
                except Exception as exc:
                    failures.labels(name).inc()
                    event(name, level="ERROR", error_code=type(exc).__name__)
                    update = outcome(
                        "Processing error",
                        "RC-SERVICE",
                        str(exc) if isinstance(exc, ServiceError) else None,
                    )
                    details = {"error_code": type(exc).__name__}
            reason = update.get("reason")
            if reason in MESSAGES and update["message"] == MESSAGES[reason]:
                update["message"] = s["snapshot"]["rules"].get("messages", MESSAGES)[reason]
            return {
                **update,
                "steps": [
                    *s.get("steps", []),
                    {
                        "step": name,
                        "state": (
                            "Pass"
                            if update.get("status") in (None, "Validated")
                            else "Held"
                            if update["status"] == "Manual review"
                            else "Fail"
                        ),
                        "duration_ms": (
                            s.get("intake_info", {}).get("inspection_ms", 0) if name == "intake" else 0
                        )
                        + round((perf_counter() - start) * 1000, 2),
                        "details": details,
                    },
                ],
            }

        return node

    for name, fn in stages:
        graph.add_node(name, wrap(name, fn))
    graph.add_edge(START, "intake")
    for (name, _), (following, _) in zip(stages, stages[1:]):
        graph.add_conditional_edges(
            name,
            lambda s: "stop" if s.get("status") else "continue",
            {"stop": END, "continue": following},
        )
    graph.add_edge("status_assignment", END)
    return graph.compile()
