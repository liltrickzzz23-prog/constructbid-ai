"""Market coverage check: amendments count once, restricted and closed work isn't counted, history gaps are disclosed."""
import uuid
from datetime import date, timedelta, datetime
from fastapi.testclient import TestClient
import app.main as m
from app.database import init_db, SessionLocal, PublicNotice, CoverageLead
from app import coverage as COV
init_db()
client = TestClient(m.app)
T = date.today()

def _n(title, posted_days_ago, due_days, state="VA", sa="", sol=None, naics="238220", typ="Solicitation", desc="", active="Yes", src="extract"):
    nid = uuid.uuid4().hex
    posted = (T - timedelta(days=posted_days_ago)).isoformat() + " 10:00:00"
    d = {"sam_notice_id": nid, "title": title, "agency": "VETERANS AFFAIRS, DEPARTMENT OF.NCO 6", "naics": naics, "psc_code": "Z2JZ", "set_aside": sa,
         "due_date": (T + timedelta(days=due_days)).isoformat(), "sam_type": typ, "pop_city": "Richmond", "pop_state": state, "pop_zip": "", "pop_country": "USA",
         "value": 0, "sam_posted_date": posted, "sam_sol_number": sol or nid[:10], "sam_active": active}
    return PublicNotice(notice_id=nid, naics=naics, posted_date=posted, active=active, data=d, description_text=desc, source=src,
                        first_seen_at=datetime.utcnow() - timedelta(days=200))

def _seed():
    se = SessionLocal()
    se.query(PublicNotice).delete(); se.commit()
    se.add_all([
        _n("Replace chillers, Building 5", 10, 20, sol="VA-CH-1"),
        _n("Replace chillers, Building 5", 5, 20, sol="VA-CH-1"),                       # amendment of the same procurement
        _n("HVAC upgrade at clinic", 12, -2, sol="VA-OLD"),                             # strong when posted, deadline passed
        _n("Boiler replacement", 8, 25, sa="8(a) Set-Aside (FAR 19.8)", sol="VA-8A"),   # set-aside the contractor doesn't hold
        _n("HVAC task order", 6, 25, sol="VA-HO", desc="This requirement is restricted to existing MATOC contract holders only."),
        _n("Chiller replacement", 15, 20, state="CA", sol="CA-1"),                       # outside the service area
    ])
    se.commit(); se.close(); COV._cache["pool"] = None

def test_counts_once_and_skips_restricted_and_closed():
    _seed()
    r = client.post("/api/coverage/check", json={"trades": ["hvac"], "states": ["VA"], "certifications": []}).json()
    w = r["windows"]["30"]
    assert w["available"] and w["strong"] == 2, w                 # chillers (once, despite the amendment) + the closed HVAC upgrade
    assert r["open_now"]["total"] == 1 and r["open_now"]["strong"] == 1
    titles = [e["title"] for e in r["examples"]]
    assert titles.count("Replace chillers, Building 5") == 1
    assert not any("Boiler" in t or "task order" in t or "Chiller replacement" in t for t in titles)
    past = [e for e in r["examples"] if e["status"] == "past"]
    assert past and past[0]["title"] == "HVAC upgrade at clinic"
    # holding 8(a) brings the set-aside in
    r2 = client.post("/api/coverage/check", json={"trades": ["hvac"], "states": ["VA"], "certifications": ["8(a)"]}).json()
    assert r2["open_now"]["total"] == 2

def test_short_history_is_disclosed_not_extrapolated():
    _seed()
    se = SessionLocal()
    for pn in se.query(PublicNotice).all(): pn.first_seen_at = datetime.utcnow() - timedelta(days=40)
    se.commit(); se.close(); COV._cache["pool"] = None
    r = client.post("/api/coverage/check", json={"trades": ["hvac"], "states": ["VA"]}).json()
    assert r["windows"]["30"]["available"] and not r["windows"]["60"]["available"] and not r["windows"]["90"]["available"]
    assert r["rate"]["window_days"] == 30

def test_no_history_gives_waitlist_verdict_and_waitlist_saves_without_email():
    _seed()
    se = SessionLocal()
    for pn in se.query(PublicNotice).all(): pn.first_seen_at = datetime.utcnow() - timedelta(days=5)
    se.commit(); se.close(); COV._cache["pool"] = None
    r = client.post("/api/coverage/check", json={"trades": ["hvac"], "states": ["VA"]}).json()
    assert r["rate"] is None and r["verdict"]["level"] == "unknown"
    assert client.post("/api/coverage/waitlist", json={"email": "not-an-email"}).status_code == 400
    body = {"email": "Prospect@Example.test", "profile": {"trades": ["hvac"], "states": ["VA"]}, "result": {"level": "unknown"}}
    assert client.post("/api/coverage/waitlist", json=body).status_code == 400                     # no consent, nothing stored
    ok = client.post("/api/coverage/waitlist", json=body | {"consent": True}); assert ok.status_code == 200
    again = client.post("/api/coverage/waitlist", json=body | {"consent": True, "profile": {"trades": ["roofing"]}})
    se = SessionLocal(); rows = se.query(CoverageLead).filter(CoverageLead.email == "prospect@example.test").all()
    assert len(rows) == 1 and rows[0].profile["trades"] == ["roofing"] and rows[0].consent_at and rows[0].removal_hash   # one entry, updated
    assert again.json()["removal_code"] not in (rows[0].removal_hash or "")                         # only a hash is stored
    se.close()
    bot = client.post("/api/coverage/waitlist", json={"email": "bot@example.test", "consent": True, "website": "http://spam"})
    se = SessionLocal(); assert bot.status_code == 200 and se.query(CoverageLead).filter(CoverageLead.email == "bot@example.test").count() == 0; se.close()
    assert client.post("/api/coverage/waitlist/remove", json={"code": "wrong"}).status_code == 200
    se = SessionLocal(); assert se.query(CoverageLead).filter(CoverageLead.email == "prospect@example.test").count() == 1; se.close()
    client.post("/api/coverage/waitlist/remove", json={"code": again.json()["removal_code"]})
    se = SessionLocal(); assert se.query(CoverageLead).filter(CoverageLead.email == "prospect@example.test").count() == 0; se.close()
    assert client.get("/api/admin/coverage-demand").status_code == 401                                # admins only

def test_input_validation():
    assert client.post("/api/coverage/check", json={"states": ["VA"]}).status_code == 400
    assert client.post("/api/coverage/check", json={"trades": ["hvac"]}).status_code == 400
