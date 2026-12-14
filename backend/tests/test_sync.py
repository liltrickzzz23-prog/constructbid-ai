"""Tests for the production SAM.gov recovery: central public-extract import, matching, monitoring.
Run from backend/:  python -m pytest tests -q   (throwaway SQLite, no network)."""
import os, sys, tempfile, asyncio, csv as _csv
_db = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = "sqlite:///" + _db
os.environ["ANTHROPIC_API_KEY"] = "test-key"
os.environ["DISABLE_BACKGROUND_JOBS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
from datetime import datetime, date as _date, timedelta as _td
from fastapi.testclient import TestClient
import app.main as m
from app import sync as SYNC
from app.database import init_db, SessionLocal, PublicNotice, SyncRun, AdminAlert, Opportunity, Company, CompanySync
init_db()
client = TestClient(m.app)

@pytest.fixture(scope="module")
def auth():
    r = client.post("/api/signup", json={"email": "t@example.com", "password": "pw123456", "company_name": "Test Co"})
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    r = client.put("/api/company", headers=h, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"],
        "naics": ["238220"], "bonding_capacity": 2_000_000, "regions": ["VA"]})
    assert r.status_code == 200, r.text
    return h

def _cid(auth): return client.get("/api/company", headers=auth).json()["id"]

EXTRACT_HEADER = ["NoticeId","Title","Sol#","Department/Ind.Agency","CGAC","Sub-Tier","FPDS Code","Office","AAC Code","PostedDate","Type","BaseType",
    "ArchiveType","ArchiveDate","SetASideCode","SetASide","ResponseDeadLine","NaicsCode","ClassificationCode","PopStreetAddress","PopCity","PopState",
    "PopZip","PopCountry","Active","AwardNumber","AwardDate","Award$","Awardee","PrimaryContactTitle","PrimaryContactFullname","PrimaryContactEmail",
    "PrimaryContactPhone","PrimaryContactFax","SecondaryContactTitle","SecondaryContactFullname","SecondaryContactEmail","SecondaryContactPhone",
    "SecondaryContactFax","OrganizationType","State","City","ZipCode","CountryCode","AdditionalInfoLink","Link","Description"]

def _row(nid, sol, title, typ="Solicitation", naics="238220", due=None, active="Yes", desc="Replace HVAC units in Building 4.", state="VA"):
    due = due or (_date.today() + _td(days=20)).isoformat() + "T14:00:00-05:00"
    r = dict.fromkeys(EXTRACT_HEADER, "")
    r.update({"NoticeId": nid, "Title": title, "Sol#": sol, "Department/Ind.Agency": "VETERANS AFFAIRS, DEPARTMENT OF", "Sub-Tier": "VETERANS AFFAIRS, DEPARTMENT OF",
        "Office": "NETWORK CONTRACT OFFICE 6", "PostedDate": "2026-12-10", "Type": typ, "BaseType": typ, "ResponseDeadLine": due, "NaicsCode": naics,
        "PopCity": "Salem", "PopState": state, "PopZip": "24153", "Active": active, "SetASideCode": "SDVOSBC",
        "PrimaryContactFullname": "Pat Officer", "PrimaryContactEmail": "pat@va.gov", "Link": f"https://sam.gov/opp/{nid}/view", "Description": desc})
    return r

def _write_extract(tmp_path, rows, encoding="cp1252"):
    p = tmp_path / "extract.csv"
    with open(p, "w", newline="", encoding=encoding) as f:
        w = _csv.DictWriter(f, fieldnames=EXTRACT_HEADER); w.writeheader(); [w.writerow(r) for r in rows]
    return str(p)

def test_extract_row_parsing_keeps_fields_and_full_description(tmp_path):
    path = _write_extract(tmp_path, [_row("n1", "36C24626Q0001", "HVAC Replacement Bldg 4", desc="Contractor shall replace – four rooftop units.")])
    se = SessionLocal()
    try:
        c = SYNC.import_extract_file(se, path, naics_filter={"238220"})
        pn = se.get(PublicNotice, "n1")
        assert c["new"] == 1 and c["with_description"] == 1
        assert pn.description_text.startswith("Contractor shall replace") and "–" in pn.description_text   # cp1252 decoded
        d = pn.data
        assert d["pop_state"] == "VA" and d["pop_city"] == "Salem" and d["poc_email"] == "pat@va.gov"
        assert d["response_deadline_raw"].endswith("-05:00") and d["set_aside"] != "SDVOSBC"
        assert SYNC.row_to_notice({"notice_id": "x", "sa_code": "NONE", "sa_desc": "No Set aside used"})["set_aside"] == "Full & Open"
        assert d["sam_sol_number"] == "36C24626Q0001" and d["scope"] == ""   # description stored once, not twice
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_extract_import_filters_naics_detects_changes_and_inactivates(tmp_path):
    se = SessionLocal()
    try:
        rows = [_row("a1", "S-1", "HVAC A"), _row("a2", "S-2", "Paving", naics="237310"), _row("a3", "S-3", "HVAC C")]
        c1 = SYNC.import_extract_file(se, _write_extract(tmp_path, rows), naics_filter={"2382"})
        assert c1["rows"] == 3 and c1["kept"] == 2 and c1["new"] == 2
        rows2 = [_row("a1", "S-1", "HVAC A (amended title)")]          # a3 dropped from today's file
        c2 = SYNC.import_extract_file(se, _write_extract(tmp_path, rows2), naics_filter={"2382"})
        assert c2["updated"] == 1 and c2["deactivated"] == 1
        assert se.get(PublicNotice, "a3").active == "No"
        c3 = SYNC.import_extract_file(se, _write_extract(tmp_path, rows2), naics_filter={"2382"})
        assert c3["unchanged"] == 1 and c3["updated"] == 0 and c3["deactivated"] == 0
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_extract_rejects_unexpected_file(tmp_path):
    p = tmp_path / "bad.csv"; p.write_text("foo,bar\n1,2\n")
    se = SessionLocal()
    try:
        with pytest.raises(ValueError): SYNC.import_extract_file(se, str(p))
    finally: se.close()

def test_redaction_never_leaks_keys():
    s = SYNC.redact("GET https://api.sam.gov/opportunities/v2/search?api_key=SAM-1234abcd-5678-90ef-aaaa-bbbbccccdddd&limit=1000 failed")
    assert "1234abcd" not in s and "[redacted]" in s
    assert "abc" not in SYNC.redact("token=abcdef password=hunter2").replace("[redacted]", "")

def test_failed_download_is_failed_not_zero_and_alerts(monkeypatch):
    async def no_dl(path, retries=3): return False, 3, ("network", "connection reset", None)
    monkeypatch.setattr(SYNC, "download_extract", no_dl)
    run = asyncio.run(SYNC.run_extract_sync("test"))
    se = SessionLocal()
    try:
        r = se.get(SyncRun, run["id"])
        assert r.status == "failed" and r.error_kind == "network" and r.attempts == 3
        assert se.query(AdminAlert).filter(AdminAlert.kind == "extract_failed").count() == 1
        asyncio.run(SYNC.run_extract_sync("test"))           # second failure inside 12h: no duplicate alert
        assert se.query(AdminAlert).filter(AdminAlert.kind == "extract_failed").count() == 1
    finally: se.close()


def test_first_match_is_recovery_without_notifications_then_normal(tmp_path, auth, monkeypatch):
    sent = []
    async def fake_notif(cd, nfy): sent.append(len(nfy))
    monkeypatch.setattr(m, "send_notif", fake_notif)
    monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    past = (_date.today() - _td(days=3)).isoformat()
    rows = [_row("p1", "SOL-1", "HVAC Upgrade Building 4"), _row("p2", "SOL-2", "Closed HVAC job", due=past),
            _row("p3", "SOL-3", "Roofing", naics="238160"), _row("p4", "SOL-4", "Chiller Replacement", typ="Award Notice"),
            _row("p6", "SOL-6", "HVAC Market Research", typ="Sources Sought")]
    se = SessionLocal()
    try:
        cid = _cid(auth)
        manual = m.Opportunity(id="mine1", company_id=cid, title="My own entry", status="pursuing", notes="keep me", source="manual")
        se.add(manual); se.commit()
        SYNC.import_extract_file(se, _write_extract(tmp_path, rows), naics_filter=SYNC.all_company_naics(se))
        t = asyncio.run(m.run_matching(se, trigger="test"))
        got = se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.source == "sam.gov").all()
        assert [o.sam_notice_id for o in got] == ["p1"] and sent == [] and t["recovered_companies"] == 1
        assert got[0].scope.startswith("Replace HVAC") and got[0].location == "VA" and got[0].poc_email == "pat@va.gov"
        mine = se.get(Opportunity, "mine1"); assert mine.status == "pursuing" and mine.notes == "keep me"
        # Same file again: nothing added, success_zero, still no notifications
        asyncio.run(m.run_matching(se, trigger="test"))
        r = se.query(SyncRun).filter(SyncRun.kind == "match").order_by(SyncRun.started_at.desc()).first()
        assert r.status == "success_zero" and sent == []
        # A new notice after recovery notifies normally; an amendment with a new notice id but same title+agency is not duplicated
        rows2 = rows + [_row("p5", "SOL-5", "New HVAC Service Contract"), _row("p1b", "SOL-1", "HVAC Upgrade Building 4")]
        SYNC.import_extract_file(se, _write_extract(tmp_path, rows2), naics_filter=SYNC.all_company_naics(se))
        asyncio.run(m.run_matching(se, trigger="test"))
        ids = sorted(o.sam_notice_id for o in se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.source == "sam.gov").all())
        assert ids == ["p1", "p5"] and sent == [1]
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_refresh_needs_no_customer_key_and_reports_stale(auth, monkeypatch):
    se = SessionLocal()
    try:
        se.query(SyncRun).delete(); se.commit()
        se.add(SyncRun(id="old1", kind="extract", trigger="t", status="success", started_at=datetime.utcnow() - _td(hours=50), finished_at=datetime.utcnow() - _td(hours=50), counts={})); se.commit()
    finally: se.close()
    calls = []
    async def fake_sync(trigger="scheduled"): calls.append(trigger); return {"status": "failed"}
    monkeypatch.setattr(SYNC, "run_extract_sync", fake_sync)
    r = client.post("/api/sam-refresh", headers=auth, json={"days_back": 5, "min_score": 40})
    assert r.status_code == 200 and calls == ["manual"] and "hours ago" in r.json()["message"]
    d = client.get("/api/data-status", headers=auth).json()
    assert d["stale"] is True and set(d) == {"last_success_at", "hours_since_success", "stale"}
    assert client.get("/api/health/sync").status_code == 503
    se = SessionLocal()
    try:
        asyncio.run(SYNC.watchdog(se))
        assert se.query(AdminAlert).filter(AdminAlert.kind == "sync_stale").count() == 1
    finally: se.close()

def test_admin_health_is_admin_only_and_has_no_keys(auth, monkeypatch):
    client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"],
        "naics": ["238220"], "bonding_capacity": 2_000_000, "regions": ["VA"], "sam_api_key": "SAM-secret-key-value-1234567890abcdef"})
    assert client.get("/api/admin/health", headers=auth).status_code == 403
    monkeypatch.setenv("ADMIN_EMAILS", "t@example.com")
    r = client.get("/api/admin/health", headers=auth)
    assert r.status_code == 200 and "secret-key" not in r.text and r.json()["companies"]

def test_onboarding_no_longer_asks_for_key(auth):
    steps = client.get("/api/onboarding", headers=auth).json()["steps"]
    assert not any("API key" in s["label"] for s in steps)
