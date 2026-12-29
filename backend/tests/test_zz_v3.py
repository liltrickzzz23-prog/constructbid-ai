"""Proposals, past performance, field reports and notifications: workflow, persistence, isolation, no invented facts."""
import os, io, uuid, json
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_v3.db")
os.environ.setdefault("DISABLE_SCHEDULER", "1")
from datetime import date, timedelta, datetime
from fastapi.testclient import TestClient
import app.main as m
import app.database as D
from app.database import init_db
init_db()
client = TestClient(m.app)
T = date.today()
DSCR = ("This acquisition is set-aside for 100% small businesses. The North American Industry Classification System (NAICS) Code is 238150 (Roofing Contractors). "
        "For an offer to be considered for award, the contractor must own, possess, or otherwise control a bona fide place of business from which mobilization occurs "
        "within 120 miles of DSCR. Offerors shall complete the SF 1449. Quotes must be submitted by email to justin.1.jones@dla.mil. "
        "Partial proposals will not be accepted. Past performance will be considered a part of Technical Acceptability. Amendment 0001: extends the due date.")


def _acct(name="Atlantic Test Co", **profile):
    email = f"v3-{uuid.uuid4().hex[:8]}@example.com"
    tok = client.post("/api/signup", json={"email": email, "password": "v3-password-1", "company_name": name}).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    client.put("/api/company", headers=h, json={"naics": ["238160", "238220"], "services": ["roofing", "HVAC"], "regions": ["VA", "MD", "DC"], "bonding_capacity": 2_000_000, **profile})
    return h


def _opp(h, title="DSCR Building 70 Roof Replacement", text=DSCR, due_days=10):
    o = client.post("/api/opportunities", headers=h, json={"title": title, "agency": "DLA", "naics": "238160", "location": "VA",
                    "due_date": (T + timedelta(days=due_days)).isoformat(), "value": 0, "set_aside": "Small Business", "scope": "roof"}).json()
    se = D.SessionLocal(); row = se.get(D.Opportunity, o["id"]); row.description_text = text; row.sam_sol_number = "SP470327Q0006"; se.commit(); se.close()
    return o["id"]


def test_proposal_workflow_end_to_end():
    h = _acct(uei="ABCDEFGHJK12")
    oid = _opp(h)
    client.put(f"/api/opportunities/{oid}", headers=h, json={"status": "pursuing"})
    pp = client.post("/api/past-performance", headers=h, json={"project_name": "Fort Lee Bldg 12 roof", "customer": "USACE Norfolk", "location": "Fort Lee, VA",
                     "contract_value": 640000, "start_date": "2024-03", "end_date": "2024-09", "scope": "Replace 40,000 sq ft TPO roof",
                     "work_performed": "Self-performed tear-off and TPO install", "outcome": "Completed on schedule"}).json()
    assert pp["id"] and client.get("/api/past-performance", headers=h).json()[0]["project_name"] == "Fort Lee Bldg 12 roof"
    p = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()
    again = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()
    assert again["id"] == p["id"] and again.get("existing")                        # one proposal per opportunity
    g = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    rv = g["requirements"]
    assert rv["deadline"]["date"] and any("SF 1449" in f["name"] for f in rv["forms"]) and rv["amendments"][0]["number"] == "0001"
    assert rv["submission"][0]["text"] == "By email to justin.1.jones@dla.mil" and rv["disqualifiers"]
    keys = [s["key"] for s in g["sections"]]
    assert "past_performance" in keys and "pricing" in keys
    pr = next(s for s in g["sections"] if s["key"] == "past_performance"); assert pr["required"]   # the notice evaluates past performance
    assert g["kind"] == "quote" and keys[:2] == ["quote_letter", "pricing"]                        # a request for quotes gets a short response
    assert "technical" not in keys and "subcontracting" not in keys and "staffing" not in keys
    # suggested wording: only confirmed facts, everything else a marker
    sg = client.post(f"/api/proposals/{p['id']}/suggest", headers=h, json={"key": "overview"}).json()
    assert "certified" not in sg["text"].lower() and "certification" not in sg["text"].lower() and "$2 million" in sg["text"] and sg["source"] == "deterministic"
    cover = client.post(f"/api/proposals/{p['id']}/suggest", headers=h, json={"key": "quote_letter"}).json()["text"]
    assert "UEI ABCDEFGHJK12" in cover and "amendment 0001" in cover and "[[CONFIRM:" in cover and "[[ADD: name and title of the person authorized to sign]]" in cover
    ins = client.post(f"/api/proposals/{p['id']}/insert", headers=h, json={"kind": "past_performance", "id": pp["id"]}).json()
    assert "USACE Norfolk" in ins["text"] and "$640,000" in ins["text"] and "[[ADD: reference" in ins["text"]
    secs = g["sections"]
    for s in secs:
        if s["key"] == "quote_letter": s["body"] = cover; s["suggested_hash"] = client.post(f"/api/proposals/{p['id']}/suggest", headers=h, json={"key": "quote_letter"}).json()["suggested_hash"]
        if s["key"] == "past_performance": s["body"] = "1. " + ins["text"]; s["included"] = True
        if s["key"] == "capability": s["body"] = "We are a certified 8(a) firm with 25 years of experience and zero lost-time incidents."
    r = client.put(f"/api/proposals/{p['id']}", headers=h, json={"version": g["version"], "sections": secs, "picks": {"past_performance": [pp["id"]]}}).json()
    assert r["ok"] and r["version"] == g["version"] + 1
    stale = client.put(f"/api/proposals/{p['id']}", headers=h, json={"version": g["version"], "title": "x"})
    assert stale.status_code == 409                                                  # never overwrites a newer save
    g2 = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    assert next(s for s in g2["sections"] if s["key"] == "quote_letter")["status"] == "suggested"
    texts = [i["text"] for i in g2["review"]["issues"]]
    assert any("8(a)" in t and "doesn't list it" in t for t in texts)                # unsupported certification claim
    assert any("years of experience" in t for t in texts) and any("a safety record" in t for t in texts)
    assert any("still the suggested wording" in t for t in texts) and any("Amendment 0001" in t for t in texts)
    assert any("SF 1449" in t and "signature" in t for t in texts) and "does not check compliance" in g2["review"]["disclaimer"]
    # versions and restore
    vs = client.get(f"/api/proposals/{p['id']}/versions", headers=h).json(); assert len(vs) == 1
    rs = client.post(f"/api/proposals/{p['id']}/restore", headers=h, json={"version_id": vs[0]["id"], "version": g2["version"]}).json(); assert rs["ok"]
    g3 = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    assert not any((s.get("body") or "").strip() for s in g3["sections"])            # back to the empty first version
    assert len(client.get(f"/api/proposals/{p['id']}/versions", headers=h).json()) == 2   # the restored-over text was kept too
    # export: open the Word file and inspect it
    client.put(f"/api/proposals/{p['id']}", headers=h, json={"version": g3["version"], "sections": secs})
    resp = client.get(f"/api/proposals/{p['id']}/export.docx", headers=h)
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("application/vnd.openxmlformats")
    from docx import Document
    doc = Document(io.BytesIO(resp.content))
    heads = [p_.text for p_ in doc.paragraphs if p_.style.name.startswith("Heading 1")]
    assert "Price" in heads and "Relevant past performance" in heads and "Quotation letter" not in heads   # the letter has no heading
    assert any("WORKING DRAFT" in r_.text for r_ in doc.sections[0].footer.paragraphs[0].runs)               # an incomplete export says so
    assert client.get(f"/api/proposals/{p['id']}/export.docx?final=1", headers=h).status_code == 409         # no final export while items remain
    assert any(p_.style.name == "List Bullet" and "Customer: USACE Norfolk" in p_.text for p_ in doc.paragraphs)
    marked = [r_ for p_ in doc.paragraphs for r_ in p_.runs if r_.text.startswith("[[")]
    assert marked and all(r_.font.highlight_color is not None for r_ in marked)       # unresolved items stay visible
    assert "SP470327Q0006" in doc.sections[0].header.paragraphs[0].text
    html = client.get(f"/api/proposals/{p['id']}/print", headers=h).text
    assert "<mark>[[" in html and "WORKING DRAFT" in html
    # record the external submission
    bad = client.post(f"/api/proposals/{p['id']}/submitted", headers=h, json={"submitted_at": (T + timedelta(days=2)).isoformat()})
    assert bad.status_code == 400
    ok = client.post(f"/api/proposals/{p['id']}/submitted", headers=h, json={"submitted_at": T.isoformat(), "method": "Email", "ref": "Sent to CO", "acknowledge_open": True}).json()
    assert ok["opportunity_status"] == "submitted"
    assert next(o for o in client.get("/api/opportunities", headers=h).json() if o["id"] == oid)["status"] == "submitted"


def test_proposal_and_library_isolation():
    a, b = _acct("Company A"), _acct("Company B")
    oid = _opp(a)
    p = client.post("/api/proposals", headers=a, json={"opportunity_id": oid}).json()
    pp = client.post("/api/past-performance", headers=a, json={"project_name": "Secret job"}).json()
    assert client.get(f"/api/proposals/{p['id']}", headers=b).status_code == 404
    assert client.get(f"/api/proposals/{p['id']}/export.docx", headers=b).status_code == 404
    assert client.post("/api/proposals", headers=b, json={"opportunity_id": oid}).status_code == 404
    assert client.put(f"/api/past-performance/{pp['id']}", headers=b, json={"project_name": "x"}).status_code == 404
    assert client.get("/api/past-performance", headers=b).json() == []
    pb = client.post("/api/proposals", headers=b, json={"opportunity_id": _opp(b)}).json()
    assert client.post(f"/api/proposals/{pb['id']}/insert", headers=b, json={"kind": "past_performance", "id": pp["id"]}).status_code == 404
    assert client.get("/api/proposals", headers=b).json()[0]["id"] == pb["id"] and len(client.get("/api/proposals", headers=b).json()) == 1


def test_field_reports_keep_notes_and_never_invent_safety():
    h = _acct()
    pr = client.post("/api/field-projects", headers=h, json={"name": "Bldg 4 HVAC replacement", "location": "Fort Belvoir, VA"}).json()
    notes = "Crew of 6 on site 7 to 3:30. Removed old air handler. Crane delayed 2 hours by wind. Tomorrow set the new unit."
    r = client.post("/api/field-reports", headers=h, json={"project_id": pr["id"], "report_date": T.isoformat(), "notes": notes}).json()
    s = {x["key"]: x for x in r["sections"]}
    assert r["notes"] == notes and r["status"] == "draft" and r["project_name"] == "Bldg 4 HVAC replacement"
    assert "Silence is not a statement" in s["safety"]["text"] and not s["safety"]["from_notes"]
    assert "Crane delayed 2 hours by wind." in s["issues"]["text"] and "Tomorrow set the new unit." in s["tomorrow"]["text"]
    joined = " ".join(x["text"] for x in r["sections"])
    for n in ("6", "7", "3:30", "2"): assert n in notes
    assert all(w in notes or "Not reported" in w for w in [x["text"] for x in r["sections"] if x["from_notes"]])
    inj = client.post("/api/field-reports", headers=h, json={"project_name": "Roof job", "report_date": T.isoformat(), "notes": "Laborer cut his hand, first aid given. Finished flashing."}).json()
    assert "cut his hand" in {x["key"]: x for x in inj["sections"]}["safety"]["text"]
    # edit, revise, finalize, search, export
    secs = r["sections"]; secs[0]["text"] = "Removed old air handler from the roof."
    e = client.put(f"/api/field-reports/{r['id']}", headers=h, json={"sections": secs, "updated_at": r["updated_at"]}).json()
    assert e["revisions"] == 1 and e["notes"] == notes
    assert client.put(f"/api/field-reports/{r['id']}", headers=h, json={"sections": secs, "updated_at": r["updated_at"]}).status_code == 409
    f = client.put(f"/api/field-reports/{r['id']}", headers=h, json={"status": "final", "updated_at": e["updated_at"]}).json(); assert f["status"] == "final"
    assert [x["id"] for x in client.get("/api/field-reports?q=crane", headers=h).json()] == [r["id"]]
    assert client.get(f"/api/field-reports?project={pr['id']}", headers=h).json()[0]["id"] == r["id"]
    tpl = client.post("/api/field-reports", headers=h, json={"project_name": "Blank", "report_date": T.isoformat(), "mode": "template"}).json()
    assert all(x["text"] == "" for x in tpl["sections"])
    assert client.post("/api/field-reports", headers=h, json={"project_name": "X", "report_date": (T + timedelta(days=1)).isoformat(), "notes": "a"}).status_code == 400
    from docx import Document
    d = Document(io.BytesIO(client.get(f"/api/field-reports/{r['id']}/export.docx", headers=h).content))
    txt = "\n".join(p.text for p in d.paragraphs)
    assert "Original notes" in txt and "Crew of 6 on site 7 to 3:30." in txt and "Status: Final" in txt
    other = _acct("Other Co")
    assert client.get(f"/api/field-reports/{r['id']}", headers=other).status_code == 404 and client.get("/api/field-reports", headers=other).json() == []


def test_notifications_no_backlog_dedupe_changes_and_suppressed_delivery():
    h = _acct(notify_email="owner@example.com")
    oid = _opp(h, due_days=6)
    cid = client.get("/api/company", headers=h).json()["id"]
    client.put(f"/api/opportunities/{oid}", headers=h, json={"status": "pursuing"})
    first = client.get("/api/notifications?refresh=true", headers=h).json()
    assert [x["kind"] for x in first["items"] if not x["read"]] == ["deadline"]          # first scan: current reminder in the app only
    assert first["items"][0]["delivery"] == "skipped" and not any(x["kind"] in ("deadline_moved", "amendment", "changed") for x in first["items"])
    se = D.SessionLocal(); st = se.get(D.CompanySetting, cid); raw = dict(st.notify_prefs); raw["last_scan_at"] = "2000-01-01T00:00:00"; raw["initialized"] = True
    st.notify_prefs = raw; se.query(D.Notification).filter(D.Notification.company_id == cid).delete(); se.commit(); se.close()
    n = client.get("/api/notifications?refresh=true", headers=h).json()
    kinds = [x["kind"] for x in n["items"]]
    assert kinds.count("deadline") == 1 and "7 days" not in n["items"][0]["title"]           # one reminder: the tightest threshold (7) crossed
    assert all(x["delivery"] == "suppressed" for x in n["items"]) and n["items"][0]["delivery_note"] == "suppressed_off"   # email is off: never sent
    again = client.get("/api/notifications?refresh=true", headers=h).json()
    assert [x["kind"] for x in again["items"]].count("deadline") == 1                          # no duplicate
    # the deadline moves earlier: a change alert and a fresh reminder for the new date
    se = D.SessionLocal(); o = se.get(D.Opportunity, oid); o.due_date = (T + timedelta(days=2)).isoformat(); se.commit(); se.close()
    k2 = [x["kind"] for x in client.get("/api/notifications?refresh=true", headers=h).json()["items"]]
    assert k2.count("deadline_moved") == 1 and k2.count("deadline") == 2
    moved = next(x for x in client.get("/api/notifications", headers=h).json()["items"] if x["kind"] == "deadline_moved")
    assert "moved earlier" in moved["title"] and "less time" in moved["body"]
    # rendered email links to the opportunity
    em = client.get(f"/api/notifications/{moved['id']}/email", headers=h).json()
    assert f"opp={oid}" in em["url"] and "Open this opportunity" in em["html"] and em["delivery"] == "suppressed"
    # passed work gets nothing
    oid2 = _opp(h, title="Other roof", due_days=1)
    client.put(f"/api/opportunities/{oid2}", headers=h, json={"status": "passed"})
    client.get("/api/notifications?refresh=true", headers=h)
    assert not [x for x in client.get("/api/notifications", headers=h).json()["items"] if x["opportunity_id"] == oid2]
    # preferences: turning deadline reminders off stops new ones; mark read
    assert client.put("/api/notification-prefs", headers=h, json={"deadline": False, "deadline_days": [14, 1, 5]}).json()["prefs"]["deadline_days"] == [14, 1]
    r = client.post("/api/notifications/read", headers=h, json={"all": True}).json(); assert r["marked"] >= 1
    assert client.get("/api/notifications", headers=h).json()["unread"] == 0


def test_capture_mode_records_rendered_email(monkeypatch):
    monkeypatch.setenv("NOTIFY_CAPTURE", "1")
    h = _acct(notify_email="cap@example.com")
    oid = _opp(h, due_days=1)
    cid = client.get("/api/company", headers=h).json()["id"]
    client.put("/api/saved", headers=h, json={"ids": [oid]})                    # saved (not pursued) work is tracked too
    client.get("/api/notifications?refresh=true", headers=h)
    se = D.SessionLocal(); st = se.get(D.CompanySetting, cid); raw = dict(st.notify_prefs); raw["last_scan_at"] = "2000-01-01T00:00:00"
    st.notify_prefs = raw; se.query(D.Notification).filter(D.Notification.company_id == cid).delete(); se.commit(); se.close()
    items = client.get("/api/notifications?refresh=true", headers=h).json()["items"]
    d = next(x for x in items if x["kind"] == "deadline")
    assert d["delivery"] == "captured" and "ca***@example.com" in d["delivery_note"] and "tomorrow" in d["title"]


import pytest
@pytest.fixture(autouse=True)
def _no_background_match(monkeypatch):
    monkeypatch.setenv("SKIP_BACKGROUND_MATCH", "1")


def test_csv_import_is_safe_and_attributed_and_export_escapes():
    h = _acct()
    csv_text = "Title,Agency,Due date,Solicitation\n=HYPERLINK(\"http://x\"),@SUM(A1),2027-03-01,-cmd|calc\nRoof repair Bldg 9,City of Norfolk,2027-03-05,NR-1\n"
    r = client.post("/api/opportunities/import", headers=h, json={"csv": csv_text, "filename": "norfolk-bids.csv"}).json()
    assert r["added"] == 2
    rows = client.get("/api/opportunities", headers=h).json()
    t = next(o for o in rows if "HYPERLINK" in o["title"])
    assert not t["title"].startswith("=") and not t["agency"].startswith("@") and t["source"] == "csv:norfolk-bids.csv"
    se = D.SessionLocal(); o = se.get(D.Opportunity, t["id"]); o.title = "=1+1"; se.commit(); se.close()
    out = client.get("/api/export/opportunities.csv", headers=h).text
    assert "'=1+1" in out


def test_account_export_and_deletion_request_delete_nothing():
    h = _acct("Export Co")
    client.post("/api/past-performance", headers=h, json={"project_name": "Job A"})
    ex = client.get("/api/account/export", headers=h)
    data = json.loads(ex.content)
    assert data["company"]["name"] == "Export Co" and "sam_api_key" not in data["company"] and data["past_performance"][0]["project_name"] == "Job A"
    assert client.post("/api/account/deletion-request", headers=h, json={"confirm": "nope"}).status_code == 400
    ok = client.post("/api/account/deletion-request", headers=h, json={"confirm": "DELETE", "reason": "testing"}).json()
    assert ok["ok"] and client.get("/api/past-performance", headers=h).json()          # nothing deleted
    se = D.SessionLocal(); assert se.query(D.AdminAlert).filter(D.AdminAlert.kind == "account_deletion_request").count() >= 1; se.close()


def test_agency_name_keeps_acronyms():
    from app.proposal import agency_name
    assert agency_name("DEPT OF DEFENSE.DEFENSE LOGISTICS AGENCY.DLA") == "Defense Logistics Agency (DLA)"
    assert agency_name("VETERANS AFFAIRS, DEPARTMENT OF") == "Department of Veterans Affairs"
    assert agency_name("DEPT OF DEFENSE.DEPT OF THE AIR FORCE.AIR COMBAT COMMAND.FA4800  633 CONS PKP") == "Air Combat Command, Department of the Air Force"
    assert agency_name("DEPT OF DEFENSE.DEPT OF THE ARMY.W2SD ENDIST BALTIMORE") == "U.S. Army Corps of Engineers, Baltimore District" and agency_name("DEPT OF DEFENSE.DEPT OF THE ARMY.W6QK ACC-APG") == "Department of the Army"
    assert agency_name("AGRICULTURE, DEPARTMENT OF.FOREST SERVICE.USDA-FS, CSA EAST 6") == "Forest Service, Department of Agriculture"
    assert agency_name("") == ""
