"""Opportunity numbers: two matches can no longer draw the same one; numbers already saved never change."""
import re, types, uuid
from test_sync import client, m, SYNC, SessionLocal, Opportunity, _row, _write_extract, _cid
import pytest

@pytest.fixture(scope="module")
def auth():
    r = client.post("/api/signup", json={"email": "ids@example.com", "password": "pw123456", "company_name": "Ids Co"}); h = {"Authorization": f"Bearer {r.json()['token']}"}
    client.put("/api/company", headers=h, json={"services": ["HVAC"], "naics": ["238220"], "certifications": ["SDVOSB"], "regions": ["VA"], "bonding_capacity": 2_000_000}); return h

def _add(tmp_path, ids):
    se = SessionLocal(); SYNC.import_extract_file(se, _write_extract(tmp_path, [_row(i, i.upper(), f"HVAC Job {i}") for i in ids])); se.close()
def _match(auth):
    import asyncio; se = SessionLocal()
    try: return asyncio.run(m.run_matching(se, trigger="test", company_ids={_cid(auth)}))
    finally: se.close()

def test_same_first_eight_characters_no_longer_collide(tmp_path, auth, monkeypatch):
    """Before this change, two numbers that agreed in their first 8 characters made that company's whole match fail."""
    _add(tmp_path, ["idq1", "idq2", "idq3"]); n = iter(range(10 ** 6)); real = uuid.uuid4
    monkeypatch.setattr(SYNC.uuid, "uuid4", lambda: types.SimpleNamespace(hex="abcdef12" + real().hex[8:]))
    r = _match(auth); assert r["failed_companies"] == 0 and r["added"] >= 3

def test_new_numbers_are_long_and_old_ones_keep_working(tmp_path, auth):
    se = SessionLocal(); cid = _cid(auth)
    se.add(Opportunity(id="sam-1a2b3c4d", company_id=cid, title="Saved before", agency="Army", naics="238220", source="sam.gov", status="pursuing", notes="walked the site", sam_notice_id="idold", location="VA", due_date="2099-01-01")); se.commit(); se.close()
    _add(tmp_path, ["idold", "idnew"]); _match(auth)
    o = {x["id"]: x for x in (lambda j: j["opportunities"] if isinstance(j, dict) else j)(client.get("/api/opportunities", headers=auth).json())}
    assert o["sam-1a2b3c4d"]["status"] == "pursuing" and o["sam-1a2b3c4d"]["notes"] == "walked the site"
    se = SessionLocal(); rows = {i: n for i, n in se.query(Opportunity.id, Opportunity.sam_notice_id).filter(Opportunity.company_id == cid)}; se.close()
    assert list(rows.values()).count("idold") == 1 and all(re.fullmatch(r"sam-[0-9a-f]{16}", i) for i, n in rows.items() if n == "idnew")
    assert client.put("/api/opportunities/sam-1a2b3c4d", headers=auth, json={"status": "submitted"}).status_code == 200
    new = next(i for i, n in rows.items() if n == "idnew"); assert client.put(f"/api/opportunities/{new}", headers=auth, json={"status": "pursuing"}).status_code == 200

def test_an_opportunity_added_by_hand(auth):
    r = client.post("/api/opportunities", headers=auth, json={"title": "Church roof", "agency": "Example", "naics": "238160", "location": "VA", "due_date": "2099-01-01", "value": 1, "set_aside": "", "scope": "roof"}); assert r.status_code == 200
    se = SessionLocal(); assert any(re.fullmatch(r"opp-[0-9a-f]{16}", i) for (i,) in se.query(Opportunity.id).filter(Opportunity.company_id == _cid(auth))); se.close()
