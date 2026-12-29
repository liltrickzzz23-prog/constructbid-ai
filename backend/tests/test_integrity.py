"""Tests for the integrity fixes: cemetery keywords, state adjacency, Ask AI odds,
field report safety line, and recompete contract size cap.

Run from backend/:  python -m pytest tests -q
Uses a throwaway SQLite database and mocks every outside API call.
"""
import os, sys, tempfile
_db = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = "sqlite:///" + _db
os.environ["ANTHROPIC_API_KEY"] = "test-key"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from datetime import datetime
from fastapi.testclient import TestClient
import app.main as m
from app.database import init_db

init_db()
client = TestClient(m.app)


@pytest.fixture(autouse=True)
def ai_on(monkeypatch):
    """AI is off unless switched on. These tests are about it being on, with a stand-in for the provider."""
    monkeypatch.setenv("AI_ENABLED", "1")

GENERAL_CO = {"naics": ["238220"], "certifications": [], "regions": ["VA"],
              "services": ["HVAC repair", "plumbing"], "bonding_capacity": 2_000_000}
CEMETERY_CO = {**GENERAL_CO, "services": ["cemetery maintenance", "grounds"]}


def opp(**kw):
    base = {"title": "", "scope": "", "naics": "561730", "set_aside": "", "location": "",
            "value": 0, "due_date": ""}
    base.update(kw)
    return base


# ---------- cemetery keywords ----------

def test_cemetery_words_do_not_boost_unrelated_company():
    o = opp(title="Cemetery headstone realignment and burial section repair")
    r = m.score(o, GENERAL_CO)
    text = " ".join(r["reasons"])
    assert "Strong:" not in text
    assert "cemetery" not in text and "headstone" not in text and "burial" not in text


def test_memorial_hospital_not_boosted_for_unrelated_company():
    o = opp(title="Memorial Hospital parking lot")
    assert "memorial" not in " ".join(m.score(o, GENERAL_CO)["reasons"])


def test_cemetery_company_still_gets_cemetery_boost():
    o = opp(title="Cemetery headstone realignment and burial section repair")
    r = m.score(o, CEMETERY_CO)
    assert any(x.startswith("✓ Strong:") for x in r["reasons"])


# ---------- adjacency map ----------

STATES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ "
             "NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())


def test_adjacency_covers_every_state_and_dc():
    assert set(m.STATE_ADJ) == STATES


def test_adjacency_is_symmetric():
    for a, ns in m.STATE_ADJ.items():
        for b in ns:
            assert a in m.STATE_ADJ[b], f"{a} lists {b} but {b} does not list {a}"


def test_adjacent_state_gets_partial_credit_for_states_missing_before():
    co = {**GENERAL_CO, "regions": ["GA"]}  # GA was not in the old 9 state map
    assert "◐ SC adjacent" in m.score(opp(location="SC"), co)["reasons"]


def test_region_matching_ignores_case():
    co = {**GENERAL_CO, "regions": ["va"]}
    assert "✓ In VA" in m.score(opp(location="va"), co)["reasons"]


def test_nationwide_service_area_counts_everywhere():
    for r in ["USA", "Nationwide", "us"]:
        co = {**GENERAL_CO, "regions": [r]}
        reasons = m.score(opp(location="MI"), co)["reasons"]
        assert "✓ Nationwide service area (MI)" in reasons and not any("MI outside" in x for x in reasons)


def test_non_adjacent_state_is_outside():
    assert "△ CA outside" in m.score(opp(location="CA"), GENERAL_CO)["reasons"]


# ---------- API helpers ----------

@pytest.fixture(scope="module")
def auth():
    r = client.post("/api/signup", json={"email": "t@example.com", "password": "pw123456",
                                         "company_name": "Test Co"})
    assert r.status_code == 200, r.text
    tok = r.json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    r = client.put("/api/company", headers=h, json={
        "name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"],
        "naics": ["238220"], "bonding_capacity": 2_000_000, "regions": ["VA"]})
    assert r.status_code == 200, r.text
    return h


class FakeResp:
    def __init__(self, data, code=200):
        self._d, self.status_code = data, code
    def json(self):
        return self._d


class FakeClient:
    """Stands in for httpx.AsyncClient and records every POST."""
    calls = []
    responder = staticmethod(lambda url, json: FakeResp({}))
    def __init__(self, *a, **k): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def post(self, url, headers=None, json=None):
        FakeClient.calls.append({"url": url, "json": json})
        return FakeClient.responder(url, json)


@pytest.fixture
def fake_http(monkeypatch):
    FakeClient.calls = []
    monkeypatch.setattr(m.httpx, "AsyncClient", FakeClient)
    return FakeClient


# ---------- field report ----------

def _fr(auth, notes):
    r = client.post("/api/field-report", headers=auth, json={"project_name": "Bldg 304", "notes": notes})
    assert r.status_code == 200, r.text
    return r.json()


def _safety_block(rep):
    return rep.split("─── SAFETY ───")[1].split("───")[0].strip()


def test_field_report_missing_safety_is_not_reported(auth, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    d = _fr(auth, "Replaced two RTUs. Crane was late.")
    assert "Incidents: None" not in d["report"]
    assert _safety_block(d["report"]).startswith("Not reported")
    assert "Replaced two RTUs." in d["report"]
    assert "[" not in d["report"]  # no [Name] / [#] placeholders left


def test_field_report_keeps_reported_incident(auth, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    d = _fr(auth, "Set RTU-2. Laborer cut his hand on duct, first aid on site. Back to work after lunch.")
    assert "cut his hand" in _safety_block(d["report"])


def test_field_report_keeps_explicit_no_incidents(auth, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    d = _fr(auth, "Poured footings. No incidents today.")
    assert "No incidents today." in _safety_block(d["report"])


def test_field_report_ai_path_cannot_drop_incident(auth, fake_http):
    # AI "forgets" the incident; the server must still carry it into Safety.
    fake_http.responder = staticmethod(lambda url, json: FakeResp({"content": [{"type": "text", "text":
        '{"work":"Set RTU-2","crew":null,"issues":null,"safety":null,"weather":null,"tomorrow":null}'}]}))
    d = _fr(auth, "Set RTU-2. Near miss when a ladder slipped.")
    assert "Near miss when a ladder slipped." in _safety_block(d["report"])
    assert d["source"] == "AI"


def test_field_report_ai_path_cannot_invent_no_incidents(auth, fake_http):
    fake_http.responder = staticmethod(lambda url, json: FakeResp({"content": [{"type": "text", "text":
        '{"work":"Set RTU-2","crew":null,"issues":null,"safety":"No incidents reported","weather":"Sunny","tomorrow":null}'}]}))
    d = _fr(auth, "Set RTU-2.")
    assert _safety_block(d["report"]).startswith("Not reported")


# ---------- Ask AI ----------

def test_ask_ai_prompt_forbids_odds(auth, fake_http):
    r = client.post("/api/opportunities", headers=auth, json={
        "title": "HVAC repair Building 303", "agency": "Army", "naics": "238220", "location": "MI",
        "due_date": "2027-01-15", "value": 0, "set_aside": "Small Business", "scope": "Replace AHU"})
    oid = r.json()["id"]
    fake_http.responder = staticmethod(lambda url, json: FakeResp(
        {"content": [{"type": "text", "text": "Strengths and gaps..."}]}))
    r = client.post("/api/ask-ai", headers=auth, json={"opportunity_id": oid, "question": "Can we win this?"})
    assert r.status_code == 200, r.text
    prompt = fake_http.calls[-1]["json"]["messages"][0]["content"]
    assert "give honest odds" not in prompt
    assert "AI Score" not in prompt and "Fit Score" in prompt
    assert "NOT a probability of winning" in prompt
    assert "Never give odds" in prompt


# ---------- recompetes ----------

def _award(aid, amount, end):
    return {"Award ID": aid, "Recipient Name": "X", "Award Amount": amount, "generated_internal_id": "CONT_AWD_" + aid,
            "Awarding Agency": "DoD", "End Date": end, "NAICS": {"code": "238220"}, "Place of Performance State Code": "VA"}


def _band_responder(by_band):
    """by_band: function(lower, upper, page) -> (results, hasNext)"""
    def respond(url, json):
        amt = json["filters"]["award_amounts"][0]
        res, nxt = by_band(amt["lower_bound"], amt.get("upper_bound"), json["page"])
        return FakeResp({"results": res, "page_metadata": {"hasNext": nxt}})
    return staticmethod(respond)


def test_recompete_bands():
    assert m.recompete_bands(0, 6_000_000) == [(0.0, 150_000.0), (150_000.0, 350_000.0), (350_000.0, 750_000.0), (750_000.0, 1_500_000.0), (1_500_000.0, 3_000_000.0), (3_000_000.0, 6_000_000.0)]
    assert m.recompete_bands(0, None)[-1] == (100_000_000.0, None)
    assert m.recompete_bands(2_000_000, 3_000_000) == [(2_000_000.0, 3_000_000.0)]


def test_recompete_cap_rules():
    assert m.recompete_cap(0) == 25_000_000
    assert m.recompete_cap(1_000_000) == 1_000_000     # 1x single-project bonding, not 3x
    assert m.recompete_cap(2_000_000) == 2_000_000
    assert m.recompete_cap(10_000_000) == 10_000_000


def test_recompetes_small_contracts_not_crowded_out(auth, fake_http):
    from datetime import date, timedelta
    soon = (date.today() + timedelta(days=60)).isoformat()
    later = (date.today() + timedelta(days=900)).isoformat()
    def by_band(lo, hi, page):
        if lo == 0:  # small band: the relevant small contract
            return [_award("SMALL", 400_000, soon)], False
        # bigger bands: full pages of contracts that end too late
        return [_award(f"L{lo}-{page}-{i}", lo + 1, later) for i in range(100)], True
    fake_http.responder = _band_responder(by_band)
    d = client.get("/api/recompetes?refresh=true", headers=auth).json()
    ids = [x["award_id"] for x in d["recompetes"]]
    assert "SMALL" in ids
    assert d["filters"]["size"] == "fit" and d["filters"]["max_value"] == 2_000_000.0
    assert d["retrieval"]["complete"] is False  # bigger bands hit the page limit; UI must say so
    sent = {(c["json"]["filters"]["award_amounts"][0]["lower_bound"], c["json"]["filters"]["award_amounts"][0].get("upper_bound")) for c in fake_http.calls}
    assert sent == {(0.0, 150_000.0), (150_000.0, 350_000.0), (350_000.0, 750_000.0), (750_000.0, 1_500_000.0), (1_500_000.0, 2_000_000.0)}


def test_recompetes_drops_oversized_and_sorts_by_end_date(auth, fake_http):
    from datetime import date, timedelta
    d1 = (date.today() + timedelta(days=30)).isoformat(); d2 = (date.today() + timedelta(days=200)).isoformat()
    def by_band(lo, hi, page):
        return ([_award("BIG", 216_800_000, d1), _award("OVER", 3_400_000, d2), _award("B", 1_400_000, d2), _award("A", 800_000, d1)], False) if lo == 0 else ([], False)
    fake_http.responder = _band_responder(by_band)
    d = client.get("/api/recompetes?refresh=true", headers=auth).json()
    assert [x["award_id"] for x in d["recompetes"]] == ["A", "B"]
    assert d["retrieval"]["complete"] is True


def test_recompetes_any_size_for_teaming(auth, fake_http):
    from datetime import date, timedelta
    soon = (date.today() + timedelta(days=60)).isoformat()
    def by_band(lo, hi, page):
        return ([_award("BIG", 216_800_000, soon)], False) if lo == 100_000_000 else ([], False)
    fake_http.responder = _band_responder(by_band)
    d = client.get("/api/recompetes?size=any&refresh=true", headers=auth).json()
    assert [x["award_id"] for x in d["recompetes"]] == ["BIG"]
    assert d["filters"]["max_value"] is None
    assert any(c["json"]["filters"]["award_amounts"][0].get("upper_bound") is None for c in fake_http.calls)


def test_recompetes_api_down_is_reported_not_empty(auth, fake_http):
    fake_http.responder = staticmethod(lambda url, json: FakeResp({}, 503))
    d = client.get("/api/recompetes?size=custom&max_value=2000000&refresh=true", headers=auth).json()
    assert d.get("error") is True and "unavailable" in d["note"]


# ---------- preview safety ----------

@pytest.mark.parametrize("env,expected", [
    ({}, True),
    ({"RAILWAY_ENVIRONMENT_NAME": "production"}, True),
    ({"RAILWAY_ENVIRONMENT_NAME": "redesign-preview"}, False),
    ({"RAILWAY_ENVIRONMENT_NAME": "production-fork-ab12"}, False),
    ({"RAILWAY_ENVIRONMENT_NAME": "redesign-preview", "ENABLE_BACKGROUND_JOBS": "1"}, True),
    ({"RAILWAY_ENVIRONMENT_NAME": "production", "DISABLE_BACKGROUND_JOBS": "1"}, False),
])
def test_background_jobs_only_in_production(monkeypatch, env, expected):
    for k in ["RAILWAY_ENVIRONMENT_NAME", "ENABLE_BACKGROUND_JOBS", "DISABLE_BACKGROUND_JOBS"]:
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert m.background_jobs_enabled() is expected


def test_recompetes_skips_invalid_naics(auth, fake_http):
    client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"],
        "naics": ["23790", "238220"], "bonding_capacity": 2_000_000, "regions": ["VA"]})
    fake_http.responder = staticmethod(lambda url, json: FakeResp({"results": [], "page_metadata": {"hasNext": False}}))
    d = client.get("/api/recompetes?refresh=true", headers=auth).json()
    assert all(c["json"]["filters"]["naics_codes"] == ["238220"] for c in fake_http.calls)
    assert d["filters"]["invalid_naics"] == ["23790"]
    client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"],
        "naics": ["238220"], "bonding_capacity": 2_000_000, "regions": ["VA"]})


# ---------- matching specificity ----------

def test_generic_words_do_not_count_as_specialized_match():
    co = {**GENERAL_CO, "services": ["General Construction", "Facilities Maintenance"]}
    r = m.score(opp(title="Construction of new building, repair and upgrade", naics="111111"), co)
    assert not any(x.startswith("✓ Good") or x.startswith("◐ Partial") for x in r["reasons"])
    assert any("Only general terms" in x for x in r["reasons"])


def test_trade_words_still_match():
    r = m.score(opp(title="HVAC chiller replacement and plumbing repairs"), GENERAL_CO)
    assert any("hvac" in x and "plumbing" in x for x in r["reasons"])


def test_whole_word_matching():
    co = {**GENERAL_CO, "services": ["Leasing"]}
    r = m.score(opp(title="Software release management"), co)
    assert not any("lease" in x for x in r["reasons"])


# ---------- ingestion: versions, duplicates, stages, key errors ----------

from app import ingest as ING
from app.database import SessionLocal, Opportunity as Opp, OppEvent

def _notice(nid, typ, posted, due="", sol="36C25926R0082", title="Repair Parking Garage 1 Deficiencies", **kw):
    s = {"noticeId": nid, "title": title, "solicitationNumber": sol, "fullParentPathName": "VETERANS AFFAIRS, DEPARTMENT OF.NCO 9",
         "postedDate": posted, "type": typ, "baseType": typ, "naicsCode": "238220", "typeOfSetAside": "SDVOSBC",
         "responseDeadLine": due, "active": "Yes", "description": "https://api.sam.gov/prod/opportunities/v1/noticedesc?noticeid=" + nid,
         "placeOfPerformance": {"city": {"code": "1", "name": "Charleston"}, "state": {"code": "SC", "name": "South Carolina"}, "zip": "29401"},
         "pointOfContact": [{"type": "secondary", "fullName": "B", "email": None}, {"type": "primary", "fullName": "A Person", "email": "a@va.gov", "phone": "1"}],
         "resourceLinks": ["https://sam.gov/api/prod/opps/v3/opportunities/resources/files/x/download"]}
    s.update(kw); return s

def test_parse_notice_keeps_city_contacts_attachments_and_time():
    p = ING.parse_notice(_notice("n1", "Solicitation", "2026-07-06", "2026-08-01T14:00:00-04:00"), "c1")
    assert p["pop_city"] == "Charleston" and p["location"] == "SC" and p["pop_zip"] == "29401"
    assert p["poc_email"] == "a@va.gov" and len(p["contacts"]) == 2
    assert p["due_date"] == "2026-08-01" and p["response_deadline_raw"].endswith("-04:00")
    assert p["resource_links"] and p["set_aside"] == "SDVOSB" and p["value"] == 0

def test_new_version_updates_row_not_duplicate(auth):
    se = SessionLocal()
    try:
        cid = client.get("/api/me", headers=auth).json()["company"]["id"]
        cd = m.c2d(se.query(m.Company).filter(m.Company.id == cid).first())
        cd["naics"] = ["238220"]
        a, u, _ = m.upsert_notices(se, cd, [ING.parse_notice(_notice("v1", "Presolicitation", "2026-07-06"), cid)], 0); se.commit()
        assert (a, u) == (1, 0)
        row = se.query(Opp).filter(Opp.company_id == cid, Opp.sam_sol_number == "36C25926R0082").one()
        row.status = "pursuing"; row.notes = "call the CO"; se.commit()
        a, u, _ = m.upsert_notices(se, cd, [ING.parse_notice(_notice("v2", "Presolicitation", "2026-07-09"), cid),
                                            ING.parse_notice(_notice("v3", "Solicitation", "2026-08-01", "2026-09-01"), cid)], 0); se.commit()
        assert (a, u) == (0, 2)
        rows = se.query(Opp).filter(Opp.company_id == cid, Opp.sam_sol_number == "36C25926R0082").all()
        assert len(rows) == 1
        r = rows[0]
        assert r.status == "pursuing" and r.notes == "call the CO"
        assert r.sam_type == "Solicitation" and r.due_date == "2026-09-01" and r.sam_notice_id == "v3"
        assert [v["sam_notice_id"] for v in r.versions] == ["v1", "v2", "v3"]
        kinds = {e.kind for e in se.query(OppEvent).filter(OppEvent.opportunity_id == r.id)}
        assert {"discovered", "stage_changed", "deadline_changed"} <= kinds
        # the same notice again is ignored
        a, u, _ = m.upsert_notices(se, cd, [ING.parse_notice(_notice("v2", "Presolicitation", "2026-07-09"), cid)], 0)
        assert (a, u) == (0, 0)
        # an award for an unknown procurement is not inserted
        a, u, _ = m.upsert_notices(se, cd, [ING.parse_notice(_notice("aw", "Award Notice", "2026-09-10", sol="OTHER1"), cid)], 0)
        assert (a, u) == (0, 0)
    finally:
        se.close()

def test_stage_labels_do_not_imply_open_bidding():
    assert ING.STAGES[ING.stage_key("Presolicitation")]["accepting"] is False
    assert ING.STAGES[ING.stage_key("Sources Sought")]["accepting"] is False
    assert ING.stage_key("Special Notice", "RFI - roofing") == "rfi"
    assert ING.is_open({"sam_type": "Solicitation", "due_date": ""}) is None     # unknown, not open
    assert ING.is_open({"sam_type": "Presolicitation", "due_date": "2099-01-01"}) is False

def test_expired_key_raises(monkeypatch):
    import asyncio
    class C(FakeClient):
        async def get(self, url, params=None): return FakeResp({}, 401)
    monkeypatch.setattr(m.httpx, "AsyncClient", C)
    with pytest.raises(m.SamKeyError):
        asyncio.run(m.fetch_sam({"id": "x", "sam_api_key": "k", "naics": ["238220"]}, 1))

# ---------- central SAM.gov sync (public extract), recovery and monitoring ----------

from app import sync as SYNC
SYNC.STORE_ALL = True   # most tests load notices directly; the NAICS-filtered default has its own test
from app.database import SessionLocal, PublicNotice, SyncRun, AdminAlert, Opportunity, OppEvent, Company
import asyncio, csv as _csv
from datetime import date as _date, timedelta as _td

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
        assert d["sam_sol_number"] == "36C24626Q0001" and d["scope"] == ""   # description stored once, not twice
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_extract_import_filters_naics_detects_changes_and_inactivates(tmp_path):
    se = SessionLocal()
    try:
        rows = [_row("a1", "S-1", "HVAC A"), _row("a2", "S-2", "Software licenses", naics="541511"), _row("a3", "S-3", "HVAC C")]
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

def _company(se, auth):
    me = client.get("/api/me", headers=auth).json()
    cid = me.get("company_id") or me.get("company", {}).get("id")
    return se.query(Company).filter(Company.id == cid).first()

def test_matching_recovery_merges_versions_and_sends_no_notifications(tmp_path, auth, monkeypatch):
    sent = []
    async def fake_notif(cd, nfy): sent.append(len(nfy))
    monkeypatch.setattr(m, "send_notif", fake_notif)
    monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    past = (_date.today() - _td(days=3)).isoformat()
    rows = [_row("r1", "36C246-26-Q-0099", "HVAC Upgrade", typ="Presolicitation"),
            _row("r2", "36C24626Q0099", "HVAC Upgrade", typ="Solicitation"),       # same procurement, later stage
            _row("r3", "S-OLD", "Closed HVAC job", due=past),                      # deadline passed: not recovered
            _row("r4", "S-NO", "Roof work", naics="238160")]                       # outside the company's codes
    se = SessionLocal()
    try:
        SYNC.import_extract_file(se, _write_extract(tmp_path, rows), naics_filter={"238220", "238160"})
        comp = _company(se, auth)
        se.query(m.CompanySync).filter(m.CompanySync.company_id == comp.id).delete(); se.commit()   # as if never matched
        before = {o.id for o in se.query(Opportunity).filter(Opportunity.company_id == comp.id).all()}
        totals = asyncio.run(m.run_matching(se, trigger="test", company_ids={comp.id}))
        new = [o for o in se.query(Opportunity).filter(Opportunity.company_id == comp.id).all() if o.id not in before]
        visible = [o for o in new if o.superseded_by is None]
        assert len(visible) == 1 and visible[0].sam_type == "Solicitation"
        assert visible[0].description_text.startswith("Replace HVAC") and visible[0].description_status == "fetched"
        assert not any(o.sam_notice_id == "r3" or o.sam_notice_id == "r4" for o in new)
        kinds = {e.kind for e in se.query(OppEvent).filter(OppEvent.company_id == comp.id).all()}
        assert "recovered" in kinds and sent == []                                  # recovery never notifies
        run = se.query(SyncRun).filter(SyncRun.kind == "match").order_by(SyncRun.started_at.desc()).first()
        assert run.status == "success"
        # Second run: nothing changed -> success with zero, not failure; still no notifications.
        asyncio.run(m.run_matching(se, trigger="test", company_ids={comp.id}))
        run2 = se.query(SyncRun).filter(SyncRun.kind == "match").order_by(SyncRun.started_at.desc()).first()
        assert run2.status in ("success_zero", "success") and sent == []
        # A genuinely new notice after recovery is a normal discovery.
        SYNC.import_extract_file(se, _write_extract(tmp_path, rows + [_row("r5", "S-NEW", "New HVAC Service Contract")]), naics_filter={"238220", "238160"})
        asyncio.run(m.run_matching(se, trigger="test", company_ids={comp.id}))
        ev = se.query(OppEvent).filter(OppEvent.company_id == comp.id, OppEvent.kind == "discovered").all()
        assert ev
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_user_status_and_notes_survive_new_versions(tmp_path, auth):
    se = SessionLocal()
    try:
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("keep-n1", "KEEP-1", "HVAC Keep")]), naics_filter={"238220"})
        comp = _company(se, auth)
        t = asyncio.run(m.run_matching(se, trigger="test", company_ids={comp.id}))
        o = se.query(Opportunity).filter(Opportunity.company_id == comp.id, Opportunity.sam_notice_id == "keep-n1").first()
        assert o is not None
        o.status = "bidding"; o.notes = "Called the CO."; se.commit()
        later = (_date.today() + _td(days=40)).isoformat()
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("keep-n1", "KEEP-1", "HVAC Keep"), _row("keep-n2", "KEEP-1", "HVAC Keep", due=later)]), naics_filter={"238220"})
        asyncio.run(m.run_matching(se, trigger="test", company_ids={comp.id}))
        se.expire_all()
        o = se.query(Opportunity).filter(Opportunity.company_id == comp.id, Opportunity.sam_notice_id.in_(["keep-n1", "keep-n2"]), Opportunity.superseded_by.is_(None)).first()
        assert o.status == "bidding" and o.notes == "Called the CO." and o.due_date == later
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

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

def test_health_staleness_and_customer_refresh_without_customer_key(auth, monkeypatch):
    se = SessionLocal()
    try:
        se.query(SyncRun).delete(); se.commit()
        assert SYNC.health(se)["stale_for_customers"] is True
        old = SyncRun(id="old1", kind="extract", trigger="t", status="success", started_at=datetime.utcnow() - _td(hours=50), finished_at=datetime.utcnow() - _td(hours=50), counts={})
        se.add(old); se.commit()
        h = SYNC.health(se)
        assert h["stale_for_admin"] and h["stale_for_customers"] and 49 < h["hours_since_success"] < 51
        asyncio.run(SYNC.watchdog(se))
        assert se.query(AdminAlert).filter(AdminAlert.kind == "sync_stale").count() == 1
    finally: se.close()
    calls = []
    async def fake_sync(trigger="scheduled"): calls.append(trigger)
    monkeypatch.setattr(SYNC, "run_extract_sync", fake_sync)
    r = client.post("/api/sam-refresh", headers=auth, json={"days_back": 5, "min_score": 40})
    assert r.status_code == 200 and calls == ["manual"]
    body = r.json()
    assert "hours ago" in (body["message"] or "") and "key" not in r.text.lower()
    t = client.get("/api/today", headers=auth).json()
    assert t["data"]["stale_for_customers"] is True
    assert client.get("/api/health/sync").status_code == 503

def test_admin_health_is_admin_only(auth, monkeypatch):
    assert client.get("/api/admin/health", headers=auth).status_code == 403
    monkeypatch.setenv("ADMIN_EMAILS", "t@example.com")
    r = client.get("/api/admin/health", headers=auth)
    assert r.status_code == 200, r.text
    j = r.json()
    assert "companies" in j and "runs" in j and j["companies"][0]["name"]
    assert "SAM-" not in r.text and "api_key=" not in r.text


def test_redesign_same_notice_id_edits_reach_the_customer(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _company(se, auth).id
        d10 = (_date.today() + _td(days=26)).isoformat(); d17 = (_date.today() + _td(days=33)).isoformat()
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("rsame1", "RSAME-1", "HVAC Redesign Same", due=d10 + "T14:00:00-05:00")]))
        asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        o = se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.sam_notice_id == "rsame1").one()
        o.status = "pursuing"; o.notes = "keep"; se.commit()
        b = tmp_path / "b"; b.mkdir()
        SYNC.import_extract_file(se, _write_extract(b, [_row("rsame1", "RSAME-1", "HVAC Redesign Same", due=d17 + "T16:30:00-05:00", desc="Revised scope.")]))
        asyncio.run(m.run_matching(se, trigger="test", company_ids={cid})); se.expire_all()
        o = se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.sam_notice_id == "rsame1").one()
        assert o.due_date == d17 and o.response_deadline_raw == d17 + "T16:30:00-05:00" and o.description_text == "Revised scope."
        assert o.status == "pursuing" and o.notes == "keep"
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_redesign_stage_never_regresses_and_deadline_stays_with_its_notice():
    class R: pass
    def row(t, due, raw):
        r = R(); r.sam_type = t; r.due_date = due; r.response_deadline_raw = raw; r.versions = []; r.value = 0; r.description_status = "fetched"
        for k in ING.UPDATABLE:
            if not hasattr(r, k): setattr(r, k, None)
        for k in ING.VERSION_FIELDS:
            if not hasattr(r, k): setattr(r, k, None)
        return r
    oc = row("Solicitation", "2027-02-18", "2027-02-18T17:00:00-05:00")
    ING.apply_new_version(oc, {"sam_type": "Sources Sought", "due_date": "", "sam_notice_id": "x2"})
    assert oc.sam_type == "Solicitation" and oc.due_date == "2027-02-18" and len(oc.versions) == 2
    dr = row("Special Notice", "2027-01-12", "2027-01-12T16:00:00-05:00")
    ING.apply_new_version(dr, {"sam_type": "Presolicitation", "due_date": "", "sam_notice_id": "y2"})
    assert dr.sam_type == "Presolicitation" and dr.due_date == "" and dr.response_deadline_raw is None
    am = row("Solicitation", "2027-03-01", "2027-03-01T14:00:00-05:00")
    ING.apply_new_version(am, {"sam_type": "Solicitation", "due_date": "", "sam_notice_id": "z2", "title": "Amendment 1"})
    assert am.due_date == "2027-03-01"     # same stage, date not restated: stands

def test_quotes_are_shown_only_when_verbatim_in_their_source():
    from app import intel as I
    desc = "SDVOSB and VOSB category concerns must have an active/current registration with the SBA Veteran Small Business Certification (VetCert). Bid bond: 20%."
    docs = [{"name": "Specs.pdf", "status": "reviewed", "pages": ["Page one text.", "A site visit will be held on \u201cJanuary 5\u201d at 10 AM."], "pages_reviewed": 2}]
    data = {"requirements": [
        {"category": "certifications", "text": "Must hold VetCert", "quote": "must have an active or current registration with the SBA", "source": "Notice description"},
        {"category": "bonding", "text": "20% bid bond", "quote": "Bid  bond: 20%.", "source": "Notice description"},
        {"category": "site_visit", "text": "Site visit Jan 5", "quote": 'site visit will be held on "January 5"', "source": "Specs.pdf", "page": 2},
        {"category": "site_visit", "text": "Site visit Jan 5", "quote": 'site visit will be held on "January 5"', "source": "Specs.pdf", "page": 1}]}
    out = I.validate_public(data, docs, True, desc)
    r = out["requirements"]
    assert "quote" not in r[0] and r[0]["quote_status"] == "summary" and r[0]["text"] == "Must hold VetCert"
    assert r[1]["quote_status"] == "verified" and r[2]["quote_status"] == "verified"
    assert "quote" not in r[3] and out["unverified_quotes"] == 2     # right words, wrong page

def test_malformed_model_json_is_repaired_once(monkeypatch):
    from app import intel as I
    calls = []
    async def fake(prompt, model, max_tokens=2000, system=None, **kw):
        calls.append(prompt)
        if len(calls) == 1: return '{"what": "Repair the "B" wing roof", "where": "VA"}', 100, 50
        return '{"what": "Repair the \\"B\\" wing roof", "where": "VA"}', 80, 40
    monkeypatch.setattr(I, "call_claude", fake)
    data, tin, tout = asyncio.run(I.call_claude_json("p", "m"))
    assert data["what"] == 'Repair the "B" wing roof' and len(calls) == 2 and (tin, tout) == (180, 90)
    assert "Do not add" in calls[1]

# ---------- access rules, backfill, import validation ----------

from app import access as ACCESS

def _set_trial(se, cid, ended):
    c = se.get(Company, cid); c.plan_status = "trial"; c.trial_ends_at = datetime.utcnow() + _td(days=-1 if ended else 10); se.commit()

def test_expired_trial_keeps_data_but_loses_premium_and_matching(tmp_path, auth, monkeypatch):
    sent = []
    async def fake_notif(cd, nfy): sent.append(len(nfy))
    monkeypatch.setattr(m, "send_notif", fake_notif); monkeypatch.setattr(m, "background_jobs_enabled", lambda: True)
    se = SessionLocal()
    try:
        cid = _company(se, auth).id
        _set_trial(se, cid, ended=True)
        n_before = se.query(Opportunity).filter(Opportunity.company_id == cid).count()
        SYNC.import_extract_file(se, _write_extract(tmp_path, [_row("ex1", "EXP-1", "HVAC For Expired Account")]), naics_filter={"238220"})
        t = asyncio.run(m.run_matching(se, trigger="test", company_ids={cid}))
        assert t["paused_companies"] == 1 and se.query(Opportunity).filter(Opportunity.company_id == cid).count() == n_before and sent == []
        assert se.get(m.CompanySync, cid).paused_since is not None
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
        assert se.get(m.CompanySync, cid).paused_since is None
    finally:
        _set_trial(se, cid, ended=False); se.query(PublicNotice).delete(); se.commit(); se.close()

def test_complimentary_access_is_admin_only_and_overrides_expired_trial(auth, monkeypatch):
    se = SessionLocal()
    try:
        cid = _company(se, auth).id; _set_trial(se, cid, ended=True)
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
        cid = _company(se, auth).id
        assert se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.sam_notice_id == "pv1").count() == 1
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()
        client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"],
            "naics": ["238220"], "bonding_capacity": 2_000_000, "regions": ["VA"]})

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
        cid = _company(se, auth).id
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
        async def post(self, url, headers=None, json=None): posts.append((url, headers, json)); return FakeResp({}, 200)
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


# ---------- intelligence: sourcing, caching, isolation, probabilities, budget ----------

from app import intel as INTEL
from app.database import NoticeAnalysis, CompanyAnalysis, AIUsage

PUBLIC_JSON = {"display_title": "VA Parking Garage Repairs, Charleston", "summary": {"what": "Repair garage", "where": "Charleston, SC", "scope": "Concrete repairs", "next_step": "Watch for solicitation"},
    "key_dates": [{"label": "Site visit", "date": "Aug 5", "source": "Notice description"}, {"label": "Made up", "date": "Sep 1", "source": "Imaginary.pdf"}],
    "requirements": [{"category": "magnitude", "text": "Between $1M and $5M", "quote": "magnitude between $1,000,000 and $5,000,000", "source": "Notice description", "page": None},
                     {"category": "bonding", "text": "Bid bond 20%", "quote": "x", "source": "Imaginary.pdf", "page": 3},
                     {"category": "insurance", "text": "Unsourced claim", "quote": "x"}],
    "not_found": ["bonding", "made_up_category"]}
PRIVATE_JSON = {"verdict": "Worth a closer look", "headline": "Good fit. You have about a 70% chance of winning.", "why_it_matches": ["HVAC work"],
    "strengths": [], "eligibility_concerns": [], "missing_qualifications": [], "geography": "In area.", "bonding": "Not stated.",
    "risks": ["Odds of award are high. Tight schedule."], "to_verify": ["Bonding"], "next_action": "Attend the site visit."}

class IntelClient(FakeClient):
    posts = 0
    async def get(self, url, params=None, follow_redirects=False):
        if "noticedesc" in url:
            return FakeResp({"description": "<p>Repair the parking garage. Estimated magnitude between $1,000,000 and $5,000,000.</p>"})
        r = FakeResp({}, 404); r.headers = {}; r.content = b""; return r
    async def post(self, url, headers=None, json=None):
        IntelClient.posts += 1
        text = __import__("json").dumps(PUBLIC_JSON if json["model"] == INTEL.PUBLIC_MODEL else PRIVATE_JSON)
        return FakeResp({"content": [{"type": "text", "text": text}], "usage": {"input_tokens": 5000, "output_tokens": 800}})

def _make_opp(auth, sol="SOLX1", nid="nX1"):
    se = SessionLocal()
    try:
        cid = client.get("/api/me", headers=auth).json()["company"]["id"]
        o = Opp(id="opp-" + nid, company_id=cid, title="Z2DA--635-21-139 | Repair Parking Garage 1", agency="VA", naics="238220", sam_notice_id=nid,
                sam_sol_number=sol, sam_type="Presolicitation", source="sam.gov", scope="https://api.sam.gov/prod/opportunities/v1/noticedesc?noticeid=" + nid,
                resource_links=["https://evil.example.com/x.pdf"], status="new")
        se.add(o); se.commit(); return o.id
    finally:
        se.close()

def test_analysis_sources_validated_and_probabilities_removed(auth, monkeypatch):
    monkeypatch.setattr(m.httpx, "AsyncClient", IntelClient); monkeypatch.setattr(INTEL.httpx, "AsyncClient", IntelClient)
    monkeypatch.setenv("SAM_PLATFORM_API_KEY", "k")
    oid = _make_opp(auth)
    r = client.post(f"/api/opportunities/{oid}/analyze", headers=auth); assert r.status_code == 200, r.text
    d = r.json()
    reqs = d["public"]["requirements"]
    assert [x["category"] for x in reqs] == ["magnitude"]            # unsourced and non-existent-document items dropped
    assert [x["label"] for x in d["public"]["key_dates"]] == ["Site visit"]
    assert d["public"]["dropped_unsourced"] == 3
    assert d["public"]["not_found"] == ["bonding"]
    assert d["public"]["documents"][0]["status"] == "not_reviewed"    # non-SAM.gov link refused, and reported
    assert d["public"]["status"] == "partial"                         # not presented as a complete review
    text = __import__("json").dumps(d["company"])
    assert "70%" not in text and "Odds" not in text and "Tight schedule." in text

def test_analysis_is_cached_and_get_never_calls_ai(auth, monkeypatch):
    monkeypatch.setattr(m.httpx, "AsyncClient", IntelClient); monkeypatch.setattr(INTEL.httpx, "AsyncClient", IntelClient)
    monkeypatch.setenv("SAM_PLATFORM_API_KEY", "k")
    oid = _make_opp(auth, "SOLX2", "nX2")
    client.post(f"/api/opportunities/{oid}/analyze", headers=auth)
    before = IntelClient.posts
    client.post(f"/api/opportunities/{oid}/analyze", headers=auth)
    client.get(f"/api/opportunities/{oid}/intel", headers=auth)
    assert IntelClient.posts == before

def test_company_analysis_is_private(auth, monkeypatch):
    monkeypatch.setattr(m.httpx, "AsyncClient", IntelClient); monkeypatch.setattr(INTEL.httpx, "AsyncClient", IntelClient)
    monkeypatch.setenv("SAM_PLATFORM_API_KEY", "k")
    oid = _make_opp(auth, "SOLX3", "nX3")
    client.post(f"/api/opportunities/{oid}/analyze", headers=auth)
    other = client.post("/api/signup", json={"email": "b@example.com", "password": "pw123456", "company_name": "Other Co"}).json()
    h2 = {"Authorization": "Bearer " + other["token"]}
    assert client.get(f"/api/opportunities/{oid}/intel", headers=h2).status_code == 404
    assert client.post(f"/api/opportunities/{oid}/analyze", headers=h2).status_code == 404

def test_budget_blocks_ai(auth, monkeypatch):
    monkeypatch.setattr(m.httpx, "AsyncClient", IntelClient); monkeypatch.setattr(INTEL.httpx, "AsyncClient", IntelClient)
    monkeypatch.setattr(INTEL, "MONTHLY_BUDGET", 0.0)
    oid = _make_opp(auth, "SOLX4", "nX4")
    r = client.post(f"/api/opportunities/{oid}/analyze", headers=auth)
    assert r.status_code == 429 and "budget" in r.json()["detail"]

def test_cost_tiers():
    assert INTEL.cost_usd("claude-haiku-5-5", 50_000, 2_000) == round(0.005 + 0.001, 6)
    assert INTEL.cost_usd("claude-haiku-5-5", 150_000, 2_000) == round(0.075 + 0.005, 6)

def test_today_feed_and_checklist(auth):
    d = client.get("/api/today", headers=auth).json()
    assert "events" in d and d["ingest"]["background_enabled"] in (True, False)
    oid = _make_opp(auth, "SOLX5", "nX5")
    items = client.get(f"/api/opportunities/{oid}/checklist", headers=auth).json()["items"]
    items[0]["done"] = True
    client.put(f"/api/opportunities/{oid}/checklist", headers=auth, json={"items": items})
    assert client.get("/api/checklists", headers=auth).json()[oid]["done"] == 1


def test_preview_password_gate(monkeypatch):
    import base64
    monkeypatch.setenv("PREVIEW_PASSWORD", "s3cret")
    c = TestClient(m.app)
    assert c.get("/api/status").status_code == 401
    assert c.get("/api/status", headers={"Authorization": "Basic " + base64.b64encode(b"x:wrong").decode()}).status_code == 401
    r = c.get("/api/status", headers={"Authorization": "Basic " + base64.b64encode(b"x:s3cret").decode()})
    assert r.status_code == 200 and "cb_preview" in r.cookies
    # later API calls carry their own Bearer token; the cookie lets them through
    assert c.get("/api/status", headers={"Authorization": "Bearer abc"}).status_code == 200
    monkeypatch.delenv("PREVIEW_PASSWORD")


def test_probability_scrubber_is_precise():
    keep = ["A bid bond of 20% is required.", "It is a 100% SDVOSB set-aside.", "I can't give you odds.", "Small businesses won 40% of similar awards last year per the notice."]
    drop = ["You have about a 70% chance of winning.", "Your odds of winning are high.", "The chance of winning is about 40.", "You have good odds of winning this.", "You are likely to win."]
    for k in keep: assert INTEL.scrub_probabilities(k) == k, k
    for d in drop: assert INTEL.scrub_probabilities(d) == "", d


# --- Review of 6ef966b, redesign path: identical numbers with unrelated work, deadlines corrected into the past ---

def _rd_run(se, tmp_path, cid, rows, name):
    d = tmp_path / name; d.mkdir()
    SYNC.import_extract_file(se, _write_extract(d, rows)); asyncio.run(m.run_matching(se, trigger="test", company_ids={cid})); se.expire_all()

def _rd_mine(se, cid, prefix):
    return [o for o in se.query(Opportunity).filter(Opportunity.company_id == cid).all() if (o.sam_notice_id or "").startswith(prefix)]

def test_redesign_identical_number_unrelated_titles_stay_separate(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _company(se, auth).id
        a = _row("rdu-a", "36C24626Q0901", "Roof Replacement", desc="Replace HVAC units and the roof on Building 4.")
        _rd_run(se, tmp_path, cid, [a], "a")
        o = _rd_mine(se, cid, "rdu-")[0]; o.status = "pursuing"; o.notes = "Site visit booked"; se.commit()
        b = _row("rdu-b", "36C24626Q0901", "Chiller Maintenance", desc="Annual HVAC chiller maintenance."); b["PostedDate"] = "2026-12-13"
        _rd_run(se, tmp_path, cid, [a, b], "b")
        mine = {o.sam_notice_id: o for o in _rd_mine(se, cid, "rdu-")}
        assert set(mine) == {"rdu-a", "rdu-b"}
        assert (mine["rdu-a"].title, mine["rdu-a"].status, mine["rdu-a"].notes) == ("Roof Replacement", "pursuing", "Site visit booked")
        assert len(mine["rdu-a"].versions or []) <= 1                     # no foreign notice in its history
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_redesign_identical_number_different_offices_stay_separate(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _company(se, auth).id
        a = _row("rdo-a", "RFQ-0942", "HVAC Chiller Service", dept="DEPT OF DEFENSE", office="W912DR USACE BALTIMORE")
        b = _row("rdo-b", "RFQ-0942", "HVAC Chiller Service", dept="DEPT OF DEFENSE", office="N40085 NAVFAC MID-ATLANTIC"); b["PostedDate"] = "2026-12-13"
        _rd_run(se, tmp_path, cid, [a], "a"); _rd_run(se, tmp_path, cid, [a, b], "b")
        assert {o.sam_notice_id for o in _rd_mine(se, cid, "rdo-")} == {"rdo-a", "rdo-b"}
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_redesign_deadline_corrected_into_the_past_reaches_the_customer(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _company(se, auth).id
        wk = (_date.today() + _td(days=7)).isoformat(); yday = (_date.today() - _td(days=1)).isoformat()
        _rd_run(se, tmp_path, cid, [_row("rdp-1", "RDP-1", "HVAC Past Correction", due=wk + "T14:00:00-05:00")], "a")
        o = _rd_mine(se, cid, "rdp-")[0]; o.status = "pursuing"; o.notes = "keep"; se.commit()
        _rd_run(se, tmp_path, cid, [_row("rdp-1", "RDP-1", "HVAC Past Correction", due=yday + "T14:00:00-05:00")], "b")
        o = _rd_mine(se, cid, "rdp-")[0]
        assert o.due_date == yday and o.response_deadline_raw == yday + "T14:00:00-05:00" and (o.status, o.notes) == ("pursuing", "keep")
        assert ING.is_open(m.o2d(o)) is False
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_redesign_expired_notices_are_not_new_discoveries(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _company(se, auth).id
        yday = (_date.today() - _td(days=1)).isoformat()
        _rd_run(se, tmp_path, cid, [_row("rdx-old", "RDX-1", "HVAC Already Closed", due=yday), _row("rdx-new", "RDX-2", "HVAC Open One")], "a")
        assert {o.sam_notice_id for o in _rd_mine(se, cid, "rdx-")} == {"rdx-new"}
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()

def test_redesign_rows_sharing_a_notice_id_are_all_corrected(tmp_path, auth):
    se = SessionLocal()
    try:
        cid = _company(se, auth).id
        d1 = (_date.today() + _td(days=9)).isoformat(); d2 = (_date.today() + _td(days=16)).isoformat()
        _rd_run(se, tmp_path, cid, [_row("rds-1", "RDS-1", "HVAC Shared Notice", due=d1)], "a")
        o = _rd_mine(se, cid, "rds-")[0]
        se.add(Opportunity(id="sam-rdscopy", company_id=cid, title=o.title, agency=o.agency, naics=o.naics, due_date=d1, source="sam.gov",
                           status="pursuing", notes="mine", sam_notice_id="rds-1", sam_sol_number=o.sam_sol_number, sam_type=o.sam_type)); se.commit()
        _rd_run(se, tmp_path, cid, [_row("rds-1", "RDS-1", "HVAC Shared Notice", due=d2)], "b")
        assert sorted(x.due_date for x in _rd_mine(se, cid, "rds-")) == [d2, d2]
        assert se.get(Opportunity, "sam-rdscopy").notes == "mine"
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()


def test_redesign_amendment_suffixes_join_the_same_procurement(tmp_path, auth):
    """Production fix carried over: AMENDMENT/MOD word suffixes, a 4-digit modification number and a QA suffix on a
    standard federal number are the same procurement; other look-alike numbers stay separate."""
    assert ING.sol_base("W912DR26R0001-AMENDMENT1") == "W912DR26R0001" and ING.sol_base("36C24227B00050001") == "36C24227B0005"
    assert ING.sol_base("19SP5027Q0002QA2") == "19SP5027Q0002" and ING.sol_base("RFQ-0942-2") == "RFQ09422"
    se = SessionLocal()
    try:
        cid = _company(se, auth).id
        a = _row("rda-1", "36C24227B0005", "HVAC Boiler Replacement Bldg 9")
        _rd_run(se, tmp_path, cid, [a], "a")
        o = _rd_mine(se, cid, "rda-")[0]; o.status = "pursuing"; o.notes = "keep"; se.commit()
        b = _row("rda-2", "36C24227B00050001", "HVAC Boiler Replacement Bldg 9 Amendment 1"); b["PostedDate"] = "2026-12-13"
        _rd_run(se, tmp_path, cid, [a, b], "b")
        live = [o for o in _rd_mine(se, cid, "rda-") if not o.superseded_by]
        assert len(live) == 1 and (live[0].status, live[0].notes) == ("pursuing", "keep")
    finally:
        se.query(PublicNotice).delete(); se.commit(); se.close()


def test_company_save_changes_only_what_is_sent_and_never_returns_the_sam_key(auth):
    se = SessionLocal()
    try:
        c = _company(se, auth); saved = (c.name, list(c.naics or []), c.sam_api_key, c.notify_enabled, c.notify_min_score)
        c.sam_api_key = "SAM-SECRET-123456"; c.notify_enabled = True; c.notify_min_score = 85; se.commit()
        r = client.put("/api/company", headers=auth, json={"name": c.name, "naics": ["236220"]})
        assert r.status_code == 200 and "sam_api_key" not in r.json() and r.json()["sam_api_key_set"] is True
        se.expire_all(); c = se.get(Company, c.id)
        assert (c.sam_api_key, c.notify_enabled, c.notify_min_score) == ("SAM-SECRET-123456", True, 85)   # untouched
        g = client.get("/api/company", headers=auth).json()
        assert "sam_api_key" not in g and "SECRET" not in str(g) and "stripe_customer_id" not in g and g["sam_api_key_set"]
        client.put("/api/company", headers=auth, json={"sam_api_key": ""}); se.expire_all()
        assert se.get(Company, c.id).sam_api_key == "SAM-SECRET-123456"                                     # blank field keeps the key
        assert client.put("/api/company", headers=auth, json={"digest_frequency": "hourly"}).status_code == 400
        assert client.put("/api/company", headers=auth, json={"name": "  "}).status_code == 400
    finally:
        se.expire_all(); c = se.get(Company, c.id)
        c.name, c.naics, c.sam_api_key, c.notify_enabled, c.notify_min_score = saved; se.commit(); se.close()


def test_backfill_and_notice_text_come_from_the_shared_public_notice(auth):
    from app.database import SessionLocal, Opportunity, PublicNotice
    from app import sync as SYNC
    se = SessionLocal()
    try:
        c = _company(se, auth)
        se.add(PublicNotice(notice_id="bf-n1", naics="238220", data={"pop_city": "Allenwood", "pop_state": "PA", "pop_zip": "17810",
               "contacts": [{"fullName": "Jo Officer", "email": "jo@agency.gov"}]}, description_text="<p>Replace two rooftop units.</p>"))
        se.add(Opportunity(id="bf-o1", company_id=c.id, title="Rooftop units", sam_notice_id="bf-n1", pop_city=None, status="pursuing", notes="mine"))
        se.commit()
        r = client.get("/api/opportunities/bf-o1/notice", headers=auth).json()
        assert r["description"] == "Replace two rooftop units." and r["pop_city"] == "Allenwood"
        assert SYNC.backfill_from_notices(se, c.id) >= 1
        se.expire_all(); o = se.get(Opportunity, "bf-o1")
        assert (o.pop_city, o.pop_zip, o.description_status, o.status, o.notes) == ("Allenwood", "17810", "fetched", "pursuing", "mine")
        o.pop_city = "Kept"; se.commit(); SYNC.backfill_from_notices(se, c.id); se.expire_all()
        assert se.get(Opportunity, "bf-o1").pop_city == "Kept"            # never overwrites a value already there
        assert client.get("/api/opportunities/nope/notice", headers=auth).status_code == 404
    finally:
        se.query(Opportunity).filter(Opportunity.id == "bf-o1").delete(); se.query(PublicNotice).filter(PublicNotice.notice_id == "bf-n1").delete()
        se.commit(); se.close()


def test_public_analysis_uses_the_notice_description_without_a_sam_key(auth, monkeypatch):
    import asyncio
    from app.database import SessionLocal, Opportunity, PublicNotice
    from app import intel as INTEL
    se = SessionLocal(); seen = {}
    async def fake(prompt, model, max_tokens=2000, **kw):
        seen["prompt"] = prompt
        return {"summary": {"what": "Replace two rooftop units.", "where": None, "scope": "", "next_step": ""}, "requirements": [], "key_dates": [], "not_found": []}, 10, 10
    monkeypatch.setattr(INTEL, "call_claude_json", fake)
    try:
        c = _company(se, auth)
        se.add(PublicNotice(notice_id="ai-n1", naics="238220", data={}, description_text="Replace two rooftop units at Building 9."))
        o = Opportunity(id="ai-o1", company_id=c.id, title="Rooftop units", sam_notice_id="ai-n1", resource_links=None); se.add(o); se.commit()
        na = asyncio.run(INTEL.ensure_public_analysis(se, o, ""))
        assert "Building 9" in seen["prompt"] and na.status == "partial" and o.description_status == "fetched"
        assert "Attachments on SAM.gov were not reviewed" in na.data["attachments_note"]
    finally:
        se.rollback(); se.query(Opportunity).filter(Opportunity.id == "ai-o1").delete(); se.query(PublicNotice).filter(PublicNotice.notice_id == "ai-n1").delete()
        from app.database import NoticeAnalysis; se.query(NoticeAnalysis).filter(NoticeAnalysis.notice_id == "ai-n1").delete(); se.commit(); se.close()


def test_password_change_needs_the_current_password():
    r = client.post("/api/signup", json={"email": "pw-change@example.com", "password": "first-pass-1", "company_name": "PW Co"})
    h = {"Authorization": "Bearer " + r.json()["token"]}
    assert client.post("/api/account/password", headers=h, json={"current_password": "wrong", "new_password": "second-pass-2"}).status_code == 400
    assert client.post("/api/account/password", headers=h, json={"current_password": "first-pass-1", "new_password": "short"}).status_code == 400
    assert client.post("/api/account/password", headers=h, json={"current_password": "first-pass-1", "new_password": "second-pass-2"}).json()["ok"]
    assert client.post("/api/login", json={"email": "pw-change@example.com", "password": "second-pass-2"}).status_code == 200
    assert client.post("/api/login", json={"email": "pw-change@example.com", "password": "first-pass-1"}).status_code == 401


def test_recompetes_limited_to_company_states(auth, fake_http):
    from datetime import date, timedelta
    soon = (date.today() + timedelta(days=60)).isoformat()
    sent = []
    def respond(url, json):
        sent.append(json["filters"].get("place_of_performance_locations"))
        far = {**_award("CA1", 300_000, soon), "Place of Performance State Code": "CA"}
        return FakeResp({"results": [_award("VA1", 300_000, soon), far], "page_metadata": {"hasNext": False}})
    fake_http.responder = staticmethod(respond)
    d = client.get("/api/recompetes?refresh=true", headers=auth).json()
    assert d["filters"]["where"] == "area" and d["filters"]["states"] == ["VA"]
    assert all(x == [{"country": "USA", "state": "VA"}] for x in sent)
    assert [x["award_id"] for x in d["recompetes"]] == ["VA1"] and d["recompetes"][0]["state"] == "VA"
    sent.clear()
    d = client.get("/api/recompetes?refresh=true&where=all", headers=auth).json()
    assert d["filters"]["where"] == "all" and all(x is None for x in sent)
    assert {x["award_id"] for x in d["recompetes"]} == {"VA1", "CA1"}


def test_recompete_descriptions_lengths_and_labels():
    assert m.recompete_description("IGF::OT::IGF HVAC MAINTENANCE AND REPAIR AT BUILDING 12") == "Hvac maintenance and repair at building 12"
    assert m.recompete_description("") == ""
    assert m.contract_length("2022-01-01", "2027-01-01") == "5-year contract"
    assert m.contract_length("2026-01-01", "2026-10-01") == "9-month contract"
    x = {"description": "IDIQ for roofing", "award_type": "", "length": "5-year contract"}
    assert any("Multiple-order" in t for t in m.recurrence_label(x, 1))
    # office volume is a note, not a label; no description means "not enough information", never a re-solicitation claim
    assert m.recurrence_label({"description": "", "length": ""}, 30) == m.recurrence_label({"description": "", "length": ""}, 1) == ["Not enough information to say whether this work recurs."]
    one = m.recurrence_label({"description": "Construction only: replace low pressure condensate piping", "length": "2-year contract"}, 1)[0]
    assert one.startswith("One-time construction") and "re-solicit" not in one and "competed again" in one
    assert m.recurrence_label({"description": "Grounds maintenance services", "length": "5-year contract"}, 1)[0].startswith("Recurring maintenance")

def test_recompete_watch_list(auth):
    d = {"incumbent": "Acme", "agency": "VA", "value": 900000, "end_date": "2027-06-30", "secret": "dropped"}
    assert client.post("/api/recompetes/watch", headers=auth, json={"award_id": "W1", "data": d}).json()["ok"]
    client.post("/api/recompetes/watch", headers=auth, json={"award_id": "W1", "data": d})
    w = client.get("/api/recompetes/watch", headers=auth).json()
    assert [x["award_id"] for x in w] == ["W1"] and w[0]["incumbent"] == "Acme" and "secret" not in w[0]
    client.delete("/api/recompetes/watch/W1", headers=auth)
    assert client.get("/api/recompetes/watch", headers=auth).json() == []

def test_profile_fields_for_assessment(auth):
    r = client.put("/api/company", headers=auth, json={"business_zip": "22801", "small_business": True, "work_types": ["construction", "rental", "bogus"], "aggregate_bonding": 5_000_000})
    d = r.json()
    assert d["business_zip"] == "22801" and d["small_business"] is True and d["work_types"] == ["construction", "rental"] and d["aggregate_bonding"] == 5_000_000
    assert client.put("/api/company", headers=auth, json={"clear_small_business": True}).json()["small_business"] is None
    assert client.put("/api/company", headers=auth, json={"business_zip": "2280"}).status_code == 400

def test_past_winners_similar_size_and_method(auth, fake_http):
    from app.database import SessionLocal, Opportunity
    client.put("/api/company", headers=auth, json={"bonding_capacity": 2_000_000})
    o = client.post("/api/opportunities", headers=auth, json={"title": "Roof Bldg 9", "agency": "VA", "naics": "238160", "location": "VA",
                    "due_date": "2027-03-01", "value": 0, "set_aside": "None", "scope": "x"}).json()
    rows = [{"Recipient Name": "Acme Roofing", "Award Amount": 900_000, "Awarding Agency": "VA", "Start Date": "2025-04-01", "generated_internal_id": "CONT_AWD_A1"},
            {"Recipient Name": "Acme Roofing", "Award Amount": 1_200_000, "Awarding Agency": "DoD", "Start Date": "2026-02-01", "generated_internal_id": "CONT_AWD_A2"},
            {"Recipient Name": "Beta Builders", "Award Amount": 1_900_000, "Awarding Agency": "VA", "Start Date": "2024-09-01", "generated_internal_id": "CONT_AWD_B1"},
            {"Recipient Name": "MULTIPLE RECIPIENTS", "Award Amount": 5, "Awarding Agency": "VA", "Start Date": "2024-01-01"}]
    fake_http.responder = staticmethod(lambda url, json: FakeResp({"results": rows, "page_metadata": {"hasNext": False}}))
    d = client.get(f"/api/opportunities/{o['id']}/past-winners", headers=auth).json()
    sent = fake_http.calls[-1]["json"]["filters"]
    assert sent["award_amounts"] == [{"lower_bound": 0, "upper_bound": 4_000_000.0}]
    assert d["scope"]["size"] == "similar" and d["scope"]["complete"] is True and d["scope"]["awards_read"] == 4
    w = d["winners"][0]
    assert w["name"] == "Acme Roofing" and w["awards"] == 2 and w["largest"] == 1_200_000 and w["latest"] == "2026-02-01" and w["example_url"].endswith("CONT_AWD_A2")
    assert all(x["name"] != "MULTIPLE RECIPIENTS" for x in d["winners"])
    d2 = client.get(f"/api/opportunities/{o['id']}/past-winners?size=all", headers=auth).json()
    assert "award_amounts" not in fake_http.calls[-1]["json"]["filters"] and d2["scope"]["size"] == "all"

def test_submission_recording_and_status_validation(auth):
    o = client.post("/api/opportunities", headers=auth, json={"title": "Paving Lot 4", "agency": "VA", "naics": "238220", "location": "VA",
                    "due_date": "2027-03-01", "value": 0, "set_aside": "None", "scope": "x"}).json()
    assert client.put(f"/api/opportunities/{o['id']}", headers=auth, json={"status": "bidding"}).status_code == 400
    d = client.put(f"/api/opportunities/{o['id']}", headers=auth, json={"status": "submitted"}).json()
    assert d["status"] == "submitted" and len(d["submitted_at"]) == 10           # today, Eastern
    d = client.put(f"/api/opportunities/{o['id']}", headers=auth, json={"submitted_at": "2027-02-27", "bid_amount": 1_250_000, "submission_ref": " Email confirmation "}).json()
    assert (d["submitted_at"], d["bid_amount"], d["submission_ref"]) == ("2027-02-27", 1_250_000, "Email confirmation")
    assert client.put(f"/api/opportunities/{o['id']}", headers=auth, json={"submitted_at": "02/27/2027"}).status_code == 400
    assert client.put(f"/api/opportunities/{o['id']}", headers=auth, json={"bid_amount": -5}).status_code == 400

def test_document_categories_and_expiry(auth):
    from datetime import date, timedelta
    soon = (date.today() + timedelta(days=10)).isoformat(); past = (date.today() - timedelta(days=3)).isoformat()
    a = client.post("/api/documents", headers=auth, json={"name": "COI.pdf", "category": "insurance", "file_data": "data:application/pdf;base64,AA==", "file_type": "application/pdf", "expires_on": soon}).json()["id"]
    b = client.post("/api/documents", headers=auth, json={"name": "Bond.pdf", "category": "made-up", "file_data": "data:application/pdf;base64,AA==", "file_type": "application/pdf"}).json()["id"]
    docs = {d["id"]: d for d in client.get("/api/documents", headers=auth).json()}
    assert docs[a]["expiry"] == "soon" and docs[a]["expires_on"] == soon and docs[b]["category"] == "other" and docs[b]["expiry"] is None
    assert client.patch(f"/api/documents/{b}", headers=auth, json={"category": "bonding", "expires_on": past}).json()["ok"]
    docs = {d["id"]: d for d in client.get("/api/documents", headers=auth).json()}
    assert docs[b]["category"] == "bonding" and docs[b]["expiry"] == "expired"
    assert client.patch(f"/api/documents/{b}", headers=auth, json={"expires_on": "3/1/27"}).status_code == 400
    assert client.post("/api/documents", headers=auth, json={"name": "x", "file_data": "", "expires_on": "soon"}).status_code == 400

def test_field_report_ai_cannot_add_facts(auth, fake_http):
    fake_http.responder = staticmethod(lambda url, json: FakeResp({"content": [{"type": "text", "text":
        '{"work":"Set RTU-2 on the roof","crew":"6 electricians and 2 plumbers on site","issues":"Crane arrived late","safety":null,"weather":"Sunny, 45 degrees","tomorrow":null}'}]}))
    d = _fr(auth, "Set RTU-2 on the roof. Crane arrived late. Electricians on site.")
    rep = d["report"]
    assert "6 electricians" not in rep and "45 degrees" not in rep and "Sunny" not in rep
    assert "Electricians on site." in rep.split("─── CREW AND SUBS ───")[1].split("───")[0]   # the notes' own words
    assert "Crane arrived late" in rep and set(d["replaced_sections"]) == {"crew", "weather"}
    assert "word for word from your notes" in rep

def test_field_report_grounding_allows_rewording():
    assert m.fr_grounded("Installed ductwork on level 2", "installing ductwork level 2 today")
    assert not m.fr_grounded("Installed ductwork on level 3", "installing ductwork level 2 today")
    assert not m.fr_grounded("Inspector approved the framing", "framing continued")

def test_email_delivery_status_and_csv_export(auth):
    assert client.get("/api/settings/email", headers=auth).json()["delivery"] == "paused"     # CUSTOMER_EMAIL_MODE is off in tests
    r = client.get("/api/export/opportunities.csv", headers=auth)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.text.splitlines()[0].startswith("Title,Agency,Solicitation")

def test_csv_import_validates_dedupes_and_reports(auth):
    csv_text = ("Bid Number,Project,Owner,Closing Date,State,Estimated Value\n"
                "IFB-1,Roof Replacement Station 4,City of Richmond,01/30/2027,VA,\"$450,000\"\n"
                "IFB-1,Roof Replacement Station 4 (repost),City of Richmond,01/30/2027,VA,\n"
                ",HVAC Upgrade Library,Henrico County,soon,VA,\n"
                ",,Nobody,2027-02-01,VA,\n"
                ",Paving Lot B,Chesterfield County,2027-02-15,VA,\n")
    d = client.post("/api/opportunities/import", headers=auth, json={"csv": csv_text, "dry_run": True}).json()
    assert d["dry_run"] and d["added"] == 2 and d["columns"]["title"] == "Project" and d["columns"]["due_date"] == "Closing Date"
    assert [x["row"] for x in d["duplicates"]] == [3]
    assert {x["row"]: x["error"] for x in d["errors"]} == {4: 'couldn\'t read the date "soon"', 5: "no title"}
    before = len(client.get("/api/opportunities", headers=auth).json())
    d = client.post("/api/opportunities/import", headers=auth, json={"csv": csv_text}).json()
    assert d["added"] == 2 and len(client.get("/api/opportunities", headers=auth).json()) == before + 2
    again = client.post("/api/opportunities/import", headers=auth, json={"csv": csv_text}).json()
    assert again["added"] == 0 and len(again["duplicates"]) == 3
    assert client.post("/api/opportunities/import", headers=auth, json={"csv": "a,b\n1,2\n"}).status_code == 400

def test_capability_statement_from_own_data(auth):
    import base64
    client.put("/api/company", headers=auth, json={"name": "Test Co", "naics": ["238220", "236220"], "services": ["HVAC", "commercial renovation"], "uei": "ab12cd34ef56", "cage_code": "1abc2"})
    assert client.put("/api/company", headers=auth, json={"uei": "short"}).status_code == 400
    d = client.get("/api/capability-statement", headers=auth).json()
    pdf = base64.b64decode(d["pdf"])
    assert pdf.startswith(b"%PDF") and d["filename"].endswith("Capability Statement.pdf")
    assert any("past performance" in m for m in d["missing"]) and not any("UEI" in m for m in d["missing"])


def test_recompete_possible_followons():
    from types import SimpleNamespace as N
    w = {"naics": "238160", "sub_agency": "Defense Logistics Agency", "description": "Roof replacement building 70 DSCR Richmond"}
    opps = [N(id="a", title="DSCR Building 70 Roof Replacement", agency="DEPT OF DEFENSE.DEFENSE LOGISTICS AGENCY", naics="238160", sam_posted_date="2026-12-10", due_date="2026-12-28"),
            N(id="b", title="DSCR Building 70 Roof Replacement", agency="VETERANS AFFAIRS", naics="238160", sam_posted_date="2026-12-10", due_date=""),
            N(id="c", title="Paint offices", agency="DEFENSE LOGISTICS AGENCY", naics="238160", sam_posted_date="", due_date="")]
    f = m.rc_followons(w, opps)
    assert [x["id"] for x in f] == ["a"] and "dscr" in f[0]["shared_words"]
