"""The invitation-only pilot copy: it won't start with anything switched on that must stay off, nobody can sign up, and a company can be removed completely."""
import os, sys, subprocess, json, pytest
from app import pilot as P
GOOD = {"JWT_SECRET": "x" * 40, "DATABASE_URL": "sqlite:////tmp/x.db", "CUSTOMER_EMAIL_MODE": "off"}

def test_refuses_to_start_with_something_on():
    assert P.problems(GOOD) == []
    for k, v in (("ANTHROPIC_API_KEY", "k"), ("STRIPE_SECRET_KEY", "k"), ("CUSTOMER_EMAIL_MODE", "live"), ("COPY_TARGET_IS_PREVIEW", "1"), ("JWT_SECRET", "short")):
        assert P.problems({**GOOD, k: v}), k

def test_off_by_default_changes_nothing(monkeypatch):
    monkeypatch.delenv("PILOT_MODE", raising=False); P.check_start(); P.no_signup(); assert P.banner("<body>x") == "<body>x"

def test_whole_life_of_a_pilot_company(tmp_path):
    env = {**{k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "PREVIEW_PASSWORD", "COPY_TARGET_IS_PREVIEW", "COPY_SOURCE_URL")}, **GOOD, "DATABASE_URL": f"sqlite:///{tmp_path}/p.db", "PILOT_MODE": "1", "DISABLE_SCHEDULER": "1", "SKIP_BACKGROUND_MATCH": "1"}
    code = r"""
import sys, json, io, contextlib
from fastapi.testclient import TestClient
import app.main as M, scripts.pilot_admin as A
from app import database as D
with TestClient(M.app) as c:
    out = {"signup": c.post("/api/signup", json={"email": "a@b.example", "password": "long enough 1", "company_name": "X"}).status_code}
    b = io.StringIO()
    with contextlib.redirect_stdout(b): one = A.add("One Roofing", "one@b.example")
    pw = b.getvalue().split("one@b.example: ")[1].split()[0]
    b2 = io.StringIO()
    with contextlib.redirect_stdout(b2): two = A.add("Two Electric", "two@b.example")
    r = c.post("/api/login", json={"email": "one@b.example", "password": pw}); out["login"] = r.status_code; h = {"Authorization": "Bearer " + r.json()["token"]}
    out["note"] = "by invitation" in c.get("/app").text
    c.post("/api/opportunities/import", headers=h, json={"csv": "Title,Agency,Due date,Location,NAICS\nRoof job,Army,2027-06-01,VA,238160", "filename": "x.csv"})
    o = c.get("/api/opportunities", headers=h).json()[0]["id"]; c.post("/api/opportunities/%s/proposal" % o, headers=h, json={})
    b3 = io.StringIO()
    with contextlib.redirect_stdout(b3): dry = A.remove(one); gone = A.remove(one, True); rows = A.listing()
    M._SV.clear()      # the app rechecks a session every 10 seconds
    se = D.SessionLocal(); left = sum(se.query(m.class_).filter(m.class_.company_id == one).count() for m in D.Base.registry.mappers if "company_id" in m.class_.__table__.columns)
    out.update(dry=dry is None, gone=gone.get("opportunities", 0), left=left, others=[r[1] for r in rows], after=c.get("/api/opportunities", headers=h).status_code)
print("RESULT" + json.dumps(out))
"""
    r = subprocess.run([sys.executable, "-W", "ignore", "-c", code], env=env, capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), timeout=90)
    assert "RESULT" in r.stdout, r.stderr[-1500:]
    d = json.loads(r.stdout.split("RESULT")[1]); assert d == {"signup": 403, "login": 200, "note": True, "dry": True, "gone": 1, "left": 0, "others": ["Two Electric"], "after": 401}, d
