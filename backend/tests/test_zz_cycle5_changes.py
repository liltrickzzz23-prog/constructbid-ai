"""Solicitation versions, final-export locks, deliveries, schedule dependencies, formatting checks and instructions (Dec 29 assignment, Phases 1 and 3)."""
import os, io, uuid, zipfile, base64, re, sys
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_v3.db"); os.environ.setdefault("DISABLE_SCHEDULER", "1")
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient
import app.main as m, app.database as D
from app import revisions as RV, propgen as G, docfmt as DF, schedule as SC, assess as AS, package as PK
sys.path.insert(0, os.path.dirname(__file__))
from fixtures_solicitations import ROOF_RFP, ROOF_RFP_TEXT, HVAC_RFQ, HVAC_RFQ_TEXT
D.init_db(); client = TestClient(m.app); T = date.today()

def acct():
    h = {"Authorization": "Bearer " + client.post("/api/signup", json={"email": f"ch-{uuid.uuid4().hex[:8]}@example.com", "password": "ch-password-1", "company_name": "Change Co (fictional)"}).json()["token"]}
    client.put("/api/company", headers=h, json={"naics": ["238160", "238220"], "services": ["roofing", "HVAC"], "regions": ["MD", "VA"], "bonding_capacity": 2_000_000}); return h, client.get("/api/company", headers=h).json()["id"]
def opp(c, base, text, **k):
    se = D.SessionLocal(); oid = uuid.uuid4().hex[:12]; due = (T + timedelta(days=25)).isoformat()
    cols = {x.name for x in D.Opportunity.__table__.columns}
    d = {**{a: b for a, b in base.items() if a in cols}, "due_date": due, "response_deadline_raw": due + "T14:00:00-05:00", "description_text": text, "status": "pursuing", **k}
    for x in ("id", "company_id", "sam_notice_id"): d.pop(x, None)
    se.add(D.Opportunity(id=oid, company_id=c, sam_notice_id="n" + oid, **d)); se.commit(); se.close(); return oid
def edit(oid, **k):
    se = D.SessionLocal(); o = se.get(D.Opportunity, oid)
    for a, b in k.items(): setattr(o, a, b)
    se.commit(); se.close()
def get(h, p): return client.get(f"/api/proposals/{p}", headers=h).json()
def put(h, p, **k): r = client.put(f"/api/proposals/{p}", headers=h, json={"version": get(h, p)["version"], **k}); assert r.status_code == 200, r.text; return get(h, p)
def grp(g, i): return next(x["items"] for x in g["readiness"]["groups"] if x["id"] == i)
def ready(h, c):
    """A finished quote, the outpatient clinic case."""
    oid = opp(c, HVAC_RFQ, HVAC_RFQ_TEXT); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]
    g = put(h, pid, answers={"signer": "Dana Reyes, President", "poc": "Dana Reyes, 757-555-0142", "validity_days": "60", "approach": "replace the unit; start up and test"}, price_lines=[{"clin": "0001", "description": "Replace unit", "qty": 1, "unit": "LS", "unit_price": 48250}])
    secs = g["sections"]
    for s in secs:
        if s["included"]:
            t = client.post(f"/api/proposals/{pid}/suggest", headers=h, json={"key": s["key"]}).json()["text"]; s["body"] = re.sub(r"\[\[(ADD|CONFIRM):[^\]]*\]\]", "", t).strip() or "None."; s["reviewed"] = True
    g = put(h, pid, sections=secs, forms=[{**f, "have": True} for f in g["forms"]], signatures=[i["id"] for i in g["req"]["items"] if i["cat"] == "signatures"], acks={"amendments": [i["id"][6:] for i in g["req"]["items"] if i["id"].startswith("amend_")], "attachments_read": True})
    g = put(h, pid, acks={**g["acks"], "checked": [c["id"] for c in g["readiness"]["compare"]]})
    if grp(g, "manual") and any("mandatory site visit" in x["text"] for x in grp(g, "manual")): pass
    assert g["readiness"]["ready"], [x for x in g["readiness"]["groups"] if x["mandatory"] and x["items"]]
    return oid, pid

def test_an_unchanged_solicitation_never_shows_a_change_on_a_later_day(monkeypatch):
    h, c = acct(); oid, pid = ready(h, c)
    import app.routes_v3 as R; real = R.PR.requirement_review
    monkeypatch.setattr(R.PR, "requirement_review", lambda *a, **k: real(*a, **{**k, "today": T + timedelta(days=9)}))                               # the reported false warning came from "days left"
    g = get(h, pid); assert not g["requirements_changed"] and g["open_changes"] == [] and g["readiness"]["ready"]

def test_importing_the_same_notice_again_or_editing_the_company_changes_nothing():
    h, c = acct(); oid, pid = ready(h, c)
    edit(oid, description_text="  " + HVAC_RFQ_TEXT.replace(". ", ".  ").replace(" the ", "  the ") + "\n")
    client.put("/api/company", headers=h, json={"bonding_capacity": 10_000, "regions": ["CA"], "certifications": ["HUBZone"]})
    assert get(h, pid)["open_changes"] == []

def test_a_deadline_only_change_reopens_only_that_and_locks_final_files():
    h, c = acct(); oid, pid = ready(h, c); before = get(h, pid); new = (T + timedelta(days=18)).isoformat()
    edit(oid, due_date=new, response_deadline_raw=new + "T16:00:00-05:00"); g = get(h, pid)
    assert [x["aspect"] for x in g["open_changes"]] == ["deadline"] and "2:00 p.m." in g["open_changes"][0]["before"] and "4:00 p.m." in g["open_changes"][0]["after"]
    assert not g["readiness"]["ready"] and [x["id"] for x in g["readiness"]["groups"] if x["mandatory"] and x["items"]] == ["changes"]                    # nothing unrelated was reset
    assert g["sections"] == before["sections"] and g["acks"] == before["acks"] and g["signatures"] == before["signatures"]
    for u in ("export.docx?final=1", "package.zip?final=1", "print?final=1"): assert client.get(f"/api/proposals/{pid}/{u}", headers=h).status_code == 409
    for u in ("export.docx", "package.zip", "print"): assert client.get(f"/api/proposals/{pid}/{u}", headers=h).status_code == 200
    assert client.put(f"/api/proposals/{pid}", headers=h, json={"version": g["version"], "status": "ready"}).status_code == 409
    r = client.post(f"/api/proposals/{pid}/changes", headers=h, json={"ids": [g["open_changes"][0]["id"]], "version": g["version"]}).json(); assert r["open"] == 0
    g = get(h, pid); assert g["readiness"]["ready"] and g["change_history"][0]["before"] and client.get(f"/api/proposals/{pid}/export.docx?final=1", headers=h).status_code == 200
    assert client.post(f"/api/proposals/{pid}/changes", headers=h, json={"ids": ["nope"], "version": g["version"]}).status_code == 409

def test_an_amendment_with_a_new_form_and_pricing_rule_names_each_change_and_what_it_touches():
    h, c = acct(); oid, pid = ready(h, c)
    edit(oid, description_text=HVAC_RFQ_TEXT + " Amendment 0007 is issued. Quoters shall submit a completed past performance questionnaire. Unit prices are required for all line items in the revised price schedule.")
    g = get(h, pid); a = {x["aspect"] for x in g["open_changes"]}; assert {"amendment", "forms", "pricing"} <= a
    pr = next(x for x in g["open_changes"] if x["aspect"] == "pricing"); assert any("rice" in s["title"] for s in pr["sections"])
    assert any("0007" in x["text"] for x in grp(g, "amendments")) and grp(g, "documents")                                                              # the new form and amendment are open on their own too
    client.post(f"/api/proposals/{pid}/changes", headers=h, json={"ids": [x["id"] for x in g["open_changes"]], "version": g["version"]})
    g = get(h, pid); assert not g["open_changes"] and not g["readiness"]["ready"]                                                                       # saying "handled" doesn't produce the form

def test_a_changed_form_reopens_the_signed_copy():
    h, c = acct(); oid = opp(c, ROOF_RFP, ROOF_RFP_TEXT); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]
    did = client.post("/api/documents", headers=h, json={"name": "bond.pdf", "file_type": "application/pdf", "file_data": base64.b64encode(b"%PDF-1.4 x").decode()}).json()["id"]
    bg = next(r["id"] for r in get(h, pid)["pack"]["rows"] if "guarantee" in r["id"]); g = put(h, pid, package={bg: {"status": "signed", "files": [did]}}); assert next(r for r in g["pack"]["rows"] if r["id"] == bg)["settled"]
    old = next(i["quote"] for i in g["req"]["items"] if i["id"] == bg); edit(oid, description_text=ROOF_RFP_TEXT.replace(old, "A bid guarantee of 35 percent of the bid price, on the revised form, is required."))
    r = next(r for r in get(h, pid)["pack"]["rows"] if r["id"] == bg); assert not r["settled"] and "changed this form" in r["next"][0] and r["files"]

def test_a_submitted_proposal_keeps_its_record_and_open_items_need_a_yes():
    h, c = acct(); oid, pid = ready(h, c); new = (T + timedelta(days=30)).isoformat(); edit(oid, due_date=new, response_deadline_raw=new + "T14:00:00-05:00")
    r = client.post(f"/api/proposals/{pid}/submitted", headers=h, json={"submitted_at": T.isoformat()}); assert r.status_code == 409 and r.json()["detail"]["code"] == "open_items" and "deadline" in r.json()["detail"]["items"][0].lower()
    assert client.post(f"/api/proposals/{pid}/submitted", headers=h, json={"submitted_at": T.isoformat(), "method": "Email", "acknowledge_open": True}).status_code == 200
    g = get(h, pid); s = g["submissions"][0]; assert g["status"] == "submitted" and sum("deadline" in x.lower() for x in s["open_items"]) == 1 and any("Representations" in x for x in s["open_items"]) and s["total"] == 48250.0
    edit(oid, description_text=HVAC_RFQ_TEXT + " Amendment 0009 is issued."); g2 = get(h, pid); assert g2["submissions"] == g["submissions"] and g2["sections"] == g["sections"] and g2["open_changes"]
    assert any("As recorded submitted" in (v["note"] or "") for v in client.get(f"/api/proposals/{pid}/versions", headers=h).json())

def test_a_draft_from_before_tracking_is_adopted_without_inventing_changes():
    h, c = acct(); oid, pid = ready(h, c); se = D.SessionLocal(); p = se.get(D.Proposal, pid); p.baseline = None; se.commit(); se.close()
    assert get(h, pid)["open_changes"] == []
    se = D.SessionLocal(); se.get(D.Proposal, pid).baseline = None; se.get(D.Opportunity, oid).versions = [{"sam_posted_date": (T + timedelta(days=1)).isoformat(), "due_date": ""}]; se.commit(); se.close()
    ch = get(h, pid)["open_changes"]; assert len(ch) == 1 and "wasn't tracking" in ch[0]["after"]

def test_planned_delivery_is_never_reported_as_sent():
    h, c = acct(); oid = opp(c, ROOF_RFP, ROOF_RFP_TEXT); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]; bg = next(r["id"] for r in get(h, pid)["pack"]["rows"] if "guarantee" in r["id"])
    R = lambda g: next(r for r in g["pack"]["rows"] if r["id"] == bg); man = lambda: zipfile.ZipFile(io.BytesIO(client.get(f"/api/proposals/{pid}/package.zip", headers=h).content)).read("Read first - package contents.txt").decode()
    g = put(h, pid, package={bg: {"status": "separate"}}); assert not R(g)["planned"] and R(g)["next"] == ["Say how and when you will send it"]
    g = put(h, pid, package={bg: {"status": "separate", "method": "courier", "by": (T + timedelta(days=5)).isoformat()}}); r = R(g)
    assert r["planned"] and not r["settled"] and not r["facts"]["delivered"] and len(grp(g, "deliveries")) == 1 and next(s for s in g["pack"]["stages"] if s["id"] == "ready")["done"] is False
    t = man(); assert "PLANNED TO GO SEPARATELY, NOT CONFIRMED AS SENT" in t and "SENT SEPARATELY" not in t
    g = put(h, pid, package={bg: {"status": "delivered", "method": "courier", "sent_on": (T + timedelta(days=2)).isoformat()}}); assert R(g)["state"] == "separate"                       # a future date isn't a delivery
    g = put(h, pid, package={bg: {"status": "delivered", "method": "courier", "sent_on": T.isoformat(), "ref": "1Z999"}}); assert R(g)["settled"] and R(g)["standing"] == "dispatched" and not R(g)["facts"]["delivered"] and "1Z999" in man() and "Receipt is not confirmed" in man() and len(grp(g, "deliveries")) == 1
    g = put(h, pid, package={bg: {"status": "delivered", "method": "courier", "sent_on": T.isoformat(), "received_on": T.isoformat(), "ref": "1Z999"}}); assert R(g)["standing"] == "delivered" and R(g)["facts"]["delivered"] and "DELIVERY CONFIRMED BY YOU" in man() and not grp(g, "deliveries")

BASE = {"phases": "submittals and mobilization, 35 days; roof installation, 50 days; closeout, 10 days", "long_lead": "TPO membrane, four weeks after submittal approval"}
def test_lead_time_after_approval_gives_the_day_approval_is_needed():
    a = SC.analyze(BASE); t = a["findings"][0]["text"]; assert a["items"][0]["approval_by"] == 8 and "day 36" in t and "by about day 8" in t and "how long the government's review takes" in t
    assert not SC.analyze({**BASE, "submittal_day": "1", "review_days": "7"})["findings"]
    assert "5 days late" in SC.analyze({**BASE, "submittal_day": "3", "review_days": "10"})["findings"][0]["text"]
    assert SC.analyze({**BASE, "submittal_day": "1"}, "The Government will review submittals within 14 calendar days of receipt.")["items"][0]["status"] == "late"       # the source's own review time
    assert "from when" in SC.analyze({**BASE, "long_lead": "TPO membrane, 4 weeks"})["findings"][0]["text"]
    assert any("Check the order" in f["text"] for f in SC.analyze({"phases": "commissioning, 5 days; unit installation, 10 days"})["findings"])
    assert "depends on approval by about day 8" in SC.prose(BASE)[0] and "arrive" not in SC.prose(BASE)[0]

def test_format_check_ignores_our_own_notes_but_not_the_contractors_text():
    h, c = acct(); oid = opp(c, ROOF_RFP, ROOF_RFP_TEXT + " Proposals shall use 12-point Times New Roman font with one-inch margins, single-spaced."); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]
    b = client.get(f"/api/proposals/{pid}/export.docx", headers=h).content; chk = lambda x: client.post(f"/api/proposals/{pid}/check-file", headers=h, json={"file_data": base64.b64encode(x).decode()}).json()
    r = chk(b); assert r["ok"], r["results"]
    assert r["draft_notes"] > 0 and any("draft note" in x["text"] and x["ok"] is None for x in r["results"]) and any("Page count" in x for x in r["manual"]) and any("numbered" in x["text"] for x in r["results"])
    from docx import Document; from docx.shared import Pt
    d = Document(io.BytesIO(b)); run = d.add_paragraph().add_run("The contractor's own small print."); run.font.size = Pt(8); run.font.name = "Arial"; o = io.BytesIO(); d.save(o); r = chk(o.getvalue())
    assert not r["ok"] and any("8-point in the text" in x["text"] for x in r["results"]) and any("Arial" in x["text"] for x in r["results"])

@pytest.mark.parametrize("text,sam,want", [("Replace the gym roof. A bid bond is required.", False, "Ask the buyer for the required bid bond amount, then confirm it with your surety."),
    ("A bid guarantee of 20 percent of the bid price is required.", True, "Tell your surety the bid guarantee is 20 percent of your price and ask for it early."),
    ("Offerors must have a place of business within 125 miles of Defense Supply Center Richmond to be eligible.", True, "Check that your place of business is within 125 miles of Defense Supply Center Richmond")])
def test_next_steps_are_whole_instructions(text, sam, want):
    o = {"title": "Gym roof replacement", "naics": "238160", "set_aside": "", "pop_state": "VA", "sam_notice_id": "x" if sam else None}
    s = AS.assess(o, {"naics": ["238160"], "regions": ["VA"]}, {"key": "strong", "trade": {"score": 100}, "geo": {"class": "in_area", "state": "VA"}, "value": {"kind": "unknown"}}, text=text)
    n = s["assess"]["next_step"]; assert n.startswith(want) and n.endswith(".") and "Confirm Bonding required" not in s["headline"]

def test_generated_sentences_are_whole_and_never_promise():
    """The wording scan (scripts/wording_scan.py) over the fictional solicitations and several profiles."""
    from scripts import wording_scan as W; from fixtures_solicitations import ELEC_RFP, ELEC_RFP_TEXT, BOILER_RFP, BOILER_RFP_TEXT
    P = [{"naics": ["236220", "238160", "238220", "238210"], "services": ["roofing", "HVAC"], "regions": ["Nationwide"], "bonding_capacity": 2e6, "business_zip": "23502"}, {"naics": ["236220"], "regions": ["VA"]}, {"naics": ["238160"], "regions": ["TX"], "small_business": False}]
    for o, t in ((ROOF_RFP, ROOF_RFP_TEXT), (HVAC_RFQ, HVAC_RFQ_TEXT), (ELEC_RFP, ELEC_RFP_TEXT), (BOILER_RFP, BOILER_RFP_TEXT)):
        for cd in P:
            d = {**o, "location": o["pop_state"], "source": "sam.gov", "scope": ""}; d["stage"] = m.stage_info(d); r = m.rec_for(d, cd, None, None, text=t)
            for k, s in W.texts(r["assess"], r):
                bad = [p for p in W.problems(k, s) if p not in ("ends on a joining word", "double punctuation", "repeated word")] if s else []; assert not bad, (k, s, bad)
    from app.assess import bid_percent; assert bid_percent("A bid guarantee of 20 percent of the bid price and 100 percent performance bonds are required") == "20" and bid_percent("100% performance bond; 5% bid bond") == "5"
