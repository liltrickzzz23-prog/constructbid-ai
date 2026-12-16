"""Tests for the production SAM.gov recovery: central public-extract import, matching, monitoring.
Run from backend/:  python -m pytest tests -q   (throwaway SQLite, no network)."""
import os, sys, tempfile, asyncio, csv as _csv
import html as H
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
from app.database import init_db, SessionLocal, PublicNotice, SyncRun, AdminAlert, Opportunity, Company, CompanySync, CompanyAccess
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

def _row(nid, sol, title, typ="Solicitation", naics="238220", due=None, active="Yes", desc="Replace HVAC units in Building 4.", state="VA", dept="VETERANS AFFAIRS, DEPARTMENT OF", office="NETWORK CONTRACT OFFICE 6"):
    due = due or (_date.today() + _td(days=20)).isoformat() + "T14:00:00-05:00"
    r = dict.fromkeys(EXTRACT_HEADER, "")
    r.update({"NoticeId": nid, "Title": title, "Sol#": sol, "Department/Ind.Agency": dept, "Sub-Tier": dept,
        "Office": office, "PostedDate": "2026-12-10", "Type": typ, "BaseType": typ, "ResponseDeadLine": due, "NaicsCode": naics,
        "PopCity": "Salem" if state else "", "PopState": state, "PopZip": "24153" if state else "", "Active": active, "SetASideCode": "SDVOSBC",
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
        p1b = _row("p1b", "SOL-1", "HVAC Upgrade Building 4"); p1b["PostedDate"] = "2026-12-11"
        rows2 = rows + [_row("p5", "SOL-5", "New HVAC Service Contract"), p1b]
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


# ---------- release-gate checks on the production branch ----------

def test_same_title_different_solicitation_numbers_are_both_kept(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth)
        rows = [_row("gm1", "36C78626Q0001", "Grounds Maintenance HVAC Services"), _row("gm2", "36C78626Q0777", "Grounds Maintenance HVAC Services"),
                _row("gm3", "", "Grounds Maintenance HVAC Services")]      # no solicitation number: treated as the same work
        SYNC.import_extract_file(se, _write_extract(tmp_path, rows))
        asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        got = sorted(o.sam_notice_id for o in se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.title == "Grounds Maintenance HVAC Services").all())
        assert got == ["gm1", "gm2"]
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_archived_notice_is_flagged_not_presented_as_active(tmp_path, auth, monkeypatch):
    monkeypatch.setattr(SYNC, "MIN_ROWS", 1)
    se = SessionLocal()
    try:
        cid = _cid(auth)
        a = _write_extract(tmp_path, [_row("ar1", "ARCH-1", "HVAC Archive Test"), _row("ar2", "ARCH-2", "HVAC Still Open")])
        SYNC.import_extract_file(se, a); asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        b = tmp_path / "b"; b.mkdir()
        SYNC.import_extract_file(se, _write_extract(b, [_row("ar2", "ARCH-2", "HVAC Still Open")]))   # ar1 left SAM.gov's active file
        rows = {o["sam_notice_id"]: o for o in client.get("/api/opportunities", headers=auth).json() if o.get("sam_notice_id") in ("ar1", "ar2")}
        assert rows["ar1"]["sam_active"] is False and rows["ar2"]["sam_active"] is True
        # Still flagged after the central copy is trimmed
        pn = se.get(PublicNotice, "ar1"); pn.last_changed_at = datetime.utcnow() - _td(days=30); se.commit()
        assert SYNC.prune_inactive(se) == 1
        se.expire_all(); assert se.get(PublicNotice, "ar1").description_text is None
        rows = {o["sam_notice_id"]: o for o in client.get("/api/opportunities", headers=auth).json() if o.get("sam_notice_id") == "ar1"}
        assert rows["ar1"]["sam_active"] is False
        # Archived notices are never matched as new
        assert all(n["sam_notice_id"] != "ar1" for n in SYNC.candidate_notices(se, m.c2d(se.get(Company, cid))))
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_geography_setting_defaults_saves_and_classifies(tmp_path, auth):
    g = client.get("/api/settings/geo", headers=auth).json()
    assert g["default"] == "area_adjacent" and g["scope"] == "area_adjacent" and g["saved"] is False
    assert [o["value"] for o in g["options"]] == ["area", "area_adjacent", "nationwide", "outside"]
    se = SessionLocal()
    try:
        cid = _cid(auth)
        rows = [_row("gv1", "G-1", "HVAC In Virginia", state="VA"), _row("gv2", "G-2", "HVAC In West Virginia", state="WV"),
                _row("gv3", "G-3", "HVAC In California", state="CA"), _row("gv4", "G-4", "HVAC Location Missing", state="")]
        x = _row("gv5", "G-5", "HVAC Overseas", state=""); x["PopCountry"] = "JPN"; rows.append(x)
        SYNC.import_extract_file(se, _write_extract(tmp_path, rows)); asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        got = {o["sam_notice_id"]: o["geo"] for o in client.get("/api/opportunities", headers=auth).json() if (o.get("sam_notice_id") or "").startswith("gv")}
        assert got == {"gv1": "in_area", "gv2": "adjacent", "gv3": "outside", "gv4": "unknown", "gv5": "outside"}
        assert client.put("/api/settings/geo", headers=auth, json={"scope": "nationwide"}).status_code == 200
        assert client.get("/api/settings/geo", headers=auth).json()["scope"] == "nationwide"
        assert client.put("/api/settings/geo", headers=auth, json={"scope": "everywhere"}).status_code == 400
    finally:
        client.put("/api/settings/geo", headers=auth, json={"scope": "area_adjacent"})
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_alerts_follow_geography_and_nationwide_companies_get_everything(tmp_path, auth, monkeypatch):
    from app import geo as GEO
    assert GEO.default_scope({"regions": ["USA"]}) == "nationwide" and GEO.default_scope({"regions": []}) == "nationwide"
    assert GEO.visible("area_adjacent", "outside") is False and GEO.visible("area_adjacent", "outside", status="pursuing") is True
    sent = []
    async def fake_notif(cd, nfy): sent.append(sorted(x["title"] for x in nfy))
    monkeypatch.setattr(m, "send_notif", fake_notif); monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    se = SessionLocal()
    try:
        cid = _cid(auth)
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("seed", "SEED-1", "HVAC Seed")])); asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        b = tmp_path / "n"; b.mkdir()
        SYNC.import_extract_file(se, _write_extract(b, [_row("seed", "SEED-1", "HVAC Seed"), _row("nv", "N-VA", "HVAC Alert Virginia", state="VA"),
                                                        _row("nc", "N-CA", "HVAC Alert California", state="CA")]))
        asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        assert sent and sent[-1] == ["HVAC Alert Virginia"]
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_complimentary_access_expires_without_touching_billing(auth, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "t@example.com")
    async def noop(cid, trigger): pass
    monkeypatch.setattr(m, "match_one_company", noop)
    se = SessionLocal()
    try:
        cid = _cid(auth); c = se.get(Company, cid)
        c.plan_status = "trial"; c.trial_ends_at = datetime.utcnow() - _td(days=3); stripe_before = (c.stripe_customer_id, c.stripe_subscription_id); se.commit()
        r = client.put(f"/api/admin/companies/{cid}/access", headers=auth, json={"complimentary": True, "days": 30, "note": "Outage credit"})
        assert r.status_code == 200 and r.json()["expires_at"] and r.json()["access"]["reason"] == "complimentary"
        se.expire_all(); c = se.get(Company, cid)
        assert c.plan_status == "trial" and (c.stripe_customer_id, c.stripe_subscription_id) == stripe_before
        ca = se.get(CompanyAccess, cid); ca.expires_at = datetime.utcnow() - _td(minutes=1); se.commit()
        se.expire_all(); assert m.ACCESS.access_state(se.get(Company, cid))["reason"] == "trial_expired"
        assert client.put(f"/api/admin/companies/{cid}/access", headers=auth, json={"complimentary": True, "days": 0}).status_code == 400
    finally:
        c = se.get(Company, cid); c.trial_ends_at = datetime.utcnow() + _td(days=10)
        ca = se.get(CompanyAccess, cid)
        if ca: se.delete(ca)
        se.commit(); se.close()

def test_admin_endpoints_fail_closed(auth, monkeypatch):
    monkeypatch.delenv("ADMIN_EMAILS", raising=False)
    for method, path, body in (("get", "/api/admin/health", None), ("post", "/api/admin/sync-now", None),
                               ("put", f"/api/admin/companies/{_cid(auth)}/access", {"complimentary": True})):
        r = getattr(client, method)(path, headers=auth, **({"json": body} if body else {}))
        assert r.status_code == 403, (path, r.status_code)
        assert client.request(method.upper(), path, **({"json": body} if body else {})).status_code in (401, 403)   # signed out
    monkeypatch.setenv("ADMIN_EMAILS", "someone.else@example.com")
    assert client.get("/api/admin/health", headers=auth).status_code == 403
    monkeypatch.setenv("ADMIN_EMAILS", " T@Example.com ")
    assert client.get("/api/admin/health", headers=auth).status_code == 200

def test_alert_subject_names_environment_and_recovery_is_announced(tmp_path, monkeypatch):
    posts = []
    class C:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, headers=None, json=None): posts.append(json); return type('R', (), {'status_code': 200})()
    monkeypatch.setattr(SYNC.httpx, "AsyncClient", C); monkeypatch.setenv("ALERT_RESEND_API_KEY", "k"); monkeypatch.setenv("ADMIN_ALERT_EMAIL", "a@example.com")
    monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "1"); assert SYNC.env_label() == "STAGING"
    monkeypatch.delenv("COPY_TARGET_IS_PREVIEW"); assert SYNC.env_label() == "PRODUCTION"
    monkeypatch.setattr(SYNC, "MIN_ROWS", 1)
    path = _write_extract(tmp_path, [_row("rc1", "RC-1", "HVAC Recovery")])
    async def ok(p, retries=3):
        import shutil; shutil.copy(path, p); return True, 1, {"bytes": 1, "last_modified": "Mon, 14 Dec 2026 04:30:16 GMT"}
    async def bad(p, retries=3): return False, 3, ("network", "timeout", None)
    se = SessionLocal()
    try:
        se.query(SyncRun).delete(); se.query(AdminAlert).delete(); se.commit()
        monkeypatch.setattr(SYNC, "download_extract", ok); asyncio.run(SYNC.run_extract_sync("t"))
        monkeypatch.setattr(SYNC, "download_extract", bad); asyncio.run(SYNC.run_extract_sync("t")); asyncio.run(SYNC.run_extract_sync("t"))
        assert len([p for p in posts if "extract failed" in p["subject"]]) == 1           # second failure suppressed
        monkeypatch.setattr(SYNC, "download_extract", ok); asyncio.run(SYNC.run_extract_sync("t"))
        rec = [p for p in posts if "sync recovered" in p["subject"]]
        assert len(rec) == 1 and rec[0]["subject"].startswith("[PRODUCTION]") and "after 2 failed attempts" in rec[0]["text"]
        assert posts[0]["subject"].startswith("[PRODUCTION]") and posts[0]["text"].startswith("Environment: PRODUCTION")
    finally:
        se.query(SyncRun).delete(); se.query(PublicNotice).delete(); se.commit(); se.close()

def test_stage_never_regresses_and_deadlines_stay_with_their_notice(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); d1 = (_date.today() + _td(days=60)).isoformat()
        # Ocracoke case: solicitation with a deadline, then a later presolicitation-type notice with none: stays a solicitation
        s1 = _row("oc1", "140PP027R0023", "HVAC Ocracoke Repairs", typ="Solicitation", due=d1 + "T17:00:00-05:00"); s1["PostedDate"] = "2026-12-10"
        s2 = _row("oc2", "140PP027R0023", "HVAC Ocracoke Repairs", typ="Presolicitation", due=""); s2["PostedDate"] = "2026-12-11"; s2["ResponseDeadLine"] = ""
        # Dredge case reversed: presolicitation with a response date, then the solicitation without one: deadline becomes unknown
        p1 = _row("dr1", "W912PM27RA007", "HVAC Dredge Center", typ="Presolicitation", due=d1 + "T16:00:00-05:00"); p1["PostedDate"] = "2026-12-01"
        p2 = _row("dr2", "W912PM27RA007", "HVAC Dredge Center", typ="Solicitation"); p2["PostedDate"] = "2026-12-09"; p2["ResponseDeadLine"] = ""
        SYNC.import_extract_file(se, _write_extract(tmp_path, [s1, p1])); asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        b = tmp_path / "b"; b.mkdir()
        SYNC.import_extract_file(se, _write_extract(b, [s1, s2, p1, p2])); asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        se.expire_all()
        oc = se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.sam_sol_number == "140PP027R0023").one()
        dr = se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.sam_sol_number == "W912PM27RA007").one()
        assert oc.sam_type == "Solicitation" and oc.due_date == d1 and oc.sam_notice_id == "oc1"
        assert dr.sam_type == "Solicitation" and dr.due_date == "" and dr.sam_notice_id == "dr2"
        api = {o["sam_notice_id"]: o for o in client.get("/api/opportunities", headers=auth).json() if o.get("sam_notice_id") in ("oc1",)}
        assert api["oc1"]["deadline_raw"] == d1 + "T17:00:00-05:00"
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_old_rows_missing_from_todays_file_are_flagged(tmp_path, auth, monkeypatch):
    monkeypatch.setattr(SYNC, "STORE_ALL", False); monkeypatch.setattr(SYNC, "MIN_ROWS", 1)
    se = SessionLocal()
    try:
        cid = _cid(auth)
        se.add(m.Opportunity(id="old-api-1", company_id=cid, title="Pre-outage HVAC notice", naics="238220", source="sam.gov", sam_notice_id="gone-123", status="new"))
        se.add(m.Opportunity(id="old-api-2", company_id=cid, title="Pre-outage roofing notice", naics="238160", source="sam.gov", sam_notice_id="gone-456", status="new"))
        se.query(SyncRun).delete(); se.commit()
        rows = {o["id"]: o for o in client.get("/api/opportunities", headers=auth).json()}
        assert rows["old-api-1"]["sam_active"] is True            # no recent import: nothing claimed
        path = _write_extract(tmp_path, [_row("today1", "T-1", "HVAC Today")])
        async def dl(p, retries=3):
            import shutil; shutil.copy(path, p); return True, 1, {"bytes": 1, "last_modified": "Mon, 14 Dec 2026 04:30:16 GMT"}
        monkeypatch.setattr(SYNC, "download_extract", dl)
        asyncio.run(SYNC.run_extract_sync("t"))
        rows = {o["id"]: o for o in client.get("/api/opportunities", headers=auth).json()}
        assert rows["old-api-1"]["sam_active"] is False           # its NAICS was imported today and it isn't there
        assert rows["old-api-2"]["sam_active"] is True            # 238160 isn't a code the file was imported for: unknown, not claimed
    finally:
        se.query(m.Opportunity).filter(m.Opportunity.id.in_(["old-api-1", "old-api-2"])).delete(synchronize_session=False)
        se.query(PublicNotice).delete(); se.query(SyncRun).delete(); se.commit(); se.close()

def test_backfill_never_goes_out_in_a_digest_and_new_items_do(tmp_path, auth, monkeypatch):
    digests = []
    async def cap(cd, items, label): digests.append(sorted(i["title"] for i in items))
    monkeypatch.setattr(m, "send_opportunity_digest", cap); monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    async def nonotif(cd, nfy): pass
    monkeypatch.setattr(m, "send_notif", nonotif)
    se = SessionLocal()
    try:
        cid = _cid(auth); c = se.get(Company, cid)
        client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"], "naics": ["238220"],
                   "bonding_capacity": 2_000_000, "regions": ["VA"], "notify_email": "t@example.com", "digest_frequency": "daily", "notify_min_score": 40})
        se.query(CompanySync).filter(CompanySync.company_id == cid).delete(); se.commit()
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("bf1", "BF-1", "HVAC Backfilled One"), _row("bf2", "BF-2", "HVAC Backfilled Two")]))
        asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        m.digest_tracker.clear(); se.expire_all()
        asyncio.run(m.maybe_send_digest(se, se.get(Company, cid), m.c2d(se.get(Company, cid))))
        assert digests == []
        b = tmp_path / "n"; b.mkdir()
        SYNC.import_extract_file(se, _write_extract(b, [_row("bf1", "BF-1", "HVAC Backfilled One"), _row("bf2", "BF-2", "HVAC Backfilled Two"), _row("nw1", "NW-1", "HVAC Genuinely New")]))
        asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        m.digest_tracker.clear(); se.expire_all()
        asyncio.run(m.maybe_send_digest(se, se.get(Company, cid), m.c2d(se.get(Company, cid))))
        assert digests == [["HVAC Genuinely New"]]
    finally:
        client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"], "naics": ["238220"],
                   "bonding_capacity": 2_000_000, "regions": ["VA"], "digest_frequency": "off"})
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_suffixed_solicitation_numbers_are_one_procurement():
    B = SYNC._sol_base
    assert B("36C24227B00050001") == B("36C24227B0005") and B("19SP5026Q0012AMENDMENT1") == B("19SP5026Q0012")
    assert B("19SP5026Q0012QUESTIONSANDANSWERS2") == "19SP5026Q0012" and B("36C26126R00310003") == B("36C26126R00310004")
    assert B("N6247026R0017") != B("N6247027R0017") and B("W911SG26QA028") != B("W911SG26QA040")
    assert B("ABC123456") != B("ABC12345") and B("36C26326Q09481") != B("36C26326Q0948")
    va = "VETERANS AFFAIRS, DEPARTMENT OF.NETWORK CONTRACT OFFICE 6"
    assert SYNC._same_procurement(va, "36C24227B0005", "Seal and Stripe Parking Lots", {"agency": va, "sam_sol_number": "36C24227B00050001", "title": "Seal and Stripe Parking Lots"})
    assert not SYNC._same_procurement(va, "36C24227B0005", "Seal and Stripe Parking Lots", {"agency": va, "sam_sol_number": "36C24227B00050001", "title": "Elevator Modernization"})
    assert not SYNC._same_procurement("AGENCY A", "RFQ1", "Chiller", {"agency": "AGENCY B", "sam_sol_number": "RFQ1", "title": "Chiller"})
    assert not SYNC._same_procurement("", "RFQ1", "Chiller", {"agency": "", "sam_sol_number": "RFQ1", "title": "Chiller"})

def test_amendment_with_suffixed_number_updates_the_same_row(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); later = (_date.today() + _td(days=50)).isoformat()
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("sx1", "36C24227B0005", "HVAC Seal Parking Lots")]))
        asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        a = _row("sx2", "36C24227B00050001", "HVAC Seal Parking Lots", due=later); a["PostedDate"] = "2026-12-13"
        b = tmp_path / "b"; b.mkdir()
        SYNC.import_extract_file(se, _write_extract(b, [_row("sx1", "36C24227B0005", "HVAC Seal Parking Lots"), a]))
        asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        rows = se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.title == "HVAC Seal Parking Lots").all()
        assert len(rows) == 1 and rows[0].due_date == later
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_rejected_customer_email_raises_admin_alert(monkeypatch):
    class R:
        status_code = 403
        text = "x"
        def json(self): return {"message": "You can only send testing emails to your own email address"}
    se = SessionLocal()
    try:
        se.query(AdminAlert).filter(AdminAlert.kind == "email_rejected").delete(); se.commit()
        asyncio.run(m._email_result(R()))
        a = se.query(AdminAlert).filter(AdminAlert.kind == "email_rejected").one()
        assert "403" in a.message and "testing emails" in a.message
        class OK: status_code = 200
        asyncio.run(m._email_result(OK()))
        assert se.query(AdminAlert).filter(AdminAlert.kind == "email_rejected").count() == 1
    finally: se.close()


# ---------- regression: same-notice updates and false duplicates (review of f883d61) ----------

def _fresh(se, cid):
    se.query(PublicNotice).delete()
    se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.source == "sam.gov").delete(synchronize_session=False)
    se.query(CompanySync).filter(CompanySync.company_id == cid).delete(); se.commit()

def _run(se, tmp_path, cid, rows, name):
    d = tmp_path / name; d.mkdir()
    SYNC.import_extract_file(se, _write_extract(d, rows)); asyncio.run(m.run_matching(se, trigger="test", company_ids={cid})); se.expire_all()

def _mine(se, cid): return se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.source == "sam.gov").all()

def test_same_notice_id_updated_deadline_reaches_the_customer(tmp_path, auth, monkeypatch):
    sent = []
    async def cap(cd, nfy): sent.append(len(nfy))
    monkeypatch.setattr(m, "send_notif", cap); monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        d10 = (_date.today() + _td(days=26)).isoformat(); d17 = (_date.today() + _td(days=33)).isoformat()
        _run(se, tmp_path, cid, [_row("same1", "SAME-1", "HVAC Same Notice", due=d10 + "T14:00:00-05:00")], "a")
        o = _mine(se, cid)[0]; o.status = "pursuing"; o.notes = "Bid team assigned"; o.value = 750000; o.outcome = ""; se.commit()
        _run(se, tmp_path, cid, [_row("same1", "SAME-1", "HVAC Same Notice", due=d17 + "T16:30:00-05:00")], "b")
        o = _mine(se, cid)[0]
        assert o.due_date == d17 and o.status == "pursuing" and o.notes == "Bid team assigned" and o.value == 750000
        api = [x for x in client.get("/api/opportunities", headers=auth).json() if x.get("sam_notice_id") == "same1"][0]
        assert api["deadline_raw"] == d17 + "T16:30:00-05:00"
        assert sent == []                                   # an update is not a new-opportunity alert
    finally:
        _fresh(se, cid); se.close()

def test_same_notice_id_updated_details_propagate(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        _run(se, tmp_path, cid, [_row("same2", "SAME-2", "HVAC Original Title", desc="Original scope.")], "a")
        r = _row("same2", "SAME-2", "HVAC Revised Title", typ="Combined Synopsis/Solicitation", desc="Revised scope with new building.", state="MD")
        r["PrimaryContactEmail"] = "new.co@va.gov"; r["PrimaryContactFullname"] = "New Officer"; r["SetASideCode"] = "SBA"
        _run(se, tmp_path, cid, [r], "b")
        o = _mine(se, cid)[0]
        assert (o.title, o.scope, o.poc_email, o.poc_name, o.location, o.sam_type) == ("HVAC Revised Title", "Revised scope with new building.", "new.co@va.gov", "New Officer", "MD", "Combined Synopsis/Solicitation")
        assert o.set_aside != "SDVOSB" and "Small" in o.set_aside
    finally:
        _fresh(se, cid); se.close()

def test_unchanged_notice_is_not_rewritten(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        rows = [_row("st1", "STABLE-1", "HVAC Stable Notice")]
        _run(se, tmp_path, cid, rows, "a")
        _run(se, tmp_path, cid, rows, "b")
        assert se.get(CompanySync, cid).last_counts.get("updated", 0) == 0
    finally:
        _fresh(se, cid); se.close()

def test_existing_row_without_description_gets_it_in_recovery(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        se.add(m.Opportunity(id="api-era-1", company_id=cid, title="HVAC Pre-outage Notice", agency="VETERANS AFFAIRS, DEPARTMENT OF", naics="238220",
                             source="sam.gov", sam_notice_id="desc1", sam_sol_number="DESC-1", scope="https://api.sam.gov/prod/opportunities/v1/noticedesc?noticeid=desc1",
                             status="saved", notes="keep"))
        se.commit()
        _run(se, tmp_path, cid, [_row("desc1", "DESC-1", "HVAC Pre-outage Notice", desc="Full description text from the daily file.")], "a")
        o = se.get(Opportunity, "api-era-1")
        assert o.scope == "Full description text from the daily file." and o.status == "saved" and o.notes == "keep"
    finally:
        se.query(Opportunity).filter(Opportunity.id == "api-era-1").delete(); _fresh(se, cid); se.close()

def test_prefix_sharing_numbers_from_different_agencies_stay_separate(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        _run(se, tmp_path, cid, [_row("pa1", "ABC12345", "HVAC Roofing Replacement", dept="AGENCY A")], "a")
        _run(se, tmp_path, cid, [_row("pa1", "ABC12345", "HVAC Roofing Replacement", dept="AGENCY A"), _row("pb1", "ABC123456", "HVAC Paving Repairs", dept="AGENCY B")], "b")
        assert sorted(o.sam_notice_id for o in _mine(se, cid)) == ["pa1", "pb1"]
    finally:
        _fresh(se, cid); se.close()

def test_prefix_sharing_numbers_same_agency_unrelated_work_stay_separate(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        _run(se, tmp_path, cid, [_row("pc1", "ABC12345", "HVAC Roofing Replacement")], "a")
        _run(se, tmp_path, cid, [_row("pc1", "ABC12345", "HVAC Roofing Replacement"), _row("pc2", "ABC123456", "HVAC Paving Repairs")], "b")
        assert sorted(o.sam_notice_id for o in _mine(se, cid)) == ["pc1", "pc2"]
    finally:
        _fresh(se, cid); se.close()

def test_identical_numbers_from_different_agencies_stay_separate(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        _run(se, tmp_path, cid, [_row("ia1", "RFQ-2027-001", "HVAC Chiller Service", dept="AGENCY A")], "a")
        _run(se, tmp_path, cid, [_row("ia1", "RFQ-2027-001", "HVAC Chiller Service", dept="AGENCY A"), _row("ib1", "RFQ-2027-001", "HVAC Chiller Service", dept="AGENCY B")], "b")
        assert sorted(o.sam_notice_id for o in _mine(se, cid)) == ["ia1", "ib1"]
    finally:
        _fresh(se, cid); se.close()

def test_recognised_amendment_suffixes_join_the_same_procurement(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid); later = (_date.today() + _td(days=55)).isoformat()
        base = [_row("am-a", "36C24227B0005", "Z1DA--528A5-27-504 Seal and Stripe Parking Lots HVAC"),
                _row("am-b", "19SP5026Q0012", "Boiler Upgrade HVAC U.S. Embassy Madrid", dept="STATE, DEPARTMENT OF"),
                _row("am-c", "36C26126R00310003", "Z2DZ--Modernize Generator Project HVAC")]
        _run(se, tmp_path, cid, base, "a")
        a1 = _row("am-a2", "36C24227B00050001", "Z1DA--528A5-27-504 Seal and Stripe Parking Lots HVAC", due=later); a1["PostedDate"] = "2026-12-13"
        b1 = _row("am-b2", "19SP5026Q0012AMENDMENT1", "Boiler Upgrade HVAC U.S. Embassy Madrid", dept="STATE, DEPARTMENT OF"); b1["PostedDate"] = "2026-12-13"
        c1 = _row("am-c2", "36C26126R00310004", "Z2DZ--Modernize Generator Project HVAC"); c1["PostedDate"] = "2026-12-13"
        _run(se, tmp_path, cid, base + [a1, b1, c1], "b")
        mine = _mine(se, cid)
        assert len(mine) == 3
        assert {o.sam_notice_id for o in mine} == {"am-a2", "am-b2", "am-c2"} and [o.due_date for o in mine if o.sam_notice_id == "am-a2"] == [later]
    finally:
        _fresh(se, cid); se.close()

def test_presolicitation_then_solicitation_is_one_procurement(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        p = _row("rel1", "W912DY27R0042", "HVAC Plant Upgrade Fort Novosel", typ="Presolicitation"); p["PostedDate"] = "2026-12-01"
        s_ = _row("rel2", "W912DY-27-R-0042", "HVAC Plant Upgrade, Fort Novosel", typ="Solicitation"); s_["PostedDate"] = "2026-12-12"
        _run(se, tmp_path, cid, [p], "a"); _run(se, tmp_path, cid, [p, s_], "b")
        mine = _mine(se, cid)
        assert len(mine) == 1 and mine[0].sam_type == "Solicitation"
    finally:
        _fresh(se, cid); se.close()

def test_recurring_procurements_with_new_numbers_stay_separate(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        rows = [_row("rc26", "N6247026R0017", "HVAC Base Operations Support NSA Annapolis", dept="DEPT OF THE NAVY"),
                _row("rc27", "N6247027R0017", "HVAC Base Operations Support NSA Annapolis", dept="DEPT OF THE NAVY"),
                _row("rc-a", "36C26326Q0948", "HVAC Window Washing Services"), _row("rc-b", "36C26326Q09481", "HVAC Window Washing Services")]
        _run(se, tmp_path, cid, rows, "a")
        assert len(_mine(se, cid)) == 4                     # FY26 vs FY27; and a 1-digit tail is not a recognised amendment pattern: kept
    finally:
        _fresh(se, cid); se.close()

def test_admin_is_reminded_before_complimentary_access_ends():
    se = SessionLocal()
    try:
        se.query(AdminAlert).filter(AdminAlert.kind == "complimentary_ending").delete()
        c = se.query(Company).first()
        ca = se.get(CompanyAccess, c.id) or CompanyAccess(company_id=c.id)
        ca.complimentary = True; ca.expires_at = datetime.utcnow() + _td(days=5); se.merge(ca); se.commit()
        asyncio.run(SYNC.watchdog(se))
        a = se.query(AdminAlert).filter(AdminAlert.kind == "complimentary_ending").one()
        assert "within 7 days" in a.message
    finally:
        ca = se.get(CompanyAccess, c.id)
        if ca: se.delete(ca)
        se.commit(); se.close()

def test_same_day_notices_do_not_swap_places_and_second_pass_is_quiet(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        dA = (_date.today() + _td(days=30)).isoformat(); dB = (_date.today() + _td(days=40)).isoformat()
        a = _row("sd-a", "36C25226B0030", "HVAC Lie-Down Yard", due=dA); a["PostedDate"] = "2026-12-09 15:00:00"
        b = _row("sd-b", "36C25226B0030", "HVAC Lie-Down Yard", due=dB); b["PostedDate"] = "2026-12-09 09:00:00"   # same day, earlier
        _run(se, tmp_path, cid, [a], "a")                                    # the row starts on the later notice A
        for i in range(3):
            _run(se, tmp_path, cid, [a, b], f"p{i}")
            o = _mine(se, cid)
            assert len(o) == 1 and o[0].sam_notice_id == "sd-a" and o[0].due_date == dA
        assert se.get(CompanySync, cid).last_counts.get("updated", 0) == 0
    finally:
        _fresh(se, cid); se.close()

def test_qa_suffix_on_a_standard_number_is_the_same_procurement():
    assert SYNC._sol_base("19SP5027Q0002QA2") == "19SP5027Q0002" and SYNC._sol_base("QA1") == "QA1" and SYNC._sol_base("QA419SP5027Q0002") == "QA419SP5027Q0002"


# --- Review of 6ef966b: identical numbers with unrelated work, and deadlines corrected into the past ---

def test_identical_number_same_office_unrelated_titles_stay_separate(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        d1 = (_date.today() + _td(days=21)).isoformat()
        a = _row("un-a", "36C24626Q0500", "Roof Replacement", due=d1, desc="Replace HVAC units and the roof on Building 4.")
        _run(se, tmp_path, cid, [a], "a")
        o = _mine(se, cid); assert len(o) == 1
        o[0].status = "pursuing"; o[0].notes = "Site visit booked"; o[0].value = 410000; se.commit()
        b = _row("un-b", "36C24626Q0500", "Chiller Maintenance", desc="Annual HVAC chiller maintenance, Building 9."); b["PostedDate"] = "2026-12-13"
        _run(se, tmp_path, cid, [a, b], "b")
        mine = {o.sam_notice_id: o for o in _mine(se, cid)}
        assert set(mine) == {"un-a", "un-b"}
        orig = mine["un-a"]
        assert (orig.title, orig.status, orig.notes, orig.value, orig.due_date) == ("Roof Replacement", "pursuing", "Site visit booked", 410000, d1)
        assert "roof" in orig.scope.lower() and mine["un-b"].status == "new" and mine["un-b"].title == "Chiller Maintenance"
        _run(se, tmp_path, cid, [a, b], "c")                     # repeat run: nothing moves, nothing rewritten
        assert se.get(CompanySync, cid).last_counts.get("updated", 0) == 0 and len(_mine(se, cid)) == 2
    finally:
        _fresh(se, cid); se.close()

def test_identical_number_different_offices_of_one_agency_stay_separate(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        a = _row("of-a", "RFQ-0042", "HVAC Chiller Service", dept="DEPT OF DEFENSE", office="W912DR USACE BALTIMORE")
        _run(se, tmp_path, cid, [a], "a")
        o = _mine(se, cid)[0]; o.status = "pursuing"; o.notes = "Baltimore bid"; se.commit()
        b = _row("of-b", "RFQ-0042", "HVAC Chiller Service", dept="DEPT OF DEFENSE", office="N40085 NAVFAC MID-ATLANTIC"); b["PostedDate"] = "2026-12-13"
        c = _row("of-c", "RFQ-0042", "HVAC Duct Cleaning", dept="DEPT OF DEFENSE", office="FA4890 ACC AMIC"); c["PostedDate"] = "2026-12-13"
        _run(se, tmp_path, cid, [a, b, c], "b")
        mine = {o.sam_notice_id: o for o in _mine(se, cid)}
        assert set(mine) == {"of-a", "of-b", "of-c"}
        assert (mine["of-a"].status, mine["of-a"].notes, mine["of-a"].agency.endswith("BALTIMORE")) == ("pursuing", "Baltimore bid", True)
    finally:
        _fresh(se, cid); se.close()

def test_amendment_with_identical_number_and_agreeing_title_still_updates(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid); later = (_date.today() + _td(days=45)).isoformat()
        a = _row("ex-a", "36C24626Q0600", "HVAC Roof Top Unit Replacement Bldg 7")
        _run(se, tmp_path, cid, [a], "a")
        o = _mine(se, cid)[0]; o.status = "pursuing"; se.commit()
        b = _row("ex-b", "36C24626Q0600", "HVAC Roof Top Unit Replacement Bldg 7 Amendment 0001", due=later); b["PostedDate"] = "2026-12-13"
        _run(se, tmp_path, cid, [a, b], "b")
        mine = _mine(se, cid)
        assert len(mine) == 1 and mine[0].sam_notice_id == "ex-b" and mine[0].due_date == later and mine[0].status == "pursuing"
    finally:
        _fresh(se, cid); se.close()

def test_same_notice_deadline_corrected_into_the_past_reaches_the_customer(tmp_path, auth, monkeypatch):
    sent = []
    async def cap(cd, nfy): sent.append(len(nfy))
    monkeypatch.setattr(m, "send_notif", cap); monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        wk = (_date.today() + _td(days=7)).isoformat(); yday = (_date.today() - _td(days=1)).isoformat()
        _run(se, tmp_path, cid, [_row("past1", "PAST-1", "HVAC Past Correction", due=wk + "T14:00:00-05:00")], "a")
        o = _mine(se, cid)[0]; o.status = "pursuing"; o.notes = "Pricing done"; o.value = 99000; se.commit()
        _run(se, tmp_path, cid, [_row("past1", "PAST-1", "HVAC Past Correction", due=yday + "T14:00:00-05:00")], "b")
        o = _mine(se, cid)[0]
        assert o.due_date == yday and (o.status, o.notes, o.value) == ("pursuing", "Pricing done", 99000)
        api = [x for x in client.get("/api/opportunities", headers=auth).json() if x.get("sam_notice_id") == "past1"][0]
        assert api["expired"] is True and api["deadline_raw"] == yday + "T14:00:00-05:00"
        _run(se, tmp_path, cid, [_row("past1", "PAST-1", "HVAC Past Correction", due=yday + "T14:00:00-05:00")], "c")
        assert se.get(CompanySync, cid).last_counts.get("updated", 0) == 0
        assert sent == []
    finally:
        _fresh(se, cid); se.close()

def test_amendment_moving_deadline_into_the_past_reaches_the_customer(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        wk = (_date.today() + _td(days=7)).isoformat(); yday = (_date.today() - _td(days=1)).isoformat()
        a = _row("pa-a", "36C24626Q0700", "HVAC Boiler Replacement", due=wk)
        _run(se, tmp_path, cid, [a], "a")
        b = _row("pa-b", "36C24626Q0700", "HVAC Boiler Replacement", due=yday); b["PostedDate"] = "2026-12-13"
        _run(se, tmp_path, cid, [a, b], "b")
        mine = _mine(se, cid)
        assert len(mine) == 1 and mine[0].sam_notice_id == "pa-b" and mine[0].due_date == yday
    finally:
        _fresh(se, cid); se.close()

def test_expired_notices_are_not_new_discoveries_or_alerts(tmp_path, auth, monkeypatch):
    sent = []
    async def cap(cd, nfy): sent.append([x["title"] for x in nfy])
    monkeypatch.setattr(m, "send_notif", cap); monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        _run(se, tmp_path, cid, [_row("ex-seed", "SEED-1", "HVAC Seed")], "a")          # recovery pass done
        yday = (_date.today() - _td(days=1)).isoformat()
        _run(se, tmp_path, cid, [_row("ex-seed", "SEED-1", "HVAC Seed"), _row("ex-old", "OLD-1", "HVAC Already Closed", due=yday),
                                 _row("ex-new", "NEW-1", "HVAC Open Opportunity")], "b")
        ids = {o.sam_notice_id for o in _mine(se, cid)}
        assert "ex-old" not in ids and "ex-new" in ids
        assert sent == [["HVAC Open Opportunity"]]
    finally:
        _fresh(se, cid); se.close()

def test_rows_sharing_a_notice_id_are_all_corrected_and_second_pass_is_quiet(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _cid(auth); _fresh(se, cid)
        d1 = (_date.today() + _td(days=9)).isoformat(); d2 = (_date.today() + _td(days=16)).isoformat()
        _run(se, tmp_path, cid, [_row("dupid", "DUPID-1", "HVAC Shared Notice", due=d1)], "a")
        o = _mine(se, cid)[0]                              # a pre-existing duplicate row holding the same notice ID
        se.add(Opportunity(id="sam-dupcopy", company_id=cid, title=o.title, agency=o.agency, naics=o.naics, due_date=d1, source="sam.gov",
                           status="pursuing", notes="mine", sam_notice_id="dupid", sam_sol_number=o.sam_sol_number, sam_type=o.sam_type)); se.commit()
        _run(se, tmp_path, cid, [_row("dupid", "DUPID-1", "HVAC Shared Notice", due=d2)], "b")
        assert sorted(o.due_date for o in _mine(se, cid)) == [d2, d2]
        assert se.get(Opportunity, "sam-dupcopy").notes == "mine" and se.get(Opportunity, "sam-dupcopy").status == "pursuing"
        _run(se, tmp_path, cid, [_row("dupid", "DUPID-1", "HVAC Shared Notice", due=d2)], "c")
        assert se.get(CompanySync, cid).last_counts.get("updated", 0) == 0
    finally:
        _fresh(se, cid); se.close()


# --- Customer email gateway: switch, test addresses, logging, failure alerts, webhooks ---
from app import email_out as EMAIL
from app.database import EmailLog

class _FakeResp:
    def __init__(self, code, body): self.status_code = code; self._b = body; self.text = str(body)
    def json(self): return self._b

def _fake_client(calls, code=200, body=None, exc=None):
    class C:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, headers=None, json=None):
            calls.append(json)
            if exc: raise exc
            return _FakeResp(code, body if body is not None else {"id": "em_123"})
    return C

def _clear_email(se):
    se.query(EmailLog).delete(); se.query(AdminAlert).delete(); se.commit()

def test_customer_email_off_by_default_sends_nothing_and_logs(monkeypatch):
    calls = []; monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client(calls))
    monkeypatch.delenv("CUSTOMER_EMAIL_MODE", raising=False); monkeypatch.setenv("RESEND_API_KEY", "re_test")
    se = SessionLocal(); _clear_email(se)
    try:
        st = asyncio.run(EMAIL.send_customer("notification", "customer@example.com", "s", "<p>x</p>", company_id="c1"))
        assert st == "suppressed_off" and calls == []
        row = se.query(EmailLog).one(); assert row.to_masked == "cu***@example.com" and row.status == "suppressed_off"
    finally:
        _clear_email(se); se.close()

def test_customer_email_test_mode_only_reaches_approved_addresses(monkeypatch):
    calls = []; monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client(calls))
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "test"); monkeypatch.setenv("CUSTOMER_EMAIL_TEST_ADDRESSES", "me@test.dev")
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    se = SessionLocal(); _clear_email(se)
    try:
        assert asyncio.run(EMAIL.send_customer("digest", "Me@Test.dev", "s", "h")) == "sent"
        assert asyncio.run(EMAIL.send_customer("digest", "customer@example.com", "s", "h")) == "suppressed_not_test_address"
        assert [c["to"] for c in calls] == [["Me@Test.dev"]]
        assert se.query(EmailLog).filter(EmailLog.status == "sent").one().provider_id == "em_123"
        # admin test sends: approved addresses only, even when the switch is fully on
        monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on")
        assert asyncio.run(EMAIL.send_customer("test", "customer@example.com", "s", "h", test=True)) == "suppressed_not_test_address"
    finally:
        _clear_email(se); se.close()

def test_rejected_and_failed_sends_are_logged_and_alerted(monkeypatch):
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on"); monkeypatch.setenv("RESEND_API_KEY", "re_test")
    se = SessionLocal(); _clear_email(se)
    try:
        monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client([], code=403, body={"message": "domain not verified"}))
        assert asyncio.run(EMAIL.send_customer("notification", "a@b.com", "s", "h")) == "rejected"
        monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client([], exc=OSError("network down")))
        assert asyncio.run(EMAIL.send_customer("weekly", "a@b.com", "s", "h")) == "error"
        se.expire_all()
        assert {r.status for r in se.query(EmailLog).all()} == {"rejected", "error"}
        assert "domain not verified" in se.query(EmailLog).filter(EmailLog.status == "rejected").one().detail
        assert {a.kind for a in se.query(AdminAlert).all()} == {"email_rejected", "email_failed"}
    finally:
        _clear_email(se); se.close()

def test_signup_onboarding_email_respects_the_switch(monkeypatch):
    calls = []; monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client(calls))
    monkeypatch.delenv("CUSTOMER_EMAIL_MODE", raising=False); monkeypatch.setenv("RESEND_API_KEY", "re_test")
    se = SessionLocal(); _clear_email(se)
    try:
        r = client.post("/api/signup", json={"email": "newco@example.com", "password": "pw123456", "company_name": "New Co"})
        assert r.status_code == 200 and calls == []
        assert se.query(EmailLog).filter(EmailLog.kind == "onboarding").one().status == "suppressed_off"
    finally:
        _clear_email(se); se.close()

def test_admin_email_test_renders_real_data_for_test_addresses_only(tmp_path, auth, monkeypatch):
    calls = []; monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client(calls))
    monkeypatch.setenv("ADMIN_EMAILS", "t@example.com"); monkeypatch.setenv("CUSTOMER_EMAIL_TEST_ADDRESSES", "t@example.com")
    monkeypatch.delenv("CUSTOMER_EMAIL_MODE", raising=False); monkeypatch.setenv("RESEND_API_KEY", "re_test")
    se = SessionLocal(); _clear_email(se)
    try:
        cid = _cid(auth); _fresh(se, cid)
        _run(se, tmp_path, cid, [_row("em1", "EM-1", "HVAC Chiller Replacement Bldg 2")], "a")
        assert client.post("/api/admin/email/test", headers=auth, json={"kind": "weekly", "to": "someone@else.com"}).status_code == 400
        for k in ("notification", "digest", "onboarding", "weekly"):
            r = client.post("/api/admin/email/test", headers=auth, json={"kind": k, "to": "t@example.com"})
            assert r.status_code == 200 and r.json()["status"] == "sent", (k, r.text)
        subjects = [c["subject"] for c in calls]; html = calls[0]["html"]
        assert len(calls) == 4 and all(c["to"] == ["t@example.com"] for c in calls)
        assert "HVAC Chiller Replacement Bldg 2" in html and "Test preview" in html and "Manage email settings" in html
        assert "Win" not in calls[3]["html"]                                    # weekly report shows no invented win rate
        st = client.get("/api/admin/email/status", headers=auth).json()
        assert st["mode"] == "off" and st["last_7_days"].get("sent") == 4 and "re_test" not in str(st)
    finally:
        _fresh(se, cid); _clear_email(se); se.close()

def test_resend_webhook_marks_bounces_and_alerts(monkeypatch):
    import base64, hmac, hashlib, json as _j, time as _t
    secret = "whsec_" + base64.b64encode(b"k" * 24).decode(); monkeypatch.setenv("RESEND_WEBHOOK_SECRET", secret)
    se = SessionLocal(); _clear_email(se)
    try:
        se.add(EmailLog(id="l1", kind="digest", to_masked="cu***@x.com", subject="s", status="sent", provider_id="em_9")); se.commit()
        body = _j.dumps({"type": "email.bounced", "data": {"email_id": "em_9", "bounce": {"type": "Permanent", "message": "mailbox does not exist"}}}).encode()
        ts = str(int(_t.time())); sig = base64.b64encode(hmac.new(b"k" * 24, f"msg1.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
        assert client.post("/api/webhooks/resend", content=body, headers={"svix-id": "msg1", "svix-timestamp": ts, "svix-signature": "v1," + sig}).json()["handled"] == "bounced"
        assert client.post("/api/webhooks/resend", content=body, headers={"svix-id": "msg1", "svix-timestamp": ts, "svix-signature": "v1,bad"}).status_code == 401
        se.expire_all()
        assert se.get(EmailLog, "l1").status == "bounced" and "mailbox does not exist" in se.get(EmailLog, "l1").detail
        assert se.query(AdminAlert).filter(AdminAlert.kind == "email_bounced").count() == 1
    finally:
        _clear_email(se); se.close()

def test_contract_sync_never_waits_on_email(tmp_path, auth, monkeypatch):
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on"); monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client([], exc=OSError("email provider down")))
    monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    se = SessionLocal(); _clear_email(se)
    try:
        cid = _cid(auth); _fresh(se, cid)
        client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"], "naics": ["238220"],
                   "bonding_capacity": 2_000_000, "regions": ["VA"], "notify_enabled": True, "notify_email": "t@example.com"})
        _run(se, tmp_path, cid, [_row("sy1", "SY-1", "HVAC Seed Notice")], "a")              # recovery
        _run(se, tmp_path, cid, [_row("sy1", "SY-1", "HVAC Seed Notice"), _row("sy2", "SY-2", "HVAC New Notice")], "b")
        assert {o.sam_notice_id for o in _mine(se, cid)} == {"sy1", "sy2"}               # sync completed despite the email failure
        se.expire_all(); assert se.query(EmailLog).filter(EmailLog.kind == "notification", EmailLog.status == "error").count() == 1
    finally:
        _fresh(se, cid); _clear_email(se); se.close()

def test_test_notification_reports_the_real_outcome(tmp_path, auth, monkeypatch):
    calls = []; monkeypatch.setenv("RESEND_API_KEY", "re_test")
    se = SessionLocal(); _clear_email(se)
    try:
        cid = _cid(auth); _fresh(se, cid)
        client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"], "naics": ["238220"],
                   "bonding_capacity": 2_000_000, "regions": ["VA"], "notify_enabled": True, "notify_email": "owner@testco.com"})
        _run(se, tmp_path, cid, [_row("tn1", "TN-1", "HVAC Boiler Retrofit Bldg 9")], "a")
        monkeypatch.delenv("CUSTOMER_EMAIL_MODE", raising=False)
        monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client(calls))
        r = client.post("/api/test-notification", headers=auth).json()
        assert r["status"] == "suppressed_off" and r["sent"] is False and "paused" in r["message"] and calls == []
        monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on")
        r = client.post("/api/test-notification", headers=auth).json()
        assert r["status"] == "sent" and r["sent"] is True and "ow***@testco.com" in r["message"]
        assert "HVAC Boiler Retrofit Bldg 9" in calls[0]["html"] and "TEST Notification" not in calls[0]["html"]   # real matches, no sample data
        monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client([], code=403, body={"message": "not verified"}))
        r = client.post("/api/test-notification", headers=auth).json()
        assert r["status"] == "rejected" and r["sent"] is False and "alerted" in r["message"]
        monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client([], exc=OSError("down")))
        assert client.post("/api/test-notification", headers=auth).json()["status"] == "error"
        se.expire_all(); assert all(x.is_test for x in se.query(EmailLog).filter(EmailLog.kind == "notification").all())
    finally:
        _fresh(se, cid); _clear_email(se); se.close()

def test_test_sends_never_hold_back_scheduled_customer_emails(tmp_path, auth, monkeypatch):
    import datetime as _dtm
    calls = []; monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client(calls))
    monkeypatch.setenv("ADMIN_EMAILS", "t@example.com"); monkeypatch.setenv("CUSTOMER_EMAIL_TEST_ADDRESSES", "t@example.com")
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on"); monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    class Monday(_dtm.date):
        @classmethod
        def today(cls): d = _dtm.date.today(); return cls.fromordinal(d.toordinal() - d.weekday())
    se = SessionLocal(); _clear_email(se)
    try:
        cid = _cid(auth); _fresh(se, cid)
        client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"], "naics": ["238220"],
                   "bonding_capacity": 2_000_000, "regions": ["VA"], "notify_enabled": True, "notify_email": "owner@testco.com"})
        _run(se, tmp_path, cid, [_row("ts1", "TS-1", "HVAC Weekly Seed")], "a")
        assert client.post("/api/admin/email/test", headers=auth, json={"kind": "weekly", "to": "t@example.com"}).json()["status"] == "sent"
        assert client.post("/api/admin/email/test", headers=auth, json={"kind": "digest", "to": "t@example.com"}).json()["status"] == "sent"
        client.post("/api/test-notification", headers=auth)
        se.expire_all()
        assert se.query(EmailLog).filter(EmailLog.is_test == True).count() == 3 and se.query(EmailLog).filter(EmailLog.is_test == False).count() == 0
        day0 = datetime.combine(_date.today(), datetime.min.time())
        assert m._emailed_since(se, cid, "weekly", day0) is False and m._emailed_since(se, cid, "digest", day0) is False
        monkeypatch.setattr(m, "date", Monday)
        comp = se.get(Company, cid)
        asyncio.run(m.maybe_send_weekly_report(se, comp, m.c2d(comp))); se.expire_all()
        real = se.query(EmailLog).filter(EmailLog.kind == "weekly", EmailLog.is_test == False).all()
        assert len(real) == 1 and real[0].status == "sent" and calls[-1]["to"] == ["owner@testco.com"]   # the scheduled report still went out
        asyncio.run(m.maybe_send_weekly_report(se, comp, m.c2d(comp))); se.expire_all()
        assert se.query(EmailLog).filter(EmailLog.kind == "weekly", EmailLog.is_test == False).count() == 1   # and only once
    finally:
        _fresh(se, cid); _clear_email(se); se.close()

def test_staging_password_gate_protects_everything_but_the_signed_webhook(monkeypatch):
    monkeypatch.setenv("PREVIEW_PASSWORD", "staging-pw"); monkeypatch.setenv("RESEND_WEBHOOK_SECRET", "whsec_" + "a2V5a2V5a2V5a2V5a2V5a2V5")
    r = client.get("/api/company"); assert r.status_code == 401 and "WWW-Authenticate" in r.headers
    assert client.post("/api/login", json={"email": "t@example.com", "password": "pw123456"}).status_code == 401
    import base64 as _b
    ok = client.get("/api/health/sync", headers={"Authorization": "Basic " + _b.b64encode(b"x:staging-pw").decode()})
    assert ok.status_code in (200, 503)
    w = client.post("/api/webhooks/resend", content=b"{}", headers={"svix-id": "1", "svix-timestamp": "1", "svix-signature": "v1,x"})
    assert w.status_code == 401 and "WWW-Authenticate" not in w.headers           # reached the handler, which rejected the bad signature
    monkeypatch.delenv("PREVIEW_PASSWORD")

def test_staging_refuses_to_start_without_protection(monkeypatch):
    monkeypatch.setenv("COPY_TARGET_IS_PREVIEW", "1"); monkeypatch.delenv("PREVIEW_PASSWORD", raising=False)
    assert "PREVIEW_PASSWORD" in m.staging_protection_problem()
    monkeypatch.setenv("PREVIEW_PASSWORD", "x"); assert m.staging_protection_problem() is None
    monkeypatch.delenv("COPY_TARGET_IS_PREVIEW"); monkeypatch.setenv("RAILWAY_SERVICE_NAME", "constructbid-preview"); monkeypatch.delenv("PREVIEW_PASSWORD")
    assert m.staging_protection_problem() is not None                       # recognised by service name too
    monkeypatch.setenv("RAILWAY_SERVICE_NAME", "web"); assert m.staging_protection_problem() is None   # the live service is unaffected
    saved = list(m.app.user_middleware)
    try:
        monkeypatch.setenv("RAILWAY_SERVICE_NAME", "constructbid-preview"); monkeypatch.setenv("PREVIEW_PASSWORD", "x")
        m.app.user_middleware[:] = [x for x in saved if getattr(x, "kwargs", {}).get("dispatch") is not m.preview_gate]
        assert "gate is not installed" in m.staging_protection_problem()
    finally:
        m.app.user_middleware[:] = saved

def _signed(body_obj, secret_raw=b"k" * 24, msg_id="m1"):
    import base64, hmac, hashlib, json as _j, time as _t
    body = _j.dumps(body_obj).encode(); ts = str(int(_t.time()))
    sig = base64.b64encode(hmac.new(secret_raw, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
    return body, {"svix-id": msg_id, "svix-timestamp": ts, "svix-signature": "v1," + sig}

def test_outage_credit_extends_once_on_confirmed_delivery_with_existing_date_as_floor(monkeypatch):
    import base64
    from app.database import OutageCredit, WebhookEvent
    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", "whsec_" + base64.b64encode(b"k" * 24).decode())
    se = SessionLocal(); _clear_email(se)
    try:
        se.query(OutageCredit).delete(); se.query(WebhookEvent).delete(); se.query(CompanyAccess).filter(CompanyAccess.company_id.in_(["oc1", "oc2", "oc3"])).delete(synchronize_session=False)
        floor = datetime(2027, 1, 14, 5, 8); late_floor = datetime(2027, 3, 1)
        for cid, exp, pid, test in (("oc1", floor, "em_a", False), ("oc2", late_floor, "em_b", False), ("oc3", floor, "em_c", True)):
            se.add(CompanyAccess(company_id=cid, complimentary=True, expires_at=exp, note="Outage credit"))
            se.add(EmailLog(id="log-" + cid, kind="outage_credit", company_id=cid, to_masked="x", subject="s", status="sent", provider_id=pid, is_test=test))
            se.add(OutageCredit(company_id=cid, email_log_id="log-" + cid, provider_id=pid, sent_at=datetime(2027, 1, 2), status="sent"))
        se.commit()
        ev = lambda pid, when, typ="email.delivered": {"type": typ, "created_at": when, "data": {"email_id": pid, "created_at": "2027-01-02T10:00:00Z"}}
        b, h = _signed(ev("em_a", "2027-01-02T10:05:00Z"), msg_id="d1")
        assert client.post("/api/webhooks/resend", content=b, headers=h).json()["handled"] == "delivered:extended"
        assert client.post("/api/webhooks/resend", content=b, headers=h).json()["handled"] == "duplicate"        # same delivery re-sent
        b2, h2 = _signed(ev("em_a", "2027-01-20T09:00:00Z"), msg_id="d2")                                       # a second, later 'delivered' event
        assert client.post("/api/webhooks/resend", content=b2, headers=h2).json()["handled"] == "delivered:already_applied"
        b3, h3 = _signed(ev("em_b", "2027-01-02T10:05:00Z"), msg_id="d3")                                       # current date already later
        assert client.post("/api/webhooks/resend", content=b3, headers=h3).json()["handled"] == "delivered:kept"
        b4, h4 = _signed(ev("em_c", "2027-01-02T10:05:00Z"), msg_id="d4")                                       # a test send never extends
        assert client.post("/api/webhooks/resend", content=b4, headers=h4).json()["handled"] == "delivered"
        se.expire_all()
        assert se.get(CompanyAccess, "oc1").expires_at == datetime(2027, 2, 1, 10, 5)          # delivery + 30 days
        assert se.get(CompanyAccess, "oc2").expires_at == late_floor and se.get(CompanyAccess, "oc3").expires_at == floor
        assert se.get(OutageCredit, "oc1").extended_from == floor and se.get(OutageCredit, "oc1").delivered_at == datetime(2027, 1, 2, 10, 5)
    finally:
        se.query(OutageCredit).delete(); se.query(WebhookEvent).delete(); se.query(CompanyAccess).filter(CompanyAccess.company_id.in_(["oc1", "oc2", "oc3"])).delete(synchronize_session=False)
        _clear_email(se); se.close()

def test_outage_credit_bounce_keeps_date_and_alerts(monkeypatch):
    import base64
    from app.database import OutageCredit, WebhookEvent
    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", "whsec_" + base64.b64encode(b"k" * 24).decode())
    se = SessionLocal(); _clear_email(se)
    try:
        se.query(OutageCredit).delete(); se.query(WebhookEvent).delete()
        floor = datetime(2027, 1, 14, 5, 8)
        se.add(CompanyAccess(company_id="ob1", complimentary=True, expires_at=floor))
        se.add(EmailLog(id="log-ob1", kind="outage_credit", company_id="ob1", to_masked="x", subject="s", status="sent", provider_id="em_z"))
        se.add(OutageCredit(company_id="ob1", provider_id="em_z", status="sent")); se.commit()
        b, h = _signed({"type": "email.bounced", "data": {"email_id": "em_z", "bounce": {"type": "Permanent", "message": "no such user"}}}, msg_id="b1")
        client.post("/api/webhooks/resend", content=b, headers=h); se.expire_all()
        assert se.get(CompanyAccess, "ob1").expires_at == floor and se.get(OutageCredit, "ob1").status == "bounced"
        assert se.query(AdminAlert).filter(AdminAlert.kind == "outage_credit_undelivered").count() == 1
        b2, h2 = _signed({"type": "email.delivered", "created_at": "2027-01-03T00:00:00Z", "data": {"email_id": "em_z"}}, msg_id="b2")
        client.post("/api/webhooks/resend", content=b2, headers=h2); se.expire_all()       # a later delivery after a retry still counts
        assert se.get(CompanyAccess, "ob1").expires_at == datetime(2027, 2, 2)
    finally:
        se.query(OutageCredit).delete(); se.query(WebhookEvent).delete(); se.query(CompanyAccess).filter(CompanyAccess.company_id == "ob1").delete()
        _clear_email(se); se.close()

def test_outage_email_situations_render_honestly():
    from app import email_templates as TPL
    from datetime import date as D
    assert TPL.outage_situation(D(2026, 8, 7), D(2026, 8, 21), None) == "signed_up_during"
    assert TPL.outage_situation(D(2026, 5, 19), D(2026, 6, 2), D(2026, 5, 19)) == "ended_before"
    assert TPL.outage_situation(D(2026, 5, 29), D(2026, 8, 6), D(2026, 7, 24)) == "during"
    top = [{"title": "Z2DA--Replace Air Handling Units Bldg 4", "agency": "VA.250-NETWORK CONTRACT OFFICE 10", "due_date": "2027-01-27", "score": 95}]
    base = {"open": 12, "due_14": 3, "top": top, "signed_up": D(2026, 5, 29), "trial_end": D(2026, 8, 6), "first_match": D(2026, 7, 24)}
    for sit, needle in (("during", "nothing reached your dashboard until July 24"), ("ended_before", "Since your trial ended in August"),
                        ("signed_up_during", "your trial ended without a single match")):
        subj, html, text = TPL.outage_credit({"name": "Acme LLC"}, "samuel amoako", dict(base, situation=sit))
        assert needle in text and "Hi Samuel," in text and "Replace Air Handling Units Bldg 4" in text and "Z2DA--" not in text
        assert "30 days of complimentary access, starting today" in text and "https://constructbidai.com/dashboard" in html
        assert "API key" not in text and "immediately" not in text.lower() and "2027-0" not in subj
        assert not _re_date.search(text.replace("2027", "")), text      # no fixed end date promised
        assert "—" not in text                                           # no em dashes in customer copy

import re as _re_mod
_re_date = _re_mod.compile(r"(January|February|March) \d{1,2}, \d{4}")

def test_outage_send_endpoint_rules(tmp_path, auth, monkeypatch):
    from app.database import OutageCredit
    calls = []; monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client(calls))
    monkeypatch.setenv("ADMIN_EMAILS", "t@example.com"); monkeypatch.setenv("CUSTOMER_EMAIL_TEST_ADDRESSES", "t@example.com")
    monkeypatch.setenv("RESEND_API_KEY", "re_test"); monkeypatch.delenv("CUSTOMER_EMAIL_MODE", raising=False)
    se = SessionLocal(); _clear_email(se)
    try:
        cid = _cid(auth); _fresh(se, cid); se.query(OutageCredit).delete(); se.commit()
        _run(se, tmp_path, cid, [_row("os1", "OS-1", "HVAC Outage Seed")], "a")
        assert client.post("/api/admin/outage-credit/send", headers=auth, json={"company_id": cid}).status_code == 400   # not approved
        monkeypatch.setattr(m, "OUTAGE_CREDIT_COMPANIES", [cid])
        r = client.post("/api/admin/outage-credit/send", headers=auth, json={"company_id": cid}).json()
        assert r["status"] == "suppressed_off" and calls == []                                                           # switch off: nothing sent
        assert client.post("/api/admin/outage-credit/send", headers=auth, json={"company_id": cid, "test_to": "x@y.com"}).status_code == 400
        r = client.post("/api/admin/outage-credit/send", headers=auth, json={"company_id": cid, "test_to": "t@example.com"}).json()
        assert r["status"] == "sent" and calls[-1]["to"] == ["t@example.com"] and "HVAC Outage Seed" in calls[-1]["html"]
        se.expire_all(); assert se.get(OutageCredit, cid).provider_id is None                                            # a test send never arms the extension
        monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on")
        assert client.post("/api/admin/outage-credit/send", headers=auth, json={"company_id": cid}).json()["status"] == "sent"
        se.expire_all(); assert se.get(OutageCredit, cid).provider_id == "em_123"
        assert client.post("/api/admin/outage-credit/send", headers=auth, json={"company_id": cid}).status_code == 409   # never twice
    finally:
        _fresh(se, cid); se.query(OutageCredit).delete(); se.commit(); _clear_email(se); se.close()


def test_email_design_links_reasons_and_mobile():
    from app import email_templates as TPL, links as LINKS
    co = {"id": "co-test1", "name": "Acme LLC", "naics": ["238220"], "services": ["HVAC", "air handling", "plumbing"], "certifications": ["SDVOSB"],
          "regions": ["VA"], "bonding_capacity": 2_000_000}
    o = {"id": "sam-abc123", "sam_notice_id": "N123", "title": "Z1DA--Replace Air Handling Units Bldg 4", "agency": "VA.NETWORK CONTRACT OFFICE 6",
         "location": "VA", "naics": "238220", "due_date": (_date.today() + _td(days=5)).isoformat(), "set_aside": "SDVOSB", "value": 1_250_000,
         "score": 88, "reasons": ["✓ NAICS 238220 — exact match", "✓ SDVOSB matches", "✓ Good: hvac, air handling, improve, site", "✓ In VA"]}
    subj, html, text = TPL.notification(co, [o], unsubscribe_url="https://constructbidai.com/email/unsubscribe?x=1")
    link = LINKS.opp_link("co-test1", o)
    assert H.escape(link) in html and link in text and "Z1DA--" not in html
    assert "Why it fits:" in html and "classified under NAICS 238220, one of your codes" in html
    assert "mentions air handling, a service you list" in html and "HVAC" not in html.split("Why it fits:")[1].split("</div>")[0]   # only services the notice really mentions
    assert "improve" not in html.split("Why it fits:")[1].split("</div>")[0]
    assert "set aside for SDVOSBs, and your profile lists SDVOSB certification" in html and "Confirm your SDVOSB certification is current" in html
    assert "qualify" not in html.lower()                                                    # never claims confirmed eligibility
    assert "Virginia, inside your service area" in html and "within your $2.0M bonding capacity" in html
    assert "Strong fit" in html and "5 days left" in html and "Value $1.2M" in html
    assert 'name="viewport"' in html and "max-width:600px" in html and "@media (max-width:620px)" in html
    assert "Unsubscribe from these emails" in html and "Manage email settings" in html and H.escape(LINKS.settings_link("co-test1")) in html
    assert "Test preview" not in html and "[Test preview]" not in subj

def test_email_practical_fit_matches_the_dashboard_rules():
    from app import email_templates as TPL, fit as FIT
    co = {"id": "co-t2", "name": "Acme", "naics": ["236220"], "services": ["renovation"], "certifications": [], "regions": ["VA"], "bonding_capacity": 1_000_000}
    base = {"naics": "236220", "due_date": (_date.today() + _td(days=30)).isoformat(), "title": "Clinic renovation", "set_aside": "Small Business"}
    strong = dict(base, id="a", location="VA", value=500_000, score=90, reasons=["✓ NAICS 236220 — exact match", "✓ Small business", "✓ In VA"])
    noloc = dict(base, id="b", location="", score=92, reasons=["✓ NAICS 236220 — exact match", "✓ Small business"])
    far = dict(base, id="c", location="CA", score=86, reasons=["✓ NAICS 236220 — exact match", "△ CA outside"])
    bond = dict(base, id="d", location="VA", value=3_000_000, score=85, reasons=["✓ NAICS 236220 — exact match", "✗ $3.0M exceeds bonding"])
    sdv = dict(base, id="e", location="VA", set_aside="SDVOSB", score=35, reasons=["⚠ DISQUALIFIED", "✗ SDVOSB required"])
    A = {k: FIT.assess(v, co) for k, v in {"strong": strong, "noloc": noloc, "far": far, "bond": bond, "sdv": sdv}.items()}
    assert A["strong"]["label"] == "Strong fit" and A["strong"]["practical"]
    assert A["noloc"]["label"] == "Strong technical match" and "the place of performance isn't listed in the SAM.gov notice" in A["noloc"]["check"]
    assert A["far"]["label"] == "Good match, outside your area" and not A["far"]["practical"]
    assert A["bond"]["label"] == "Good match, bonding risk" and not A["bond"]["practical"]
    assert A["sdv"]["label"] == "Not eligible"
    assert "confirm you meet the size standard for NAICS 236220" in A["strong"]["check"]
    order = [o["id"] for o in FIT.email_order([far, sdv, noloc, bond, strong], co)]
    assert order[:2] == ["b", "a"] and order[2:] == ["c", "d"] or order[2:] == ["d", "c"]
    assert "e" not in order                         # practical first, ineligible never emailed
    subj, html, _ = TPL.notification(co, [sdv])
    assert "0 new" in subj or "Clinic" not in html                                       # an ineligible notice produces no card
    s2, h2, t2 = TPL.digest(co, [strong], "Daily Digest", test_preview=True)
    assert s2.startswith("[Test preview]") and "Test preview." in h2 and t2.startswith("[Test preview]") and "added since your last digest" in h2
    s3, h3, _ = TPL.digest(co, [strong], "Daily Digest")
    assert not s3.startswith("[Test") and "Test preview" not in h3 and "1 new match added" in h3
    s4, h4, _ = TPL.notification(co, [strong], test_preview=True)
    assert s4.startswith("[Test preview]") and "A real alert lists only opportunities added" in h4

def test_unsubscribe_one_click_and_confirmation(auth, monkeypatch):
    from app import email_out as EO
    from app.database import CompanySetting as CS
    se = SessionLocal()
    try:
        cid = _cid(auth)
        assert client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"], "naics": ["238220"],
                   "bonding_capacity": 2_000_000, "regions": ["VA"], "notify_enabled": True, "notify_email": "o@t.co", "digest_frequency": "daily"}).status_code == 200
        url = EO.unsubscribe_url(cid, "notification"); q = url.split("?", 1)[1]
        assert client.get("/email/unsubscribe?" + q).status_code == 200                 # a GET (link scanner) changes nothing
        se.expire_all(); assert se.get(Company, cid).notify_enabled is True
        assert "isn't valid" in client.post("/email/unsubscribe?" + q.replace("&s=", "&s=bad")).text
        r = client.post("/email/unsubscribe?" + q, content=b"List-Unsubscribe=One-Click", headers={"Content-Type": "application/x-www-form-urlencoded"})
        assert "Done" in r.text; se.expire_all(); assert se.get(Company, cid).notify_enabled is False
        q2 = EO.unsubscribe_url(cid, "digest").split("?", 1)[1]
        from urllib.parse import parse_qs
        f = {k: v[0] for k, v in parse_qs(q2).items()}
        client.post("/email/unsubscribe", content=f"c={f['c']}&k=digest&s={f['s']}".encode(), headers={"Content-Type": "application/x-www-form-urlencoded"})
        se.expire_all(); assert se.get(Company, cid).digest_frequency == "off"
        q3 = EO.unsubscribe_url(cid, "weekly").split("?", 1)[1]
        client.post("/email/unsubscribe?" + q3); se.expire_all(); assert se.get(CS, cid).weekly_report is False
        assert client.get("/api/settings/email", headers=auth).json() == {"weekly_report": False}
        assert client.put("/api/settings/email", headers=auth, json={"weekly_report": True}).json()["weekly_report"] is True
        assert EO.unsub_headers(cid, "weekly")["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
        assert EO.unsubscribe_url(cid, "onboarding") is None
    finally:
        c = se.get(Company, cid); c.notify_enabled = True; c.digest_frequency = "weekly"; se.commit(); se.close()

def test_weekly_report_respects_setting_and_never_counts_recovered_opportunities(tmp_path, auth, monkeypatch):
    import datetime as _dtm
    from app.database import CompanySetting as CS
    calls = []; monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client(calls))
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on"); monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    class Monday(_dtm.date):
        @classmethod
        def today(cls): d = _dtm.date.today(); return cls.fromordinal(d.toordinal() - d.weekday())
    se = SessionLocal(); _clear_email(se)
    try:
        cid = _cid(auth); _fresh(se, cid)
        r = client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"], "naics": ["238220"],
                   "bonding_capacity": 2_000_000, "regions": ["VA"], "notify_enabled": True, "notify_email": "owner@testco.com", "digest_frequency": "daily"})
        assert r.status_code == 200, r.text
        _run(se, tmp_path, cid, [_row(f"rc{i}", f"RC-{i}", f"HVAC Recovered Job {i}") for i in range(5)], "a")   # recovery backfill
        comp = se.get(Company, cid)
        assert m.weekly_stats(se, cid, m.c2d(comp))["new_this_week"] == 0                # backfill is not "new"
        asyncio.run(m.maybe_send_digest(se, comp, m.c2d(comp)))
        assert not [c for c in calls if "Digest" in c["subject"]]                         # and never goes out in a digest
        monkeypatch.setattr(m, "date", Monday)
        cs_ = se.get(CS, cid) or CS(company_id=cid); cs_.weekly_report = False; se.merge(cs_); se.commit()
        asyncio.run(m.maybe_send_weekly_report(se, comp, m.c2d(comp))); assert not [c for c in calls if "Your week" in c["subject"]]
        cs_ = se.get(CS, cid); cs_.weekly_report = True; se.commit()
        asyncio.run(m.maybe_send_weekly_report(se, comp, m.c2d(comp)))
        w = [c for c in calls if "Your week" in c["subject"]]
        assert len(w) == 1 and w[0]["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click" and "0 new matches" in w[0]["subject"]
    finally:
        _fresh(se, cid); _clear_email(se); se.close()

def test_certificate_monitor_alerts_when_renewal_stalls(monkeypatch):
    from datetime import datetime as DT
    se = SessionLocal(); se.query(AdminAlert).delete(); se.commit()
    try:
        days = {"a.example": 60, "b.example": 12}
        def fake(h, **k):
            if h == "c.example": raise OSError("refused")
            return days[h]
        monkeypatch.setattr(SYNC, "cert_days_left", fake); SYNC._cert_checked.update(at=None, result={})
        r = asyncio.run(SYNC.check_certificates(se, hosts=["a.example"], now=DT(2027, 1, 1)))
        assert r == {"a.example": 60} and se.query(AdminAlert).count() == 0
        SYNC._cert_checked.update(at=None)
        asyncio.run(SYNC.check_certificates(se, hosts=["a.example", "b.example", "c.example"], now=DT(2027, 1, 2))); se.expire_all()
        a = se.query(AdminAlert).filter(AdminAlert.kind == "certificate").one()
        assert "b.example expires in 12 days" in a.message and "c.example could not be checked" in a.message and "a.example" not in a.message
        asyncio.run(SYNC.check_certificates(se, hosts=["b.example"], now=DT(2027, 1, 2, 5)))   # once a day only
        assert se.query(AdminAlert).count() == 1
    finally:
        se.query(AdminAlert).delete(); se.commit(); se.close()

def test_place_of_performance_state_comes_from_the_zip_when_sam_leaves_it_blank():
    base = {"notice_id": "Z1", "title": "Repair roof", "active": "Yes", "deadline": "2027-02-01T14:00:00-05:00", "naics": "238160"}
    assert SYNC.row_to_notice({**base, "pop_state": "", "pop_zip": "22030-1234"})["location"] == "VA"
    assert SYNC.row_to_notice({**base, "pop_state": "MD", "pop_zip": "22030"})["location"] == "MD"          # SAM.gov's own state wins
    assert SYNC.row_to_notice({**base, "pop_state": "", "pop_zip": "09012"})["location"] == ""             # military mail: no state
    assert SYNC.row_to_notice({**base, "pop_state": "", "pop_zip": "10115", "pop_country": "DEU"})["location"] == ""   # foreign
    assert SYNC.row_to_notice({**base, "pop_state": "", "pop_zip": ""})["location"] == ""

def test_no_duplicate_alerts_daily_cap_and_digest_never_repeats(monkeypatch):
    from app.database import SentItem
    calls = []; monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client(calls))
    monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on"); monkeypatch.setenv("RESEND_API_KEY", "re_test")
    se = SessionLocal(); _clear_email(se); se.query(SentItem).delete(); se.commit()
    co = {"id": "co-dup1", "name": "Dup Co", "notify_enabled": True, "notify_email": "owner@dup.co", "naics": ["236220"], "regions": ["VA"]}
    def opp(i): return {"id": f"d{i}", "sam_notice_id": f"DN{i}", "title": f"Job {i}", "location": "VA", "naics": "236220",
                        "due_date": (_date.today() + _td(days=20)).isoformat(), "score": 85, "reasons": ["✓ NAICS 236220 — exact match", "✓ In VA"]}
    try:
        assert asyncio.run(m.send_notif(co, [opp(1), opp(2)])) == "sent"
        assert asyncio.run(m.send_notif(co, [opp(1), opp(2)])) is None            # same notices again (restart, re-import): nothing sent
        assert asyncio.run(m.send_notif(co, [opp(2), opp(3)])) == "sent"           # only the new one goes out
        assert "Job 3" in calls[-1]["html"] and "Job 2" not in calls[-1]["html"]
        assert asyncio.run(m.send_notif(co, [opp(4)])) == "capped"                 # third alert today: held for the digest
        assert len(calls) == 2
        assert asyncio.run(m.send_notif(co, [opp(5)], test_to="liltrickzzz23@gmail.com")) is not None   # tests are never capped or recorded
        assert not se.query(SentItem).filter_by(company_id="co-dup1", ref="DN5").first()
        n = len(calls)
        assert asyncio.run(m.send_opportunity_digest(co, [opp(1), opp(4)], "Daily Digest")) == "sent"
        assert asyncio.run(m.send_opportunity_digest(co, [opp(1), opp(4)], "Daily Digest")) is None   # nothing appears in two digests
        assert len(calls) == n + 1
    finally:
        se.query(SentItem).delete(); _clear_email(se); se.close()

def test_switching_emails_on_later_does_not_flood(monkeypatch):
    """While customer emails are off, matches are logged as held back, so turning emails on never sends a backlog."""
    from app.database import SentItem
    calls = []; monkeypatch.setattr(EMAIL.httpx, "AsyncClient", _fake_client(calls))
    monkeypatch.setenv("RESEND_API_KEY", "re_test"); monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "off")
    se = SessionLocal(); _clear_email(se); se.query(SentItem).delete(); se.commit()
    co = {"id": "co-dup2", "name": "Off Co", "notify_enabled": True, "notify_email": "o@off.co", "naics": ["236220"]}
    o = {"id": "x1", "sam_notice_id": "XN1", "title": "Held job", "naics": "236220", "due_date": (_date.today() + _td(days=20)).isoformat(),
         "score": 85, "reasons": ["✓ NAICS 236220 — exact match"]}
    try:
        assert asyncio.run(m.send_notif(co, [o])) == "suppressed_off"
        monkeypatch.setenv("CUSTOMER_EMAIL_MODE", "on")
        assert asyncio.run(m.send_notif(co, [o])) is None and calls == []
    finally:
        se.query(SentItem).delete(); _clear_email(se); se.close()

def test_job_lock_is_harmless_without_postgres():
    lk = SYNC.job_lock("scheduled-loop"); assert lk.acquire() is True; lk.release()



def test_company_save_changes_only_what_is_sent_and_never_returns_the_sam_key(auth):
    se = SessionLocal()
    try:
        c = se.get(Company, _cid(auth)); saved = (c.name, list(c.naics or []), c.sam_api_key, c.notify_enabled, c.notify_min_score)
        c.sam_api_key = "SAM-SECRET-123456"; c.notify_enabled = True; c.notify_min_score = 85; se.commit()
        r = client.put("/api/company", headers=auth, json={"name": c.name, "naics": list(c.naics or [])})
        assert r.status_code == 200 and "sam_api_key" not in r.json() and r.json()["sam_api_key_set"] is True
        se.expire_all(); c = se.get(Company, c.id)
        assert (c.sam_api_key, c.notify_enabled, c.notify_min_score) == ("SAM-SECRET-123456", True, 85)
        g = client.get("/api/company", headers=auth).json()
        assert "sam_api_key" not in g and "SECRET" not in str(g) and "stripe_customer_id" not in g and g["sam_api_key_set"]
        client.put("/api/company", headers=auth, json={"sam_api_key": ""}); se.expire_all()
        assert se.get(Company, c.id).sam_api_key == "SAM-SECRET-123456"
        assert client.put("/api/company", headers=auth, json={"digest_frequency": "hourly"}).status_code == 400
        assert client.put("/api/company", headers=auth, json={"name": "  "}).status_code == 400
        page = client.get("/dashboard").text
        assert "SECRET" not in page
    finally:
        se.expire_all(); c = se.get(Company, c.id)
        c.name, c.naics, c.sam_api_key, c.notify_enabled, c.notify_min_score = saved; se.commit(); se.close()
