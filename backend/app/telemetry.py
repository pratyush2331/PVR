import json
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from logging.handlers import RotatingFileHandler
from time import perf_counter

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from prometheus_client import Counter, Histogram

from .config import DATA
from .db import now


def writer(name):
    log = logging.getLogger("complyiq." + name)
    log.setLevel(logging.INFO)
    log.propagate = False
    if not log.handlers:
        log.addHandler(
            RotatingFileHandler(
                DATA / (name + ".jsonl"), maxBytes=4_000_000, backupCount=3, encoding="utf-8"
            )
        )
    return log


logs = writer("operations")
traces = writer("traces")
context = ContextVar("ids", default={})


class LocalExporter(SpanExporter):
    def export(self, spans):
        for span in spans:
            traces.info(
                json.dumps(
                    {
                        "timestamp": now(),
                        "span": span.name,
                        "trace_id": format(span.context.trace_id, "032x"),
                        "span_id": format(span.context.span_id, "016x"),
                        "parent": format(span.parent.span_id, "016x") if span.parent else None,
                        "duration_ms": round((span.end_time - span.start_time) / 1e6, 2),
                        **dict(span.attributes or {}),
                    }
                )
            )
        return SpanExportResult.SUCCESS


provider = TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(LocalExporter()))
tracer = provider.get_tracer("compliance")
latency = Histogram("compliance_step_seconds", "Processing duration", ["step"])
requests = Counter("compliance_http_requests", "API responses", ["method", "status"])
calls = Counter("compliance_model_calls", "Agent calls", ["provider", "agent"])
tokens = Counter("compliance_model_tokens", "Model token usage", ["direction"])
retries = Counter("compliance_retries", "Repeated agent attempts", ["agent"])
failures = Counter("compliance_errors", "Operational failures", ["step"])


def event(step, level="INFO", **fields):
    logs.info(
        json.dumps(
            {
                "timestamp": now(),
                "service": "compliance",
                "level": level,
                "step": step,
                **context.get(),
                **fields,
            }
        )
    )


@contextmanager
def timed(step):
    start = perf_counter()
    # Avoid attaching exception messages containing provider input to exported spans.
    with tracer.start_as_current_span(
        step, attributes=context.get(), record_exception=False, set_status_on_exception=False
    ):
        try:
            yield
        finally:
            elapsed = perf_counter() - start
            latency.labels(step).observe(elapsed)
            event(step, duration_ms=round(elapsed * 1000, 2))
