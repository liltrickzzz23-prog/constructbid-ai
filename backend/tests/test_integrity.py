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
from fastapi.testclient import TestClient
import app.main as m
from app.database import init_db

init_db()
client = TestClient(m.app)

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
            "Awarding Agency": "DoD", "End Date": end, "NAICS": {"code": "238220"}}


def _band_responder(by_band):
    """by_band: function(lower, upper, page) -> (results, hasNext)"""
    def respond(url, json):
        amt = json["filters"]["award_amounts"][0]
        res, nxt = by_band(amt["lower_bound"], amt.get("upper_bound"), json["page"])
        return FakeResp({"results": res, "page_metadata": {"hasNext": nxt}})
    return staticmethod(respond)


def test_recompete_bands():
    assert m.recompete_bands(0, 6_000_000) == [(0.0, 1_000_000.0), (1_000_000.0, 5_000_000.0), (5_000_000.0, 6_000_000.0)]
    assert m.recompete_bands(0, None)[-1] == (100_000_000.0, None)
    assert m.recompete_bands(2_000_000, 3_000_000) == [(2_000_000.0, 3_000_000.0)]


def test_recompete_cap_rules():
    assert m.recompete_cap(0) == 25_000_000
    assert m.recompete_cap(1_000_000) == 5_000_000
    assert m.recompete_cap(10_000_000) == 30_000_000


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
    assert d["filters"]["size"] == "fit" and d["filters"]["max_value"] == 6_000_000.0
    assert d["retrieval"]["complete"] is False  # bigger bands hit the page limit; UI must say so
    sent = {(c["json"]["filters"]["award_amounts"][0]["lower_bound"], c["json"]["filters"]["award_amounts"][0].get("upper_bound")) for c in fake_http.calls}
    assert sent == {(0.0, 1_000_000.0), (1_000_000.0, 5_000_000.0), (5_000_000.0, 6_000_000.0)}


def test_recompetes_drops_oversized_and_sorts_by_end_date(auth, fake_http):
    from datetime import date, timedelta
    d1 = (date.today() + timedelta(days=30)).isoformat(); d2 = (date.today() + timedelta(days=200)).isoformat()
    def by_band(lo, hi, page):
        return ([_award("BIG", 216_800_000, d1), _award("B", 3_400_000, d2), _award("A", 800_000, d1)], False) if lo == 0 else ([], False)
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

def test_refresh_reports_expired_key(auth, monkeypatch):
    class C(FakeClient):
        async def get(self, url, params=None): return FakeResp({}, 401)
    monkeypatch.setattr(m.httpx, "AsyncClient", C)
    client.put("/api/company", headers=auth, json={"name": "Test Co", "services": ["HVAC"], "certifications": ["SDVOSB"],
        "naics": ["238220"], "bonding_capacity": 2_000_000, "regions": ["VA"], "sam_api_key": "expired"})
    r = client.post("/api/sam-refresh", headers=auth, json={"days_back": 5, "min_score": 40})
    assert r.status_code == 400 and "expire" in r.json()["detail"]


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
