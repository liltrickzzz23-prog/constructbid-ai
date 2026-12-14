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
SYNC.STORE_ALL = True   # most tests load notices directly; the NAICS-filtered default has its own test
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
        with pytest.raises(SYNC.ImportRejected): SYNC.import_extract_file(se, str(p))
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
        se.query(CompanySync).filter(CompanySync.company_id == cid).delete(); se.commit()   # as if never matched
        manual = m.Opportunity(id="mine1", company_id=cid, title="My own entry", status="pursuing", notes="keep me", source="manual")
        se.add(manual); se.commit()
        SYNC.import_extract_file(se, _write_extract(tmp_path, rows), naics_filter=SYNC.all_company_naics(se))
        t = asyncio.run(m.run_matching(se, trigger="test"))
        got = se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.source == "sam.gov").all()
        assert [o.sam_notice_id for o in got] == ["p1"] and sent == [] and t["backfilled_companies"] == 1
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
        assert ids == ["p1b", "p5"] and sent == [1]    # p1's row now points at its newer notice p1b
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

from app import access as ACCESS

def _set_trial(se, cid, ended):
    c = se.get(Company, cid); c.plan_status = "trial"; c.trial_ends_at = datetime.utcnow() + _td(days=-1 if ended else 10); se.commit()

def test_expired_trial_keeps_data_but_loses_premium_and_matching(tmp_path, auth, monkeypatch):
    sent = []
    async def fake_notif(cd, nfy): sent.append(len(nfy))
    monkeypatch.setattr(m, "send_notif", fake_notif); monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    se = SessionLocal()
    try:
        cid = _cid(auth)
        _set_trial(se, cid, ended=True)
        n_before = se.query(Opportunity).filter(Opportunity.company_id == cid).count()
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("ex1", "EXP-1", "HVAC For Expired Account")]), naics_filter={"238220"})
        t = asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        assert t["paused_companies"] == 1 and se.query(Opportunity).filter(Opportunity.company_id == cid).count() == n_before and sent == []
        assert se.get(CompanySync, cid).paused_since is not None
        # Existing work stays readable and editable; premium is blocked with a clear message
        assert client.get("/api/opportunities", headers=auth).status_code == 200
        r = client.post("/api/sam-refresh", headers=auth, json={"days_back": 5, "min_score": 40})
        assert r.status_code == 402 and r.json()["code"] == "access_required" and "saved work" in r.json()["detail"]
        assert client.post("/api/ask-ai", headers=auth, json={"opportunity_id": "x", "question": "q"}).status_code == 402
        me = client.get("/api/me", headers=auth).json()["company"]
        assert me["access"]["active"] is False and me["access"]["reason"] == "trial_expired"
        # Reactivation: silent backfill of what's currently active, then normal behavior
        se.get(Company, cid).plan_status = "active"; se.commit()
        t = asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        assert t["backfilled_companies"] == 1 and sent == []
        assert se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.sam_notice_id == "ex1").count() == 1
        assert se.get(CompanySync, cid).paused_since is None
    finally:
        _set_trial(se, cid, ended=False); se.query(PublicNotice).delete(); se.commit(); se.close()

def test_complimentary_access_is_admin_only_and_overrides_expired_trial(auth, monkeypatch):
    se = SessionLocal()
    try:
        cid = _cid(auth); _set_trial(se, cid, ended=True)
        assert client.put(f"/api/admin/companies/{cid}/access", headers=auth, json={"complimentary": True}).status_code == 403
        monkeypatch.setenv("ADMIN_EMAILS", "t@example.com")
        async def noop(cid, trigger): pass
        monkeypatch.setattr(m, "match_one_company", noop)
        r = client.put(f"/api/admin/companies/{cid}/access", headers=auth, json={"complimentary": True, "note": "internal"})
        assert r.status_code == 200 and r.json()["access"]["reason"] == "complimentary"
        se.expire_all()
        assert ACCESS.has_access(se.get(Company, cid))
        assert client.get("/api/me", headers=auth).json()["company"]["plan_status"] == "complimentary"
        client.put(f"/api/admin/companies/{cid}/access", headers=auth, json={"complimentary": False})
        se.expire_all(); assert not ACCESS.has_access(se.get(Company, cid))
    finally:
        _set_trial(se, cid, ended=False); se.close()

def test_profile_naics_change_matches_immediately(tmp_path, auth):
    se = SessionLocal()
    try:
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("pv1", "PAVE-1", "Asphalt Paving Repairs", naics="237310")]))
    finally: se.close()
    client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC", "paving"], "certifications": ["SDVOSB"],
        "naics": ["238220", "237310"], "bonding_capacity": 2_000_000, "regions": ["VA"]})
    se = SessionLocal()
    try:
        cid = _cid(auth)
        assert se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.sam_notice_id == "pv1").count() == 1
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()
        client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"],
            "naics": ["238220"], "bonding_capacity": 2_000_000, "regions": ["VA"]})

def _good_rows(n, prefix="g"):
    return [_row(f"{prefix}{i}", f"S-{prefix}{i}", f"Notice {i}") for i in range(n)]

def test_bad_files_never_replace_good_data(tmp_path, monkeypatch):
    monkeypatch.setattr(SYNC, "MIN_ROWS", 50)
    se = SessionLocal()
    try:
        se.query(SyncRun).delete(); se.query(PublicNotice).delete(); se.commit()
        good = _write_extract(tmp_path, _good_rows(100))
        v = SYNC.validate_extract(se, good); c = SYNC.import_extract_file(se, good, deactivate=v["deactivate"])
        se.add(SyncRun(id="g1", kind="extract", trigger="t", status="success", started_at=datetime.utcnow(), finished_at=datetime.utcnow(), counts=c)); se.commit()
        assert se.query(PublicNotice).filter(PublicNotice.active != "No").count() == 100
        # 1) Truncated file (40% of last good): rejected outright, nothing changes
        small = tmp_path / "s"; small.mkdir()
        with pytest.raises(SYNC.ImportRejected) as e: SYNC.validate_extract(se, _write_extract(small, _good_rows(40)))
        assert e.value.kind == "incomplete"
        # 2) 70% file: new and changed notices applied, nothing marked inactive
        mid = tmp_path / "m"; mid.mkdir()
        v = SYNC.validate_extract(se, _write_extract(mid, _good_rows(70)))
        assert v["deactivate"] is False
        SYNC.import_extract_file(se, _write_extract(mid, _good_rows(70)), deactivate=False)
        assert se.query(PublicNotice).filter(PublicNotice.active != "No").count() == 100
        # 3) Changed format: rejected
        bad = tmp_path / "b"; bad.mkdir(); p = bad / "x.csv"; p.write_text("NoticeId,Headline\n1,x\n")
        with pytest.raises(SYNC.ImportRejected) as e: SYNC.validate_extract(se, str(p))
        assert e.value.kind == "format_changed"
        # 4) Failure mid-import rolls back everything
        later = tmp_path / "l"; later.mkdir()
        rows = _good_rows(100); rows[50]["Title"] = "CHANGED"
        orig = SYNC.row_to_notice; calls = {"n": 0}
        def boom(r):
            calls["n"] += 1
            if calls["n"] == 80: raise RuntimeError("disk full")
            return orig(r)
        monkeypatch.setattr(SYNC, "row_to_notice", boom)
        with pytest.raises(RuntimeError): SYNC.import_extract_file(se, _write_extract(later, rows))
        monkeypatch.setattr(SYNC, "row_to_notice", orig)
        assert se.get(PublicNotice, "g50").data["title"] == "Notice 50"
    finally:
        se.query(PublicNotice).delete(); se.query(SyncRun).delete(); se.commit(); se.close()

def test_rejected_file_alerts_and_keeps_data(tmp_path, monkeypatch):
    async def dl(path, retries=3):
        open(path, "w").write("NoticeId,Headline\n1,x\n"); return True, 1, {"bytes": 20, "last_modified": None}
    monkeypatch.setattr(SYNC, "download_extract", dl)
    r = asyncio.run(SYNC.run_extract_sync("test"))
    se = SessionLocal()
    try:
        run = se.get(SyncRun, r["id"])
        assert run.status == "failed" and run.error_kind == "format_changed"
        assert se.query(AdminAlert).filter(AdminAlert.kind == "extract_rejected").count() == 1
    finally: se.close()

def test_alert_email_uses_alert_only_key(monkeypatch):
    posts = []
    class C:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, headers=None, json=None): posts.append((url, headers, json)); return type('R', (), {'status_code': 200})()
    monkeypatch.setattr(SYNC.httpx, "AsyncClient", C)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setenv("ALERT_RESEND_API_KEY", "re_alertonly"); monkeypatch.setenv("ADMIN_ALERT_EMAIL", "ops@example.com")
    se = SessionLocal()
    try:
        assert asyncio.run(SYNC.alert(se, "test_email_kind", "Test alert with api_key=SECRET123"))
        a = se.query(AdminAlert).filter(AdminAlert.kind == "test_email_kind").first()
        assert a.delivered == "email" and posts[0][1]["Authorization"] == "Bearer re_alertonly"
        assert "SECRET123" not in posts[0][2]["text"] and posts[0][2]["to"] == ["ops@example.com"]
    finally: se.close()

def test_stale_source_file_detected():
    se = SessionLocal()
    try:
        se.query(SyncRun).delete(); se.commit()
        se.add(SyncRun(id="s1", kind="extract", trigger="t", status="success", started_at=datetime.utcnow(), finished_at=datetime.utcnow(),
            counts={"file_last_modified": (datetime.utcnow() - _td(hours=60)).strftime("%a, %d %b %Y %H:%M:%S GMT")})); se.commit()
        h = SYNC.health(se)
        assert h["hours_since_success"] < 1 and h["sam_file_age_hours"] > 59 and h["stale_for_admin"] and h["stale_for_customers"]
    finally:
        se.query(SyncRun).delete(); se.commit(); se.close()



def test_amendment_updates_deadline_but_not_user_work(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth)
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("am1", "AMEND-77", "HVAC Amend Test")]))
        asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        o = se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.sam_notice_id == "am1").first()
        o.status = "pursuing"; o.notes = "site visit booked"; o.value = 1234; se.commit(); oid = o.id
        later = (_date.today() + _td(days=45)).isoformat()
        a2 = _row("am2", "AMEND-77", "HVAC Amend Test", due=later); a2["PostedDate"] = "2026-12-12"; a2["Description"] = "Amendment 1: deadline extended."
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("am1", "AMEND-77", "HVAC Amend Test"), a2]))
        asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        se.expire_all(); o = se.get(Opportunity, oid)
        assert o.due_date == later and o.sam_notice_id == "am2" and o.scope.startswith("Amendment 1")
        assert o.status == "pursuing" and o.notes == "site visit booked" and o.value == 1234
        assert se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.sam_sol_number == "AMEND-77").count() == 1
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_new_naics_code_gets_a_targeted_import(tmp_path, auth, monkeypatch):
    monkeypatch.setattr(SYNC, "STORE_ALL", False); monkeypatch.setattr(SYNC, "MIN_ROWS", 1)
    rows = [_row("dr1", "DREDGE-1", "Harbor Dredging", naics="237990")] + [_row(f"o{i}", f"OT-{i}", f"Other {i}", naics="541511") for i in range(5)]
    path = _write_extract(tmp_path, rows)
    async def dl(p, retries=3):
        import shutil; shutil.copy(path, p); return True, 1, {"bytes": 1, "last_modified": "Mon, 14 Dec 2026 04:30:16 GMT"}
    monkeypatch.setattr(SYNC, "download_extract", dl)
    se = SessionLocal()
    try:
        se.query(SyncRun).delete(); se.query(PublicNotice).delete(); se.commit()
        assert SYNC.uncovered_naics(se, ["237990"]) == ["237990"]
    finally: se.close()
    client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC", "dredging"], "certifications": ["SDVOSB"],
        "naics": ["238220", "237990"], "bonding_capacity": 2_000_000, "regions": ["VA"]})
    se = SessionLocal()
    try:
        cid = _cid(auth)
        assert se.get(PublicNotice, "dr1") is not None and se.get(PublicNotice, "o1") is None      # only the new code was imported
        assert se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.sam_notice_id == "dr1").count() == 1
        assert SYNC.uncovered_naics(se, ["237990"]) == []
    finally:
        se.query(PublicNotice).delete(); se.query(SyncRun).delete(); se.commit(); se.close()
        client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"],
            "naics": ["238220"], "bonding_capacity": 2_000_000, "regions": ["VA"]})

def test_only_one_import_at_a_time():
    se = SessionLocal()
    try:
        se.add(SyncRun(id="busy1", kind="extract", trigger="t", status="running", started_at=datetime.utcnow(), counts={})); se.commit()
        assert asyncio.run(SYNC.run_extract_sync("test"))["status"] == "skipped_running"
    finally:
        se.query(SyncRun).delete(); se.commit(); se.close()

