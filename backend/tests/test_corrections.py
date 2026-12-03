from conftest import signin

from app import db as m
from app.seed import pdf


def test_correct_original_declaration_without_duplicating_binary(client):
    signin(client, "manager")
    with m.DB() as db:
        prop = db.get(m.Property, "MUM-03")
        source = pdf(
            "SHOP_ACT",
            {
                **prop.details,
                "number": "REV-7",
                "authority": "Example",
                "issued": "2026-01-01",
                "until": "2027-01-01",
                "category_detail": "Cinema",
            },
            "correction",
        )

    def send(category, cid=None):
        return client.post(
            "/api/v1/documents",
            data={"property": "MUM-03", "category": category, **({"case_id": cid} if cid else {})},
            files={"file": ("correct.pdf", source)},
        )

    wrong = send("FSSAI").json()
    assert wrong["reason"] == "RC-CATEGORY"
    revised = send("SHOP_ACT", wrong["id"]).json()
    assert revised["status"] == "Validated" and revised["id"] == wrong["id"]
    assert revised["document"]["id"] == wrong["document"]["id"]
    assert len(revised["runs"]) == 2
    past = client.get("/api/v1/cases/" + wrong["id"] + "?run=" + wrong["run"]).json()
    assert past["selected_category"] == "FSSAI" and past["outcome"]["reason"] == "RC-CATEGORY"


def test_operational_configuration_and_upload_quarantine(client):
    signin(client, "admin")
    assert (
        client.put(
            "/api/v1/system/settings",
            json={
                "max_upload_mb": 1,
                "session_minutes": 60,
                "reason": "Test the configured file ceiling",
            },
        ).status_code
        == 200
    )
    signin(client, "manager")
    source = b"%PDF-1.7" + b" " * (1024 * 1024)
    response = client.post(
        "/api/v1/documents",
        data={"property": "KOC-01", "category": "FSSAI"},
        files={"file": ("large.pdf", source)},
    )
    c = response.json()
    assert c["reason"] == "RC-BLANK"
    assert c["steps"][0]["details"]["metrics"]["bytes"] == len(source)
    with m.DB() as db:
        doc = db.get(m.Document, c["document"]["id"])
        assert "quarantine/" in doc.location
