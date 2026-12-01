import io
import json
import os
import tempfile
from pathlib import Path

import pytest

from htn import audit
from htn.service import Service
from htn.variants import LexiconGenerator
from htn.web import create_app

DATA = Path(__file__).resolve().parent.parent / "data"
PLAN = (DATA / "sample_business_plan.txt").read_text()


@pytest.fixture()
def client():
    d = tempfile.mkdtemp()
    os.environ.update(HTN_DATA_DIR=d, HTN_ADMIN_PASSWORD="s3cret!")
    import importlib
    from htn import config
    importlib.reload(config)
    svc = Service(":memory:", key=b"k" * 32, generator=LexiconGenerator())
    app = create_app(svc)
    c = app.test_client()
    return c


def login(c):
    assert c.post("/login", json={"username": "admin", "password": "s3cret!"}).status_code == 200


def test_requires_login(client):
    assert client.get("/api/documents").status_code == 401
    assert client.get("/").status_code == 302
    assert client.post("/login", json={"username": "admin", "password": "bad"}).status_code == 401
    assert client.get("/api/stream").status_code == 401


def test_canary_is_public_and_logged(client):
    assert client.get("/c/abc123").status_code == 200
    login(client)
    assert len(client.get("/api/canary-hits").get_json()) == 1


def test_full_flow(client):
    login(client)
    doc = client.post("/api/documents", json={"name": "plan", "text": PLAN + "\nCode: [[HT:codename]]"}).get_json()
    assert doc["slots"] > 30
    for n in "ABCDE":
        client.post("/api/recipients", json={"name": n, "email": n + "@x.test"})
    assert client.post(f"/api/documents/{doc['doc_id']}/distribute", json={}).get_json()["recipients"] == [1, 2, 3, 4, 5]
    cmp = client.get(f"/api/documents/{doc['doc_id']}/compare?a=1&b=2").get_json()
    assert cmp["differences"] > 5
    text = client.get(f"/api/documents/{doc['doc_id']}/versions/3").get_json()["text"]
    # live preview writes nothing
    before = client.get("/api/stats").get_json()["leaks"]
    pv = client.post("/api/trace", json={"text": text, "persist": False}).get_json()
    assert pv["leak_id"] is None and client.get("/api/stats").get_json()["leaks"] == before
    res = client.post("/api/trace", json={"text": text}).get_json()
    assert res["verdict"] == "accused" and res["accused"][0]["name"] == "C"
    assert b"Leak attribution report" in client.get(f"/api/leaks/{res['leak_id']}/report").data
    sim = client.post("/api/simulate/leak", json={"doc_id": 1, "recipient_id": 4, "sentences": 35,
                                                  "mode": "retype"}).get_json()
    assert sim["accused"][0]["name"] == "D"
    m = client.post(f"/api/documents/{doc['doc_id']}/mutate", json={"leak_id": res["leak_id"]}).get_json()
    assert m["new_rev"] == 2 and 3 in m["suspects_flagged"] and 3 not in m["reissued_to"]
    assert client.get("/api/audit/verify").get_json()["valid"]
    st = client.get("/api/stats").get_json()
    assert st["suspects"] >= 1 and st["leaks"] == 2
    assert len(client.get("/api/honeytokens").get_json()) == 45   # 5 markers x (5 recipients rev 1 + 4 re-issued rev 2)


def test_docx_and_pdf_upload(client):
    login(client)
    import docx
    buf = io.BytesIO()
    d = docx.Document()
    for para in PLAN.split("\n")[:12]:
        d.add_paragraph(para)
    d.save(buf)
    r = client.post("/api/documents", data={"file": (io.BytesIO(buf.getvalue()), "plan.docx")},
                    content_type="multipart/form-data")
    assert r.status_code == 200 and r.get_json()["slots"] > 5
    bad = client.post("/api/documents", json={"name": "x", "text": "   "})
    assert bad.status_code == 400


def test_live_event_bus():
    svc = Service(":memory:", key=b"k" * 32, generator=LexiconGenerator())
    q = audit.subscribe()
    svc.add_recipient("Zed")
    evt = q.get(timeout=2)
    audit.unsubscribe(q)
    assert evt["event"] == "recipient_added" and evt["payload"]["name"] == "Zed"


def test_gemini_generator_diff_logic():
    from htn.variants import GeminiGenerator
    g = GeminiGenerator(api_key="x")
    g._complete = lambda p: '["We will utilize the plan carefully.", "We will employ the plan carefully."]'
    t = "We will use the plan carefully."
    c = g.candidates(t, (0, len(t)))
    assert c and c[0].options[0] == "use" and "utilize" in c[0].options


def test_human_study_flow(client):
    login(client)
    client.post("/api/documents", json={"name": "plan", "text": PLAN})
    for n in "ABC":
        client.post("/api/recipients", json={"name": n})
    client.post("/api/documents/1/distribute", json={})
    client.get("/login")                      # participant side needs no login:
    anon = client.application.test_client()
    item = anon.get("/api/study/item").get_json()
    assert item["passage_1"] != item["passage_2"]
    bad = anon.post("/api/study/answer", json=dict(item, natural="maybe"))
    assert bad.status_code == 400
    for nat in ("1", "2", "same", "1"):
        assert anon.post("/api/study/answer", json=dict(item, natural=nat, meaning_differs=False,
                                                       participant="p1", odd_words="")).status_code == 200
    assert anon.get("/api/study/results").status_code == 401
    r = client.get("/api/study/results").get_json()
    assert r["responses"] == 4 and r["no_difference"] == 1 and r["decisive"] == 3 and r["binomial_p_two_sided"] is not None


def test_privacy_masking_before_llm():
    from htn.variants import GeminiGenerator
    sent = "Email ravi@corp.com on 12/03/2026 to confirm we will use the plan carefully."
    seen = []
    g = GeminiGenerator(api_key="x")

    def fake(prompt):
        seen.append(prompt)
        return '["Email [[MASK_EMAIL_0]] on [[MASK_DATE_1]] to confirm we will utilize the plan carefully."]'
    g._complete = fake
    c = g.candidates(sent, (0, len(sent)))
    assert "ravi@corp.com" not in seen[0] and "12/03/2026" not in seen[0]
    assert c and "utilize" in c[0].options


def test_signup_and_signin(client):
    ok = {"username": "pranaya", "email": "p@x.test", "password": "longenough1"}
    assert client.post("/signup", json=dict(ok, username="ab")).status_code == 400
    assert client.post("/signup", json=dict(ok, email="nope")).status_code == 400
    assert client.post("/signup", json=dict(ok, password="short")).status_code == 400
    assert client.post("/signup", json=ok).status_code == 200
    assert client.get("/api/documents").status_code == 200            # signed in after sign-up
    client.post("/logout")
    assert client.get("/api/documents").status_code == 401
    assert client.post("/signup", json=ok).status_code == 409           # duplicate
    assert client.post("/signup", json=dict(ok, username="other")).status_code == 409   # same email
    assert client.post("/login", json={"username": "pranaya", "password": "wrong-pass"}).status_code == 401
    assert client.post("/login", json={"username": "P@X.test", "password": "longenough1"}).status_code == 200   # by email
    assert client.get("/api/me").get_json()["user"] == "pranaya"
