"""The public market checker and the signed-in app must give the same answer for the same normalized profile:
both go through app/engine.py (frozen engine + assessment). Covers the AC rental and the NIH bonding case."""
import os, uuid
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_consistency.db")
os.environ.setdefault("DISABLE_SCHEDULER", "1")
from datetime import date, timedelta, datetime
from fastapi.testclient import TestClient
import app.main as m
import app.database as D
from app.database import init_db, PublicNotice, Company
from app import coverage as COV, engine as ENGINE
init_db()
SessionLocal = lambda: D.SessionLocal()
client = TestClient(m.app)
T = date.today()
NIH_TEXT = ("BONDING CAPACITY Offerors competing for an unrestricted/full-and-open award shall provide evidence from their surety demonstrating, "
            "at a minimum, bonding capacity of: $100 million for a single project; and $300 million aggregate bonding capacity. Offerors competing for an "
            "award under a small business reserve shall provide evidence from their surety demonstrating, at a minimum, bonding capacity of: $3 million "
            "for a single project; and $10 million aggregate bonding capacity.")

def _n(title, naics, psc, desc="", state="MD", sa=""):
    nid = uuid.uuid4().hex
    posted = (T - timedelta(days=3)).isoformat() + " 10:00:00"
    d = {"sam_notice_id": nid, "title": title, "agency": "HHS.NIH", "naics": naics, "psc_code": psc, "set_aside": sa,
         "due_date": (T + timedelta(days=20)).isoformat(), "sam_type": "Solicitation", "pop_city": "Bethesda", "pop_state": state, "pop_zip": "20892",
         "pop_country": "USA", "value": 0, "sam_posted_date": posted, "sam_sol_number": nid[:10], "sam_active": "Yes"}
    return PublicNotice(notice_id=nid, naics=naics, posted_date=posted, active="Yes", data=d, description_text=desc, source="extract",
                        first_seen_at=datetime.utcnow() - timedelta(days=200))

ANSWERS = {"trades": ["hvac", "roofing", "general"], "states": ["VA", "MD", "DC"], "certifications": [], "bonding_capacity": 2_000_000}

def test_checker_and_account_agree_on_the_same_notices():
    se = SessionLocal(); se.query(PublicNotice).delete(); se.commit()
    rows = [_n("Rental of 70 Ton AC Unit with Heaters", "532490", "W041"),
            _n("NIH Multiple-Award Construction Contract (MACC) for General Construction Services", "236220", "Y1JZ", NIH_TEXT),
            _n("Replace HVAC system and controls, Building 12", "238220", "Z2JZ", state="VA", sa="Small Business")]
    keep = [(dict(r.data), r.description_text) for r in rows]
    se.add_all(rows); se.commit(); se.close(); COV._cache["pool"] = None
    res = client.post("/api/coverage/check", json=ANSWERS).json()
    titles = {e["title"]: e for e in res["examples"]}
    assert not any("Rental" in t for t in titles), "the AC rental must not be a checker match any more"
    assert not any("NIH" in t and e["fit"] == "strong" for t, e in titles.items()), "NIH must not be a strong match with $2M bonding"
    hv = next(e for t, e in titles.items() if "Replace HVAC" in t)
    assert hv["eligibility"] == "unconfirmed" and "Small business" in hv["confirm"]       # uncertainty is shown, not hidden
    assert res["open_now"]["to_confirm"] >= 1 and "knows less about you" in res["limits"]
    # The signed-in side: sign up and transfer the checker's answers exactly as the app does (covToProfile).
    email = f"cons-{uuid.uuid4().hex[:6]}@example.com"
    tok = client.post("/api/signup", json={"email": email, "password": "consistency-pass-1", "company_name": "Consistency Co"}).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    p = res["profile"]
    payload = {"naics": p["naics"], "services": p["trades"] + p["services"], "regions": p["states"], "certifications": p["certifications"],
               "certs_confirmed": True, "bonding_capacity": p["bonding_capacity"]}
    assert client.put("/api/company", headers=h, json=payload).status_code == 200
    cid = client.get("/api/company", headers=h).json()["id"]
    se = SessionLocal(); cd_account = m.c2d(se.get(Company, cid)); se.close()
    cd_checker, _ = COV.profile_from(ANSWERS)
    for k in ("naics", "regions", "certifications", "bonding_capacity", "certs_confirmed"):
        assert sorted(cd_account[k]) == sorted(cd_checker[k]) if isinstance(cd_checker[k], list) else cd_account[k] == cd_checker[k], k
    for data, desc in keep:
        o = COV._opp(data, T)
        a = ENGINE.recommend(o, cd_checker, text=desc or "", today=T)
        b = ENGINE.recommend(o, cd_account, text=desc or "", today=T)
        assert (a["key"], a["assess"]["eligibility"]) == (b["key"], b["assess"]["eligibility"]), data["title"]
    assert ENGINE.recommend(COV._opp(keep[0][0], T), cd_checker, today=T)["key"] in ("weak", "outside", "review")


import pytest
@pytest.fixture(autouse=True)
def _no_background_match(monkeypatch):
    monkeypatch.setenv("SKIP_BACKGROUND_MATCH", "1")
