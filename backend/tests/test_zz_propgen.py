"""Proposal preparation (Dec 26): solicitation-specific requirements, response shape, guided drafting from the
contractor's answers, claim checks on simulated AI output, readiness and the draft/final export rule."""
import os, io, uuid, sys
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_v3.db")
os.environ.setdefault("DISABLE_SCHEDULER", "1")
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient
import app.main as m
import app.database as D
from app import propgen as G
sys.path.insert(0, os.path.dirname(__file__))
from fixtures_solicitations import ROOF_RFP, ROOF_RFP_TEXT, HVAC_RFQ, HVAC_RFQ_TEXT
D.init_db()
client = TestClient(m.app)
T = date.today()


@pytest.fixture(autouse=True)
def _no_bg(monkeypatch):
    monkeypatch.setenv("SKIP_BACKGROUND_MATCH", "1")


def _acct(**profile):
    tok = client.post("/api/signup", json={"email": f"pg-{uuid.uuid4().hex[:8]}@example.com", "password": "pg-password-1", "company_name": "Atlantic Mechanical & Construction (fictional)"}).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    client.put("/api/company", headers=h, json={"naics": ["236220", "238220", "238160"], "services": ["HVAC", "commercial renovation", "roofing"],
                                                "regions": ["VA", "MD", "DC"], "bonding_capacity": 2_000_000, "uei": "ATLM12345678", **profile})
    return h


def _opp(h, o, text, due_days=20):
    r = client.post("/api/opportunities", headers=h, json={"title": o["title"], "agency": o["agency"], "naics": o["naics"], "location": o["pop_state"],
                    "due_date": (T + timedelta(days=due_days)).isoformat(), "value": 0, "set_aside": o["set_aside"], "scope": "x"}).json()
    se = D.SessionLocal(); row = se.get(D.Opportunity, r["id"])
    row.description_text = text; row.sam_sol_number = o["sam_sol_number"]; row.sam_type = o["sam_type"]
    row.response_deadline_raw = (T + timedelta(days=due_days)).isoformat() + "T14:00:00-05:00"; se.commit(); se.close()
    client.put(f"/api/opportunities/{r['id']}", headers=h, json={"status": "pursuing"})
    return r["id"]


def test_requirements_are_specific_and_sourced():
    r = G.requirement_items(ROOF_RFP, {}, None, ROOF_RFP_TEXT, today=date(2027, 2, 1))
    by = {}
    for i in r["items"]: by.setdefault(i["cat"], []).append(i)
    assert r["kind"]["kind"] == "proposal"
    assert by["deadline"][0]["text"].endswith("2:00 PM Eastern time.")
    assert by["site_visit"][0]["level"] == "recommended"                         # "not mandatory" is not read as mandatory
    assert {i["id"] for i in by["amendments"]} == {"amend_0001", "amend_0002"}
    assert any("SF 1442" in i["text"] for i in by["forms"]) and any("SF 1442" in i["text"] for i in by["signatures"])
    assert "three (3) similar projects" in by["past_performance"][0]["text"]
    assert "15 pages" in by["page_limits"][0]["quote"] and "Times New Roman" in by["formatting"][0]["quote"]
    assert any("wage determination" in i["text"] for i in by["pricing"])
    assert any(i["level"] == "attachment" for i in by["attachments"])
    assert all(i["quote"] or i["source"] in ("missing",) for i in r["items"] if i["level"] in ("required", "recommended"))   # every requirement shows its source
    q = G.requirement_items(HVAC_RFQ, {}, None, HVAC_RFQ_TEXT, today=date(2027, 2, 1))
    assert q["kind"]["kind"] == "quote"
    assert all(i["level"] in ("unknown", "attachment") for i in q["items"] if i["cat"] in ("page_limits", "site_visit"))   # unknown, not invented


def test_plan_fits_the_kind_of_response():
    quote = G.plan(G.requirement_items(HVAC_RFQ, {}, None, HVAC_RFQ_TEXT))
    assert [s["key"] for s in quote] == ["quote_letter", "pricing", "capability", "past_performance", "acknowledgments"]
    assert not next(s for s in quote if s["key"] == "past_performance")["included"]          # not asked for, so left out
    rfp = G.plan(G.requirement_items(ROOF_RFP, {}, None, ROOF_RFP_TEXT))
    keys = {s["key"]: s for s in rfp}
    assert keys["technical"]["required"] and keys["past_performance"]["required"] and keys["pricing"]["required"]
    assert not keys["staffing"]["included"] and not keys["staffing"]["required"]              # template sections never inflate the work
    bid = G.plan(G.requirement_items({"title": "x", "sam_type": "Solicitation"}, {}, None, "This is an Invitation for Bids. Sealed bids will be publicly opened."))
    assert [s["key"] for s in bid] == ["pricing", "acknowledgments", "cover"]


def test_drafting_uses_answers_and_invents_nothing():
    cd = {"name": "Atlantic (fictional)", "services": ["roofing"], "regions": ["MD"], "bonding_capacity": 2e6, "certifications": []}
    req = G.requirement_items(ROOF_RFP, cd, None, ROOF_RFP_TEXT)
    A = {"approach": "tear off existing BUR to deck w/ daily dry-in; replace wet insul. per infrared survey; install 60-mil TPO", "duration": "95"}
    tech, _ = G.draft("technical", "Technical approach", req, cd, A, {})
    assert "1. Tear off the existing built-up roof to the deck with daily dry-in." in tech and "60-mil TPO" in tech
    und, _ = G.draft("understanding", "Understanding", req, cd, {}, {}, {"sol_number": "W912DR27R9001"})
    assert "structural deck" in und and "120 calendar days" in und                          # the documented scope and conditions, quoted
    for k in ("overview", "technical", "staffing", "safety", "schedule", "quality", "cover"):
        txt, _ = G.draft(k, k, req, cd, A, {})
        flags = [f for f in G.claim_check(txt, cd, "", A, {}, ROOF_RFP_TEXT) if not f["supported"] and f["kind"] not in ("acknowledgment",)]
        assert not flags, (k, flags)                                                         # nothing unsupported in our own drafts
    ov, _ = G.draft("overview", "Overview", req, cd, {}, {})
    assert "years" not in ov.split("[[")[0].lower() or "[[ADD" in ov                       # no years, employees or certifications unless entered
    assert "certif" not in ov.lower()


def test_simulated_ai_inventions_are_caught_and_marked():
    cd = {"name": "Atlantic", "certifications": []}
    ai = ("Atlantic is a certified HUBZone small business with 25 years of experience. We have successfully completed more than 40 similar projects for the Department of Defense. "
          "Our safety record is perfect, with an EMR of 0.68 and zero lost-time incidents. We guarantee completion within 45 days and provide a 20-year warranty on all work.")
    flags = G.claim_check(ai, cd, "", {"duration": "95"}, {}, ROOF_RFP_TEXT)
    kinds = {f["kind"] for f in flags if not f["supported"]}
    assert {"certification", "years", "past_performance", "safety_stats", "schedule", "technical_commitment"} <= kinds
    marked = G.mark_unsupported(ai, flags)
    assert marked.count("[[CONFIRM:") == 4 and "HUBZone" in marked                         # every claim sentence wrapped, nothing deleted


def test_ai_assist_simulated_end_to_end(monkeypatch):
    monkeypatch.setenv("PROPOSAL_AI_SIMULATE", "1")
    h = _acct(); oid = _opp(h, ROOF_RFP, ROOF_RFP_TEXT)
    p = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()
    g = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    assert g["ai_mode"] == "simulated"
    tk = next(s["key"] for s in g["sections"] if "technical" in s["key"])
    assert tk == "sol_volume_i_technical_approach" and not any(s["key"] == "pricing" for s in g["sections"])   # the solicitation's own volumes
    r = client.post(f"/api/proposals/{p['id']}/suggest", headers=h, json={"key": tk, "use_ai": True, "answers": {"approach": "install 60-mil TPO"}}).json()
    assert r["source"] == "simulated_ai" and "SIMULATED" in r["note"]
    bad = [f for f in r["flags"] if not f["supported"]]
    assert {"certification", "past_performance", "safety_stats", "technical_commitment"} <= {f["kind"] for f in bad}
    assert r["text"].count("[[CONFIRM:") >= 4
    # accepted generated text stays "generated" and unreviewed: readiness blocks until reviewed and claims are resolved
    secs = g["sections"]
    for s in secs:
        if s["key"] == tk: s["body"] = r["text"]; s["status"] = "generated"; s["gen_source"] = "ai"
    client.put(f"/api/proposals/{p['id']}", headers=h, json={"version": g["version"], "sections": secs})
    g2 = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    groups = {x["id"]: x["items"] for x in g2["readiness"]["groups"]}
    assert groups["generated"] and groups["placeholders"] and not g2["readiness"]["ready"]
    assert next(s for s in g2["sections"] if s["key"] == tk)["status"] == "generated"


def test_ai_off_falls_back_without_calling_anything(monkeypatch):
    monkeypatch.delenv("PROPOSAL_AI_SIMULATE", raising=False); monkeypatch.delenv("PROPOSAL_AI", raising=False)
    from app import intel as INTEL
    async def boom(*a, **k): raise AssertionError("no AI call may happen")
    monkeypatch.setattr(INTEL, "call_claude", boom)
    h = _acct(); oid = _opp(h, HVAC_RFQ, HVAC_RFQ_TEXT)
    p = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()
    r = client.post(f"/api/proposals/{p['id']}/suggest", headers=h, json={"key": "capability", "use_ai": True, "answers": {"approach": "furnish and install new 10-ton unit"}}).json()
    assert r["source"] == "deterministic" and "isn't available" in r["note"] and "We will furnish and install new 10-ton unit." in r["text"]


def test_live_ai_path_is_budgeted_and_checked(monkeypatch):
    monkeypatch.setenv("PROPOSAL_AI", "on"); monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-real")
    from app import intel as INTEL
    seen = {}
    async def fake(prompt, model, max_tokens=2000, company_id=None, kind="other", **k):
        seen["prompt"] = prompt; seen["kind"] = kind
        return "We are an ISO 9001 certified firm. We will install the 60-mil TPO membrane.", 10, 10
    monkeypatch.setattr(INTEL, "call_claude", fake)
    h = _acct(); oid = _opp(h, ROOF_RFP, ROOF_RFP_TEXT)
    client.post("/api/past-performance", headers=h, json={"project_name": "SECRET-PP-RECORD", "customer": "x"})
    p = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()
    r = client.post(f"/api/proposals/{p['id']}/suggest", headers=h, json={"key": "technical", "use_ai": True}).json()
    assert r["source"] == "ai" and seen["kind"] == "proposal"                              # goes through the budgeted call
    assert "SECRET-PP-RECORD" not in seen["prompt"]                                          # Library records are never sent to AI
    assert "[[CONFIRM: We are an ISO 9001 certified firm." in r["text"]


def test_company_answers_are_reused_and_contractor_text_never_overwritten():
    h = _acct(); o1 = _opp(h, HVAC_RFQ, HVAC_RFQ_TEXT)
    p = client.post("/api/proposals", headers=h, json={"opportunity_id": o1}).json()
    g = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    secs = g["sections"]; secs[0]["body"] = "My own letter text."
    client.put(f"/api/proposals/{p['id']}", headers=h, json={"version": g["version"], "sections": secs,
               "answers": {"signer": "Dana Reyes, President", "poc": "Dana Reyes, 757-555-0142", "approach": "job specific"}})
    client.post(f"/api/proposals/{p['id']}/suggest", headers=h, json={"key": "quote_letter"})
    g2 = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    assert g2["sections"][0]["body"] == "My own letter text."                              # a suggestion never replaces saved text
    o2 = _opp(h, ROOF_RFP, ROOF_RFP_TEXT)
    p2 = client.post("/api/proposals", headers=h, json={"opportunity_id": o2}).json()
    assert p2["answers"].get("signer") == "Dana Reyes, President" and "approach" not in p2["answers"]   # company answers carry over, job answers don't


def _complete_quote(h):
    oid = _opp(h, HVAC_RFQ, HVAC_RFQ_TEXT)
    p = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()
    g = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    A = {"signer": "Dana Reyes, President", "poc": "Dana Reyes, 757-555-0142, dana@example.com", "validity_days": "90",
         "approach": "remove and dispose of existing 10-ton unit; furnish and install new 10-ton unit on curb adapter; reconnect power; start up and test", "wd_used": "yes"}
    lines = [{"clin": "0001", "description": "Remove and replace 10-ton rooftop unit", "qty": 1, "unit": "LS", "unit_price": 48250}]
    client.put(f"/api/proposals/{p['id']}", headers=h, json={"version": g["version"], "answers": A, "price_lines": lines})
    g = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    secs = g["sections"]
    for s in secs:
        if s["included"]:
            s["body"] = client.post(f"/api/proposals/{p['id']}/suggest", headers=h, json={"key": s["key"]}).json()["text"]
            s["body"] = G.MARK.sub(lambda m_: m_.group(2).split(":")[0] if m_.group(1) == "CONFIRM" else "", s["body"]).replace("  ", " ")
            s["reviewed"] = True
    return p, g, secs, oid


def test_readiness_and_final_export_only_when_ready():
    h = _acct(); p, g, secs, oid = _complete_quote(h)
    client.put(f"/api/proposals/{p['id']}", headers=h, json={"version": g["version"], "sections": secs})
    g2 = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    open_ = {x["id"]: len(x["items"]) for x in g2["readiness"]["groups"] if x["mandatory"]}
    assert open_["documents"] and open_["signatures"] and not g2["readiness"]["ready"]          # SF 1449 not ready or signed yet
    assert all(it["go"]["tab"] in ("req", "work", "pack", "export") for grp in g2["readiness"]["groups"] for it in grp["items"] if it["go"])   # every item links somewhere
    assert client.put(f"/api/proposals/{p['id']}", headers=h, json={"version": g2["version"], "status": "ready"}).status_code == 409
    forms = [{**f, "have": True} for f in g2["forms"]]
    sig = [i["id"] for i in g2["req"]["items"] if i["cat"] == "signatures"]
    client.put(f"/api/proposals/{p['id']}", headers=h, json={"version": g2["version"], "forms": forms, "signatures": sig, "acks": {**g2["acks"], "checked": [c["id"] for c in g2["readiness"]["compare"]]}})
    g3 = client.get(f"/api/proposals/{p['id']}", headers=h).json()
    assert g3["readiness"]["ready"], [x for x in g3["readiness"]["groups"] if x["mandatory"] and x["items"]]
    assert g3["readiness"]["progress"]["done"] == g3["readiness"]["progress"]["total"]
    r = client.get(f"/api/proposals/{p['id']}/export.docx?final=1", headers=h)
    assert r.status_code == 200 and "WORKING DRAFT" not in r.headers["content-disposition"]
    from docx import Document
    doc = Document(io.BytesIO(r.content))
    alltext = "\n".join(p_.text for p_ in doc.paragraphs) + "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
    assert "[[" not in alltext and "WORKING DRAFT" not in alltext and "ConstructBid" not in alltext   # no markers or software guidance
    assert "$48,250.00" in alltext and doc.tables                                             # the price table
    assert not any(p_.style.name == "Title" for p_ in doc.paragraphs) and "Quotation letter" not in [p_.text for p_ in doc.paragraphs]   # a quote has no cover page
    assert client.put(f"/api/proposals/{p['id']}", headers=h, json={"version": g3["version"], "status": "ready"}).json()["ok"]
