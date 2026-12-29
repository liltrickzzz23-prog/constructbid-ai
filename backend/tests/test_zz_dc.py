"""Washington, DC open data source (Cycle 5, Phase 5): kept apart from federal data, credited, never guessed, safe when it fails."""
import os, sys, uuid, json
sys.path.insert(0, os.path.dirname(__file__))
from datetime import datetime, timedelta, timezone, date
import pytest, httpx
from test_zz_cycle5_changes import client, D, m, T, G
from app import dcsource as DC, eligibility as EL

ms = lambda d, h=14: int(datetime(d.year, d.month, d.day, h + 5, tzinfo=timezone.utc).timestamp() * 1000)
def row(num="Doc900001", title="HVAC Replacement at Fleet Garage (fictional)", code="9145000", text="HEATING, VENTILATING AND AIR CONDITIONING, INSTALLATION", due=20, status="OPEN", **k):
    return {"SOLICITATIONNUMBER": num, "SOLICITATIONTITLE": title, "NIGPCODE": code, "NIGPCODEDESCRIPTION": text, "MARKETTYPE": "Open", "AGENCY_NAME": "Department of Public Works", "OPENDATE": ms(T - timedelta(days=3)), "CLOSEDATE": ms(T + timedelta(days=due)), "DUE_DATE": None, "EVENTDISPLAYSTATUS": status,
            "PROCUREMENTMETHOD": "Competitive Sealed Bid (IFB)", "CONTRACTTYPE": "Firm Fixed Price", "OWNER": "Pat Buyer", "EMAIL": "pat.buyer@example.invalid", "REC_LASTMODIFIED_DATE": 1, "DOCUMENTVERSION": "1", "SYNOPSIS": None, "WORKSITELOCATION": None, "OBJECT_ID": uuid.uuid4().int % 10**7, **k}
class Feed:
    """Stands in for DC's service. The live service is only read on staging."""
    def __init__(s, rows, **k): s.rows = rows; s.k = k
    def client(s):
        def h(q):
            if s.k.get("down"): return httpx.Response(503)
            p = q.url.params
            if not str(q.url.path).endswith("query"):
                f = sorted(DC.FIELDS_NEEDED | set(row())); f = [x for x in f if x not in s.k.get("drop", ())]
                return httpx.Response(200, json={"maxRecordCount": 1000, "fields": [{"name": x, "type": "esriFieldTypeOID" if x == "OBJECT_ID" else "esriFieldTypeString"} for x in f]})
            if p.get("returnCountOnly"): return httpx.Response(200, json={"count": len(s.rows) + s.k.get("short", 0)})
            i = int(p["resultOffset"]); return httpx.Response(200, json={"features": [{"attributes": r} for r in s.rows[i:i + int(p["resultRecordCount"])]]})
        return httpx.Client(transport=httpx.MockTransport(h))
@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv("DC_SOURCE", "1"); monkeypatch.setenv("SKIP_BACKGROUND_MATCH", "1"); se = D.SessionLocal(); se.query(D.LocalNotice).delete(); se.query(D.SyncRun).filter(D.SyncRun.kind == "dc_pass").delete(); se.commit(); se.close(); yield
def acct(**k):
    h = {"Authorization": "Bearer " + client.post("/api/signup", json={"email": f"dc-{uuid.uuid4().hex[:8]}@example.com", "password": "dc-password-1", "company_name": "Capital Mechanical (fictional)"}).json()["token"]}
    client.put("/api/company", headers=h, json={"naics": ["238220"], "services": ["HVAC", "plumbing"], "regions": ["DC", "MD"], "bonding_capacity": 1_000_000, **k}); return h
def go(rows, **k):
    se = D.SessionLocal(); r = DC.run(se, "test", Feed(rows, **k).client()); se.close(); return r
def mine(h): return [o for o in client.get("/api/opportunities", headers=h).json() if o["source"] == "dc_pass"]

def test_lines_of_one_solicitation_are_one_record_and_different_numbers_never_merge():
    rs = DC.fold([row(), row(code="9145027", text="AIR CONDITIONING, CENTRAL"), row(num="Doc900002"), row(num="DCKA\x1a2027\x1aB\x1a0023", title="Alley\x1as Repair")]); assert len(rs) == 3 and len(rs["DOC900001"]["lines"]) == 2
    r = rs["DCKA-2027-B-0023"]; assert r["number"] == "DCKA-2027-B-0023" and r["number_raw"].count("\x1a") == 3 and r["title"] == "Alley's Repair"
def test_construction_is_told_from_everything_else_filed_beside_it():
    W = lambda t, c, x: DC.is_work(t, [{"code": c, "text": x}])
    assert W("Reconstruction of Kenilworth Avenue, NE", "9135000", "Construction Services, Heavy") and W("Fire Extinguisher Maintenance, Replacements, & Repairs", "9362900", "FIRE PROTECTION") and W("5201 Central Avenue SE (2)", "9111600", "C.I.P., Construction and Rehabilitation, Buildings") is False       # nothing in the title or a construction class: left out, a known miss
    for t, c, x in (("IFB-Pregnancy Risk Assessment Monitoring System", "9114600", "C.I.P., Other Services"), ("Bridge Repair and Replacement Design Services", "9064640", "Architectural Services"), ("Facilities Office Supplies", "6150000", "OFFICE SUPPLIES"), ("AWS Training", "9247835", "TRAINING")): assert not W(t, c, x), t
def test_a_match_is_labeled_dc_credits_the_source_and_assumes_nothing_federal():
    h = acct(); assert go([row()])["added"] >= 1; o, = mine(h)
    assert o["origin"]["kind"] == "dc" and not o["origin"]["official"] and not o["sam_notice_id"] and not o["naics"] and o["sam_sol_number"] == "Doc900001" and o["prov"]["due_date"] == "dc" and o["prov"]["naics"] == "missing" and o["prov"]["value"] == "missing" and o["agency"].endswith("Washington DC government")
    assert o["rec"]["key"] in ("strong", "review") and "SAM.gov" not in json.dumps(o["rec"]).replace("not on SAM.gov", ""); rq = client.get(f"/api/opportunities/{o['id']}/requirements", headers=h).json(); assert not rq["_federal"] and not {"sam", "reps", "size"} & {e["id"] for e in rq["eligibility"]}
    s = client.get("/api/sources", headers=h).json()["dc"]; assert s["on"] and "CC BY 4.0" in s["credit"] and "Not General Services" in s["covers"] and not s["stale"]
def test_dc_set_aside_is_its_own_program():
    h = acct(certifications=["HUBZone", "8(a)"], small_business=True); go([row(MARKETTYPE="Set Aside")]); o, = mine(h); assert "CBE" in o["set_aside"] and "confirm" in json.dumps(o["rec"]["assess"]).lower()
    e = next(e for e in client.get(f"/api/opportunities/{o['id']}/requirements", headers=h).json()["eligibility"] if e["id"] == "setaside"); assert e["label"] == "DC CBE status" and e["state"] == "confirm" and "doesn't count" in e["evidence"]
def test_only_the_right_trade_and_place_and_never_a_closed_one():
    a, b, c = acct(), acct(services=["roofing"], naics=["238160"]), acct(regions=["TX"]); go([row(), row(num="Doc900003", status="CLOSED"), row(num="Doc900004", due=-2), row(num="Doc900005", title="CANCELLED: HVAC Repair")]); assert [o["sam_sol_number"] for o in mine(a)] == ["Doc900001"] and not mine(b) and not mine(c)
def test_running_twice_adds_nothing_and_changes_keep_the_contractors_own_work():
    h = acct(); go([row()]); assert go([row()])["added"] == 0; o, = mine(h); client.put(f"/api/opportunities/{o['id']}", headers=h, json={"status": "pursuing", "notes": "call Pat"})
    r = go([row(due=27)]); assert r["updated"] == 1 and r["matched_updated"] >= 1; n, = mine(h); assert n["id"] == o["id"] and n["status"] == "pursuing" and n["notes"] == "call Pat" and n["due_date"] == (T + timedelta(days=27)).isoformat() and len(n["versions"]) == 1
    go([row(due=27, SYNOPSIS="This solicitation is cancelled.")]); n, = mine(h); assert n["title"].startswith("CANCELLED") and n["status"] == "pursuing"
def test_a_number_the_contractor_already_added_is_not_added_again():
    h = acct(); client.post("/api/opportunities/import", headers=h, json={"filename": "x.csv", "csv": f"Title,Agency,Solicitation,Due date,Location,NAICS,Set-aside,Value,Description\nHVAC,DC,Doc900001,{(T + timedelta(days=9)).isoformat()},DC,238220,,,Replace HVAC\n"}); go([row()]); assert not mine(h)
@pytest.mark.parametrize("bad", [{"down": True}, {"short": 5}, {"drop": ("CLOSEDATE",)}])
def test_when_the_source_fails_yesterdays_records_stay_and_the_failure_is_recorded(bad):
    h = acct(); go([row()]); r = go([row(title="Changed")], **bad); assert r["status"] == "failed"; o, = mine(h); assert "Changed" not in o["title"]; se = D.SessionLocal(); x = se.query(D.SyncRun).filter(D.SyncRun.kind == "dc_pass").order_by(D.SyncRun.started_at.desc()).first(); assert x.status == "failed" and "kept" in x.error_detail and se.query(D.LocalNotice).count() == 1; se.close()
    assert client.get("/api/sources", headers=h).json()["dc"]["last_failed"]
def test_a_mostly_empty_read_is_refused():
    go([row(num=f"Doc91{i:04d}") for i in range(60)]); r = go([row()]); assert r["status"] == "failed" and "Nothing was changed" in r["error"]; se = D.SessionLocal(); assert se.query(D.LocalNotice).filter(D.LocalNotice.gone_at.is_(None)).count() == 60; se.close()
def test_missing_information_is_listed_and_the_proposal_works_without_federal_parts():
    r = DC.fold([row()])["DOC900001"]; assert {"a description", "where the work is", "a contract value", "the solicitation documents"} <= set(r["missing"])
    h = acct(); go([row()]); o, = mine(h); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": o["id"]}).json()["id"]; g = client.get(f"/api/proposals/{pid}", headers=h).json(); dr = " ".join(x["text"] for x in client.post(f"/api/proposals/{pid}/draft-all", headers=h).json()["sections"])
    assert "UEI" not in dr and "CAGE" not in dr and "SAM.gov" not in dr and g["kind"] == "sealed_bid" and not any(x in json.dumps(g["req"]) for x in ("SF 1449", "FAR 52", "wage determination"))
def test_off_by_default_everywhere(monkeypatch):
    monkeypatch.delenv("DC_SOURCE"); h = acct(); assert client.get("/api/sources", headers=h).json()["dc"] == {"on": False}; se = D.SessionLocal(); assert not DC.due(se); se.close()
def test_federal_data_is_untouched():
    se = D.SessionLocal(); a = se.query(D.PublicNotice).count(); se.close(); go([row()]); se = D.SessionLocal(); assert se.query(D.PublicNotice).count() == a; se.close()


def test_work_for_an_approved_list_is_not_offered_to_everyone():
    from app import dcsource as DCS
    T = lambda t: bool(DCS.CLOSED_LIST.search(t))
    assert all(T(x) for x in ("RFTOB Batch 2603 Interior (BOA Vendors Only)", "DHCD Small Building Program 2711 Qst SE (DHCD Qualified Vendors Only)", "FY27-DHCD-SFRRP Batch 2701-Roofing (Set-aside BOA Contractors Only)"))
    assert not any(T(x) for x in ("11th Street Bridge Park", "FY26 - Gym Room Painting", "FY26-DHCD-RFQqu for Roofing Replacement Services on DC Single Family Homes"))
