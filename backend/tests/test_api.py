import time

from .conftest import SAMPLES


def wait(client, headers, id_):
    for _ in range(120):
        d = client.get(f"/api/documents/{id_}", headers=headers).json()
        if d["status"] in ("done", "failed"):
            return d
        time.sleep(0.1)
    raise AssertionError("analysis did not finish")


def send(client, headers, name, data):
    return client.post("/api/documents", headers=headers, files={"file": (name, data)})


def test_sign_in_is_required(client):
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/documents", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    assert client.post("/api/login", json={"email": "reviewer@demo.local", "password": "wrong"}).status_code == 401


def test_full_review(client, reviewer, viewer):
    data = (SAMPLES / "1_water_supply_with_errors.pdf").read_bytes()
    id_ = send(client, reviewer, "water.pdf", data).json()["id"]
    d = wait(client, reviewer, id_)
    assert d["status"] == "done" and d["contradictions"] == 7 and d["outcome"]["code"] == "return"
    assert send(client, reviewer, "again.pdf", data).json() == {"id": id_, "filename": "again.pdf", "duplicate": True}

    bad = next(c for c in d["result"]["consistency"] if c["id"] == "table_sum")["evidence"][0]
    marked = client.get(f"/api/documents/{id_}/pages/{bad['page']}", params={"quote": bad["quote"]}, headers=viewer)
    plain = client.get(f"/api/documents/{id_}/pages/{bad['page']}", headers=viewer)
    assert marked.headers["content-type"] == "image/png" and marked.content != plain.content
    assert client.get(f"/api/documents/{id_}/pages/99", headers=viewer).status_code == 404

    a = client.post(f"/api/documents/{id_}/questions", json={"question": "How many villages are covered?"}, headers=viewer).json()
    assert "38 villages" in a["answer"]["text"]
    better = client.post(f"/api/documents/{id_}/what-if", json={"changes": ["land", "fix_figures", "made_up"]}, headers=viewer).json()
    assert better["score"] < d["risk"]["score"]

    body = {"decision": "return", "note": "Totals do not match."}
    assert client.post(f"/api/documents/{id_}/decisions", json=body, headers=viewer).status_code == 403
    assert client.post(f"/api/documents/{id_}/decisions", json=body, headers=reviewer).json()[0]["decided_by"] == "reviewer@demo.local"
    assert client.get(f"/api/documents/{id_}/report.pdf", headers=viewer).content[:5] == b"%PDF-"
    assert "Cost table arithmetic" in client.get(f"/api/documents/{id_}/findings.csv", headers=viewer).text

    assert client.delete(f"/api/documents/{id_}", headers=viewer).status_code == 403
    assert client.delete(f"/api/documents/{id_}", headers=reviewer).status_code == 204
    assert client.get(f"/api/documents/{id_}", headers=viewer).status_code == 404


def test_bad_uploads(client, reviewer, viewer):
    assert send(client, viewer, "a.pdf", b"%PDF-1.4").status_code == 403
    assert send(client, reviewer, "a.exe", b"MZ").status_code == 415
    assert send(client, reviewer, "a.pdf", b"DETAILED PROJECT REPORT in plain text").status_code == 422
    assert send(client, reviewer, "a.pdf", b"").status_code == 422
    id_ = send(client, reviewer, "broken.pdf", b"%PDF-1.4 broken").json()["id"]
    d = wait(client, reviewer, id_)
    assert d["status"] == "failed" and "PDF" in d["error"]


def test_samples_and_text_pages(client, reviewer):
    assert client.post("/api/samples/..%2F..%2FREADME.md", headers=reviewer).status_code in (404, 405)
    id_ = client.post("/api/samples/3_health_centre_complete.pdf", headers=reviewer).json()["id"]
    assert wait(client, reviewer, id_)["outcome"]["code"] == "ready"
    text = "Project: Tourism ropeway in Sikkim\n" + "The ropeway near Gangtok will carry tourists and costs a lot of money to build. " * 5
    id_ = send(client, reviewer, "note.txt", text.encode()).json()["id"]
    wait(client, reviewer, id_)
    assert "ropeway" in client.get(f"/api/documents/{id_}/pages/1", headers=reviewer).json()["text"]


def test_system_reports_real_state(client, viewer):
    s = client.get("/api/system", headers=viewer).json()
    assert s["ai"]["enabled"] is False and len(s["samples"]) == 4
