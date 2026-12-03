from conftest import signin

from app.config import DATA
from app.seed import pdf

api = "/api/v1"


def test_upload_gate_review_and_correction(client):
    signin(client, "manager")

    def upload(data, cid=None):
        return client.post(
            api + "/documents",
            data={"property": "DEL-04", "category": "FIRE_SAFETY", **({"case_id": cid} if cid else {})},
            files={"file": ("test.pdf", data, "application/pdf")},
        )

    original = pdf(None, {}, "x")
    response = upload(original)
    assert response.status_code == 200, response.text
    case = response.json()
    assert case["reason"] == "RC-BLANK" and len(case["steps"]) == 1
    assert upload(original, case["id"]).status_code == 409
    cid = case["id"]
    assert client.get(api + f"/cases/{cid}/source").content == original
    assert (
        client.post(
            api + f"/cases/{cid}/reviews",
            json={
                "action": "Override",
                "reason": "Examined original",
                "run": case["run"],
                "previous": "Rejected",
            },
        ).status_code
        == 403
    )
    signin(client, "regional")
    assert client.get(api + f"/cases/{cid}").status_code == 404
    signin(client, "compliance")
    decision = {
        "action": "Return",
        "reason": "Supply a legible replacement",
        "run": case["run"],
        "previous": "Rejected",
    }
    assert client.post(api + f"/cases/{cid}/reviews", json=decision).json()["status"] == "Returned"
    signin(client, "manager")
    data = (DATA / "samples" / "Capital-Arcade-Fire-Safety.pdf").read_bytes()
    success = upload(data, cid)
    assert success.status_code == 200, success.text
    result = success.json()
    assert result["status"] == "Validated" and result["match"]["score"] == 1
    assert result["fields"]["number"]["evidence"]["page_number"] == 1
    assert len(result["runs"]) == 2 and result["validity"] == "Valid"
    preview = client.get(api + f"/cases/{cid}/preview?page=1&field=number")
    assert preview.status_code == 200 and preview.content.startswith(b"\x89PNG")
    assert (
        client.get(api + f"/cases/{cid}?run=" + case["run"]).json()["outcome"]["reason"] == "RC-BLANK"
    )
    assert any(c["id"] == cid for c in client.get(api + "/dashboard").json()["recent"])
    signin(client, "compliance")
    decision.update(
        action="Approve", run=result["run"], previous="Validated", reason="Checked all gates"
    )
    assert client.post(api + f"/cases/{cid}/reviews", json=decision).json()["status"] == "Approved"
    assert client.post(api + f"/cases/{cid}/reviews", json=decision).status_code == 409


def test_override_and_controls(client):
    assert client.get(api + "/cases").status_code == 401
    signin(client, "regional")
    c = next(x for x in client.get(api + "/cases").json()["items"] if x["reason"] == "RC-PROPERTY")
    cid = c["id"]
    body = {"action": "Override", "reason": "", "run": c["run"], "previous": c["status"]}
    assert client.post(api + f"/cases/{cid}/reviews", json=body).status_code == 422
    body["reason"] = "Checked source with registry owner"
    result = client.post(api + f"/cases/{cid}/reviews", json=body).json()
    assert result["status"] == "Approved" and result["outcome"]["reason"] == "RC-PROPERTY"
    assert result["audit"][-1]["actor"] == "regional"
    assert client.get(api + "/users").status_code == 403


def test_eval_admin_config(client):
    signin(client, "compliance")
    d = client.get(api + "/evaluations/datasets").json()[0]
    assert client.post(api + "/evaluations/datasets/" + d["id"] + "/run", json={}).status_code == 200
    run = client.get(api + "/evaluations/runs").json()[0]
    assert (
        run["metrics"]["classification"]["total"] == 12 and run["metrics"]["extraction"]["correct"] > 0
    )
    c = client.get(api + "/configuration").json()
    c.pop("reasons")
    c["justification"] = "Reviewed revised confidence floor"
    c["rules"]["classification"] = 0.81
    r = client.post(api + "/configuration", json=c)
    assert r.status_code == 200, r.text
    assert r.json()["version"] != c["version"]
    assert client.get(api + "/reports/export").headers["content-type"].startswith("text/csv")
    assert client.get(api + "/audit?q=Configuration").json()["total"] >= 1
    signin(client, "admin")
    assert client.get(api + "/cases").status_code == 403
    assert client.get(api + "/observability").json()["traces"]
    assert "compliance_step_seconds" in client.get(api + "/metrics").text
    assert (
        client.put(
            api + "/users/testmanager",
            json={"role": "Cinema Manager", "password": "another-test-login", "properties": ["DEL-04"]},
        ).status_code
        == 200
    )
