"""Cycle 6 security checks: page headers, sign-up rules, no map of the site in public, and no company can reach another's records."""
import os, re, uuid
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_sec.db")
from fastapi.testclient import TestClient
import app.main as m, app.database as D
D.init_db(); C = TestClient(m.app)
def acct(tag):
    r = C.post("/api/signup", json={"email": f"{tag}-{uuid.uuid4().hex[:8]}@example.invalid", "password": "sec-pass-1", "company_name": tag}); return {"Authorization": "Bearer " + r.json()["token"]}

def test_pages_carry_protective_headers():
    for p in ("/", "/app", "/api/status"):
        h = C.get(p, headers={"x-forwarded-proto": "https"}).headers; assert h["x-frame-options"] == "DENY" and h["x-content-type-options"] == "nosniff" and "frame-ancestors 'none'" in h["content-security-policy"] and "max-age" in h["strict-transport-security"]
def test_short_passwords_and_mass_sign_ups_are_refused(monkeypatch):
    assert C.post("/api/signup", json={"email": "s@example.invalid", "password": "1234567", "company_name": "x"}).status_code == 400
    monkeypatch.setenv("SIGNUPS_PER_HOUR", "3"); monkeypatch.setattr(m, "_ip", lambda r: "203.0.113.77")
    assert [C.post("/api/signup", json={"email": f"{uuid.uuid4().hex[:8]}@example.invalid", "password": "sec-pass-1", "company_name": "x"}).status_code for _ in range(5)] == [200] * 3 + [429] * 2
def test_every_record_address_refuses_another_company():
    a, b = acct("aaa"), acct("bbb"); ids = {}
    ids["opp"] = C.post("/api/opportunities", headers=a, json={"title": "SECRETA", "agency": "Ex", "naics": "238160", "location": "VA", "due_date": "2099-01-01", "value": 1, "set_aside": "", "scope": "SECRETA"}).json().get("id") or C.get("/api/opportunities", headers=a).json()[0]["id"]
    for k, p, body in (("prop", "/api/proposals", {"opportunity_id": ids["opp"]}), ("pp", "/api/past-performance", {"project_name": "SECRETA", "customer": "c"}), ("snip", "/api/content-snippets", {"title": "SECRETA", "content": "SECRETA", "category": "safety"}), ("doc", "/api/documents", {"name": "SECRETA", "file_data": "U0VDUkVU", "file_type": "text/plain"})): ids[k] = C.post(p, headers=a, json=body).json()["id"]
    me = C.get("/api/me", headers=a).json()["user"]; ids.update(user=me["id"], co=me["company_id"]); n = 0; bad = []
    spec = m.app.openapi()["paths"]
    for path, ops in spec.items():
        if "{" not in path: continue
        for meth in set(ops) & {"get", "post", "put", "delete", "patch"}:
            for k, v in ids.items():
                r = C.request(meth.upper(), re.sub(r"\{[^}]+\}", str(v), path), headers=b, json=None if meth == "get" else {"title": "HACK", "name": "HACK", "content": "x", "notes": "HACK", "status": "won", "text": "x", "section": "cover", "category": "safety"}); n += 1
                if r.status_code < 400 and (meth != "get" or "SECRETA" in r.text) and not path.startswith("/api/recompetes/watch/"): bad.append((meth, path, k))        # un-watching an award is per company and always answers ok
    assert n > 300 and not bad, bad
    assert C.get("/api/opportunities", headers=a).json()[0]["title"] == "SECRETA" and C.get(f"/api/proposals/{ids['prop']}", headers=a).status_code == 200
