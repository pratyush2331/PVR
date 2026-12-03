from datetime import date
from itertools import product

import pytest
from pydantic import ValidationError

from app.agents import Extracted, MockLLMProvider
from app.policy import CATEGORIES, SCHEMAS, Rules, match_property, quarter, validity
from app.providers import LocalPDF, LocalStorageProvider, ServiceError
from app.seed import pdf
from app.workflow import build_graph

prop = {
    "name": "Harbour Square",
    "locality": "Port",
    "city": "Kochi",
    "state": "Kerala",
    "entity": "Demo Ltd",
    "version": 3,
    "aliases": ["Harbour Centre"],
}


def graph_input(declared, detected):
    values = {
        **prop,
        "number": "T-101",
        "address": "1 Port Road",
        "authority": "Test",
        "issued": "01-Apr-2025",
        "until": "2027-03-31",
        "category_detail": "Test",
    }
    return {
        "data": pdf(detected, values, "test"),
        "filename": "upload.pdf",
        "snapshot": {
            "property": prop,
            "fields": SCHEMAS[declared],
            "rules": Rules().model_dump(),
            "category": declared,
            "release": "v1",
            "mapping": {k: k for k in CATEGORIES},
        },
        "steps": [],
    }


@pytest.mark.parametrize("declared,detected", list(product(CATEGORIES, repeat=2)))
def test_category_pairs(declared, detected):
    r = build_graph().invoke(graph_input(declared, detected))
    assert r["status"] == ("Validated" if detected == declared else "Rejected")
    assert r["reason"] == (None if declared == detected else "RC-CATEGORY")
    if declared != detected:
        assert [s["step"] for s in r["steps"]] == ["intake", "classification", "conformance"]
    else:
        assert r["attributes"]["issued"]["value"] == "2025-04-01"
        assert r["attributes"]["issued"]["evidence"]["bounding_box"]


@pytest.mark.parametrize(
    "until,expected",
    [
        ("2026-11-30", "Expired"),
        ("2026-12-01", "Near-expiry"),
        ("2026-12-31", "Near-expiry"),
        ("2027-01-01", "Valid"),
        (None, "Unknown"),
    ],
)
def test_validity(until, expected):
    assert validity(until, 30, date(2026, 12, 1)) == expected


def test_fiscal_and_matching():
    assert quarter(date(2026, 3, 31), Rules()) == "FY2025-26 Q4"
    r = match_property({**prop, "name": "Harbour Centre"}, prop, Rules())
    assert r["score"] == 1 and r["registry_version"] == 3
    assert match_property({}, prop, Rules())["verdict"] == "MISMATCH"
    assert match_property({**prop, "name": "X"}, prop, Rules())["verdict"] == "PARTIAL_MATCH"
    with pytest.raises(ValidationError):
        Rules(weights={"entity": 2})
    with pytest.raises(ValidationError):
        Extracted(value="invented", confidence=0.99, state="present", evidence=None)


def test_intake_and_storage(repository):
    processor = LocalPDF()
    for data in [b"", b"%PDF-1.4 invalid", pdf(None, {}, 1)]:
        assert not processor.inspect(data, Rules())["ok"]
    local = LocalStorageProvider(repository / "storage-test")
    key = "quarantine/" + "a" * 64 + ".pdf"
    local.put(key, b"test")
    assert local.get(key) == b"test"
    with pytest.raises(ServiceError):
        local.get("../outside")


def test_failure_and_retry(monkeypatch):
    class Flaky(MockLLMProvider):
        count = 0

        def infer(self, *args):
            self.count += 1
            if self.count <= 2:
                raise TimeoutError()
            return super().infer(*args)

    model = Flaky()
    r = build_graph(model).invoke(graph_input("FSSAI", "FSSAI"))
    assert model.count == 5 and r["status"] == "Validated"

    class Broken(MockLLMProvider):
        def infer(self, *args):
            return {"invalid": True}

    r = build_graph(Broken()).invoke(graph_input("FSSAI", "FSSAI"))
    assert r["reason"] == "RC-SERVICE" and len(r["steps"]) == 2
