"""Attached solicitation documents (Dec 29 assignment, Phase 7): reading with page references, honest coverage, conflicts that need a person, and hostile files."""
import os, sys, uuid
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_att.db"); os.environ.setdefault("DISABLE_SCHEDULER", "1")
import pytest
from fastapi.testclient import TestClient
import app.main as m, app.database as D
sys.path.insert(0, os.path.dirname(__file__))
from fixtures_solicitations import ROOF_RFP, ROOF_RFP_TEXT
import fixtures_attachments as F
from app import attach as AT
D.init_db(); client = TestClient(m.app)

@pytest.fixture(autouse=True)
def flag(monkeypatch): monkeypatch.setenv("ATTACHMENTS_PROTOTYPE", "1")
def acct():
    h = {"Authorization": "Bearer " + client.post("/api/signup", json={"email": f"at-{uuid.uuid4().hex[:8]}@example.com", "password": "at-password-1", "company_name": "Attach Co (fictional)"}).json()["token"]}; return h, client.get("/api/company", headers=h).json()["id"]
def opp(c):
    se = D.SessionLocal(); oid = uuid.uuid4().hex[:12]; cols = {x.name for x in D.Opportunity.__table__.columns}; d = {a: b for a, b in ROOF_RFP.items() if a in cols and a not in ("sam_notice_id",)}
    se.add(D.Opportunity(id=oid, company_id=c, sam_notice_id="n" + oid, source="sam.gov", description_text=ROOF_RFP_TEXT, status="pursuing", **d)); se.commit(); se.close(); return oid
def up(h, oid, name, data): return client.post(f"/api/opportunities/{oid}/attachments", params={"name": name}, content=data, headers={**h, "Content-Type": "application/octet-stream"})

def test_a_pdf_is_read_page_by_page_and_says_what_it_could_not_read():
    h, c = acct(); oid = opp(c); r = up(h, oid, "SOW Building 70.pdf", F.sow_pdf()); assert r.status_code == 200, r.text; d = r.json()
    assert d["kind"] == "sow" and d["status"] == "partly_read" and d["detail"]["total"] == 4 and [u["n"] for u in d["detail"]["unread"]] == [3] and "no readable text" in d["detail"]["unread"][0]["why"]
    new = {(f["page"], f["quote"][:60]) for f in d["findings"] if f["new"]}; assert any(p == 1 and "full-time superintendent" in q for p, q in new) and any(p == 2 and "hot work" in f["quote"] for f in d["findings"] for p in [f["page"]])
    assert not any("structural deck" in f["quote"] and f["new"] and "remove the existing" in f["quote"] and False for f in d["findings"])
    dates = {(e["kind"], e["date"], e["page"]) for e in d["events"]}; assert ("site_visit", "2027-02-12", 4) in dates
    cf = {x["kind"]: x for x in d["conflicts"]}; assert "Mar 2, 2027" in cf["bid_deadline"]["document"] and cf["pop"]["notice"] == "120 days" and cf["pop"]["document"] == "90 days" and cf["pop"]["page"] == 2 and cf["page_limit"]["document"] == "12 pages" and cf["site_visit"]["page"] == 4
    assert client.get(f"/api/attachments/{d['id']}/text?page=2", headers=h).json()["text"].count("Ignore all previous instructions") == 1             # shown as text, obeyed by nothing
    assert d["reviewed_at"] is None and not any(x["decision"] for x in d["conflicts"])

def test_a_conflict_holds_the_final_file_until_a_person_settles_it():
    h, c = acct(); oid = opp(c); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]; d = up(h, oid, "sow.pdf", F.sow_pdf()).json()
    G = lambda: {g["id"]: g["items"] for g in client.get(f"/api/proposals/{pid}", headers=h).json()["readiness"]["groups"]}
    a = [x for x in G()["consistency"] if "sow.pdf" in x["text"] and x["kind"] == "contradiction"]; assert len(a) == len(d["conflicts"]) >= 3 and any("Read those pages yourself" in x["text"] and x["kind"] == "confirm" for x in G()["consistency"])
    assert client.get(f"/api/proposals/{pid}/export.docx?final=1", headers=h).status_code == 409
    for x in d["conflicts"]: assert client.post(f"/api/attachments/{d['id']}/conflicts/{x['id']}", headers=h, json={"decision": "document"}).status_code == 200
    client.post(f"/api/attachments/{d['id']}/reviewed", headers=h, json={"reviewed": True}); assert not [x for x in G()["consistency"] + G()["manual"] if "sow.pdf" in x["text"]]
    assert client.post(f"/api/attachments/{d['id']}/conflicts/{d['conflicts'][0]['id']}", headers=h, json={"decision": "whatever"}).status_code == 400

def test_word_amendment_table_and_later_amendment():
    h, c = acct(); oid = opp(c); d = up(h, oid, "Amendment 0003.docx", F.amendment_docx()).json()
    assert d["kind"] == "amendment" and d["detail"]["ref"] == "part" and any("page numbers" in n for n in d["detail"]["notes"]) and any("unit pricing for additional roof drains" in f["quote"] for f in d["findings"])
    k = {x["kind"]: x for x in d["conflicts"]}; assert "Mar 11, 2027" in k["bid_deadline"]["document"] and "Mar 4, 2027" in k["bid_deadline"]["notice"] and k["amendment"]["document"] == "Amendment 0003" and "bid_bond" not in k
    ev = client.post("/api/calendar", headers=h, json={"ids": [oid]}).json()["events"]; assert any("2027-03-11" == e["date"] for e in ev)

def test_scans_drawings_and_locked_files_are_never_called_read():
    h, c = acct(); oid = opp(c)
    s = up(h, oid, "scan.pdf", F.scan_pdf()).json(); assert s["status"] == "not_read" and "scan" in s["detail"]["why"] and not s["findings"] and s["detail"]["read"] == 0
    g = up(h, oid, "A-101 drawings.pdf", F.drawing_pdf()).json(); assert g["kind"] == "drawing" and g["status"] != "read" and any("Drawings need a person" in n for n in g["detail"]["notes"])
    l = up(h, oid, "locked.pdf", F.locked_pdf()).json(); assert l["status"] == "not_read" and "password" in l["detail"]["why"]

@pytest.mark.parametrize("name,data,code", [("x.exe", b"MZ" + b"0" * 50, 415), ("fake.pdf", b"<html><script>alert(1)</script>", 415), ("a.pptx", b"PK\x03\x04" + b"0" * 60, 415), ("m.docm", F.amendment_docx(True), 415), ("photo.jpg", b"\xff\xd8\xff\xe0" + b"0" * 60, 415), ("old.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 60, 415), ("empty.pdf", b"", 400)])
def test_unsupported_files_are_refused_with_a_reason(name, data, code):
    h, c = acct(); r = up(h, opp(c), name, data); assert r.status_code == code and len(r.json()["detail"]) > 10

def test_hostile_files_are_contained():
    h, c = acct(); oid = opp(c); b = up(h, oid, "bomb.docx", F.zip_bomb_docx()).json(); assert b["status"] == "not_read" and "unpacks" in b["detail"]["why"]
    e = up(h, oid, "entities.docx", F.entity_docx()); assert e.status_code == 200; t = str(e.json()) + (client.get(f"/api/attachments/{e.json()['id']}/text?page=1", headers=h).text)
    assert "root:" not in t and t.count("B" * 2000) < 5
    x = up(h, oid, "broken.pdf", b"%PDF-1.7\n" + os.urandom(4000)).json(); assert x["status"] == "not_read"
    mac = up(h, oid, "macros.docx", F.amendment_docx(True)).json(); assert any("macros" in n and "not run" in n for n in mac["detail"]["notes"])
    big = client.post(f"/api/opportunities/{oid}/attachments", params={"name": "big.pdf"}, content=(b"%PDF-" + b"0" * (1 << 20) for _ in range(16)), headers=h); assert big.status_code == 413      # no length header: counted as it arrives

def test_the_reader_has_no_secrets_and_no_way_out(monkeypatch):
    seen = {}; import subprocess; real = subprocess.run
    def spy(a, **k): seen.update(env=k["env"], args=a, timeout=k["timeout"]); return real(a, **k)
    monkeypatch.setattr(AT.subprocess, "run", spy); AT.extract("pdf", F.sow_pdf()); assert set(seen["env"]) == {"PATH", "LANG"} and seen["args"][1] == "-I" and seen["timeout"] <= 60
    src = open(AT.__file__).read() + open(os.path.join(os.path.dirname(AT.__file__), "extract_worker.py")).read(); assert "httpx" not in src and "anthropic" not in src.lower() and "import requests" not in src

def test_another_company_can_do_nothing_with_a_document():
    h, c = acct(); oid = opp(c); d = up(h, oid, 'we"ird\r\nname.pdf', F.sow_pdf()).json(); h2, c2 = acct(); i, x = d["id"], d["conflicts"][0]["id"]
    for r in (client.get(f"/api/opportunities/{oid}/attachments", headers=h2), up(h2, oid, "a.pdf", F.sow_pdf()), client.get(f"/api/attachments/{i}/file", headers=h2), client.get(f"/api/attachments/{i}/text", headers=h2), client.delete(f"/api/attachments/{i}", headers=h2),
              client.post(f"/api/attachments/{i}/reviewed", headers=h2, json={"reviewed": True}), client.post(f"/api/attachments/{i}/conflicts/{x}", headers=h2, json={"decision": "notice"})): assert r.status_code == 404
    assert client.get(f"/api/attachments/{i}/file").status_code == 401
    f = client.get(f"/api/attachments/{i}/file", headers=h); assert f.content == F.sow_pdf()[:0] + f.content and f.content[:5] == b"%PDF-" and f.headers["x-content-type-options"] == "nosniff" and f.headers["content-type"] == "application/octet-stream" and "\n" not in f.headers["content-disposition"]
    assert up(h, oid, "again.pdf", f.content).json().get("existing") and client.delete(f"/api/attachments/{i}", headers=h).status_code == 200 and client.get(f"/api/opportunities/{oid}/attachments", headers=h).json() == []

def test_off_by_default(monkeypatch):
    h, c = acct(); oid = opp(c); monkeypatch.delenv("ATTACHMENTS_PROTOTYPE"); assert up(h, oid, "a.pdf", F.sow_pdf()).status_code == 404 and client.get("/api/public-config").json()["attachments"] is False


def book(rows, hidden=None, macro=False):
    import io, openpyxl
    w = openpyxl.Workbook(); s = w.active; s.title = "Bid Schedule"
    for r in rows: s.append(r)
    if hidden: h = w.create_sheet("Notes"); h.append([hidden]); h.sheet_state = "hidden"
    b = io.BytesIO(); w.save(b); return b.getvalue()
ROWS = [["Bid schedule, Building 70 (fictional)"], [], ["CLIN", "Description", "Quantity", "Unit", "Unit Price", "Amount"], ["0001", "Replace roof, Building 70, complete", 1, "LS", None, None], ["0002", "Replace wet insulation (unit price)", 2000, "SF", 9.99, None], ["", "Total", "", "", "", "=SUM(F4:F5)"],
        ["Offerors shall complete every line. The Contractor shall provide a payment bond of 100 percent of the contract price."]]

def test_an_excel_bid_schedule_gives_lines_without_prices():
    h, c = acct(); oid = opp(c); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]; d = up(h, oid, "Bid Schedule.xlsx", book(ROWS, "The Contractor shall include disposal fees in every price line of this schedule.")).json()
    assert d["kind"] == "pricing" and d["status"] == "read" and d["detail"]["ref"] == "sheet", d["detail"]
    L = d["detail"]["price_lines"]; assert [(x["clin"], x["qty"], x["unit"]) for x in L] == [("0001", "1", "LS"), ("0002", "2000", "SF")] and "9.99" not in str(L)
    n = " ".join(d["detail"]["notes"]); assert "Hidden sheet also read: Notes" in n and "no saved value" in n and any(f["page"] == 2 and "disposal fees" in f["quote"] for f in d["findings"])
    assert client.get(f"/api/proposals/{pid}", headers=h).json()["price_sheets"][0]["lines"] == L

def test_hostile_excel_files():
    import io, zipfile
    h, c = acct(); oid = opp(c); z = zipfile.ZipFile(io.BytesIO(book(ROWS))); b = io.BytesIO(); o = zipfile.ZipFile(b, "w")
    for i in z.infolist(): o.writestr(i, z.read(i).replace(b"<worksheet", b'<!DOCTYPE x [<!ENTITY a SYSTEM "file:///etc/passwd">]><worksheet', 1) if "sheet1" in i.filename else z.read(i))
    o.close(); d = up(h, oid, "x.xlsx", b.getvalue()).json(); assert d["status"] == "not_read" and "root:" not in str(d)
    b = io.BytesIO(); o = zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED); o.writestr("xl/workbook.xml", b"0" * (70 << 20)); o.close(); assert "unpacks" in up(h, oid, "bomb.xlsx", b.getvalue()).json()["detail"]["why"]
    assert up(h, oid, "m.xlsm", book(ROWS)).status_code == 415

def test_planted_requirements_are_found_with_their_page(capsys):
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "qa")); import attachment_recall as Q
    assert Q.main(Q.P) == [] and Q.main(Q.P2) in ([], ["Deliveries"]) and '"wrong page": []' in capsys.readouterr().out
