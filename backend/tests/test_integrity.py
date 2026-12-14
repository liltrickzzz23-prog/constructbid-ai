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

def test_field_report_does_not_claim_no_incidents(auth):
    r = client.post("/api/field-report", headers=auth,
                    json={"project_name": "Bldg 304", "notes": "Replaced two RTUs."})
    rep = r.json()["report"]
    assert "Incidents: None" not in rep
    assert "Not reported" in rep
    assert "Replaced two RTUs." in rep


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
    assert "NOT a probability of winning" in prompt
    assert "Never give odds" in prompt


# ---------- recompetes ----------

def _award(aid, amount, end):
    return {"Award ID": aid, "Recipient Name": "X", "Award Amount": amount,
            "Awarding Agency": "DoD", "End Date": end, "NAICS": {"code": "238220"}}


def test_recompetes_caps_contract_size(auth, fake_http):
    from datetime import date, timedelta
    soon = (date.today() + timedelta(days=60)).isoformat()
    fake_http.responder = staticmethod(lambda url, json: FakeResp({"results": [
        _award("BIG", 216_800_000, soon), _award("SMALL", 3_400_000, soon)]}))
    r = client.get("/api/recompetes", headers=auth)
    d = r.json()
    req = fake_http.calls[0]["json"]
    # bonding 2M -> cap = max(2M*3, 5M) = 6M, sent to USAspending as a filter
    assert req["filters"]["award_amounts"] == [{"lower_bound": 0, "upper_bound": 6_000_000.0}]
    assert d["max_value"] == 6_000_000.0
    ids = [x["award_id"] for x in d["recompetes"]]
    assert ids == ["SMALL"]  # the $216.8M award is dropped even if the API returns it


def test_recompete_cap_rules():
    assert m.recompete_cap(0) == 25_000_000
    assert m.recompete_cap(1_000_000) == 5_000_000
    assert m.recompete_cap(10_000_000) == 30_000_000
    assert m.recompete_cap(10_000_000, 50_000_000) == 50_000_000
