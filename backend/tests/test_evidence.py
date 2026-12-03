import pymupdf
from test_rules import graph_input

from app.agents import MockLLMProvider
from app.policy import Rules
from app.providers import LocalPDF
from app.workflow import build_graph


def test_annexure_evidence_and_blank_ratio():
    sample = graph_input("FSSAI", "FSSAI")
    with pymupdf.open(stream=sample["data"], filetype="pdf") as source, pymupdf.open() as doc:
        doc.new_page()
        doc.insert_pdf(source)
        sample["data"] = doc.tobytes()
    r = build_graph().invoke(sample)
    assert r["status"] == "Validated"
    assert r["attributes"]["number"]["evidence"]["page_number"] == 2
    assert not LocalPDF().inspect(sample["data"], Rules(max_blank_ratio=0.4))["ok"]


def test_low_confidence_stops_before_conformance():
    class Uncertain(MockLLMProvider):
        def infer(self, *args):
            result = super().infer(*args)
            result["confidence"] = 0.2
            return result

    r = build_graph(Uncertain()).invoke(graph_input("FSSAI", "FSSAI"))
    assert r["reason"] == "RC-CONFIDENCE"
    assert [x["step"] for x in r["steps"]] == ["intake", "classification"]


def test_unsupported_evidence_is_held():
    class Ungrounded(MockLLMProvider):
        def infer(self, agent, *args):
            r = super().infer(agent, *args)
            if agent == "extractor":
                r["number"]["value"] = "unprinted number"
            return r

    r = build_graph(Ungrounded()).invoke(graph_input("SHOP_ACT", "SHOP_ACT"))
    assert r["reason"] == "RC-INCOMPLETE" and r["attributes"]["number"]["value"] is None
