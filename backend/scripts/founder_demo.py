"""Founder walkthrough data: one isolated, fictional company with every stage of the product filled in.

Staging: runs in the pre-deploy when FOUNDER_DEMO=1 and COPY_TARGET_IS_PREVIEW=1 (built once; later
deploys leave it alone unless FOUNDER_DEMO_REBUILD=1). Local: python -m scripts.founder_demo local. Refuses anywhere else.
Isolation: company co-demo-tidewater, user usr-demo-founder, no email address, alerts and digest off, no notice ids (so
nothing joins the public notice store, matching, AI readings or benchmark data), no government or AI request, no email.
Everything is built through the app's own functions and API, so what the walkthrough shows is what the product does."""
import os, sys, uuid, json, base64, io
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta, date
CID, UID = "co-demo-tidewater", "usr-demo-founder"
def P(*a): print("[FOUNDER]", *a, flush=True)

LD = lambda d: d.strftime("%B %-d, %Y")


def text(what, T, sv=None, q=None, extra="", rfq=False, ev="", days=120, bond=True, sub="offers@example.mil"):
    k = "Request for Quotes (RFQ)" if rfq else "Request for Proposals (RFP)"
    return " ".join(x for x in (
        f"This is a {k} for {what[0]}.", *[f"The Contractor shall {w}." for w in what[1:]],
        "The building will remain occupied during construction." if not rfq else "", f"The period of performance is {days} calendar days after notice to proceed.",
        f"A site visit will be held on {LD(sv[0])} at 10:00 a.m.; attendance is {'mandatory' if sv[1] else 'encouraged but not mandatory'}." if sv else "",
        f"Questions must be submitted by email no later than {LD(q)} at 2:00 p.m. Eastern time." if q else "",
        ev or ("Award will be made to the lowest price technically acceptable quote." if rfq else "Award will be made on a best value trade-off basis; technical approach and past performance are evaluated."),
        f"{'Quotes' if rfq else 'Proposals'} shall be submitted by email to {sub}.", f"{'Quoters' if rfq else 'Offerors'} shall complete and sign the {'SF 1449' if rfq else 'SF 1442'}.",
        "A bid guarantee of 20 percent of the bid price is required." if bond and not rfq else "", "Pricing shall use the attached wage determination.", extra) if x)


def opps(T):
    D = lambda n: T + timedelta(days=n); SB = "Total Small Business Set-Aside (FAR 19.5)"
    R = []
    def o(key, title, naics, st, due, txt, sa=SB, value=0, typ="Solicitation", city="", status="new", posted=-6, psc="", agency="DEPT OF DEFENSE.DEPT OF THE NAVY.NAVFAC MID-ATLANTIC (FICTIONAL)", **k):
        R.append(dict(key=key, title=title + " (fictional)", naics=naics, pop_state=st, location=st, pop_city=city, due_date=D(due).isoformat() if due is not None else "", response_deadline_raw=(D(due).isoformat() + "T14:00:00-05:00") if due is not None else "",
                      description_text=txt, set_aside=sa, value=value, sam_type=typ, status=status, sam_posted_date=D(posted).isoformat(), psc_code=psc, agency=agency, sam_sol_number=f"DEMO27R{1000 + len(R)}", **k))
    hv = ("replacement of rooftop HVAC units", "remove four rooftop packaged HVAC units", "furnish and install four new units with curb adapters, controls and test and balance")
    rf = ("roof replacement", "remove the existing built-up roof down to the deck", "install a 60-mil fully adhered TPO membrane roof with tapered insulation", "replace drains, flashings and coping")
    # ---- to decide on
    o("roof_new", "Roof Replacement, Warehouse 7, Naval Station Example", "238160", "VA", 24, text(rf, T, (D(9), False), D(12)), city="Norfolk", psc="Z2GZ", value=1_150_000)
    o("chiller", "Replace Chiller and Controls, Example Medical Clinic", "238220", "MD", 17, text(("chiller replacement", "remove one 200-ton chiller", "install one new chiller with controls and commissioning"), T, (D(6), True), D(8)), city="Bethesda", psc="J041", agency="VETERANS AFFAIRS, DEPARTMENT OF (FICTIONAL)")
    o("ahu", "Replace Air Handling Units, Federal Building Example", "238220", "VA", 31, text(("air handling unit replacement", "replace six air handling units", "rebalance the system"), T, None, D(15)), city="Richmond", psc="Z2AA", value=780_000, agency="GENERAL SERVICES ADMINISTRATION (FICTIONAL)")
    o("roofrepair", "Repair Roof Leaks, Hangar 12, Example Air Base", "238160", "VA", 12, text(("roof repair", "repair leaking roof seams and flashings", "replace wet insulation"), T, rfq=True, days=45), city="Hampton", psc="Z1BE", typ="Combined Synopsis/Solicitation", agency="DEPT OF THE AIR FORCE (FICTIONAL)")
    o("sdvosb", "Replace HVAC System, Building 3, Example VA Campus", "238220", "VA", 21, text(hv, T, (D(7), False), D(10)), sa="Service-Disabled Veteran-Owned Small Business (SDVOSB) Set-Aside (FAR 19.14)", city="Hampton", psc="Z2DA", agency="VETERANS AFFAIRS, DEPARTMENT OF (FICTIONAL)")
    o("big", "Hospital Mechanical and Roof Renewal, Example Medical Center", "236220", "MD", 45, text(("hospital renovation", "replace the central mechanical plant", "replace all roofs"), T, None, D(20), extra="Offerors must have a single project bonding capacity of $25,000,000.", days=720), value=28_000_000, city="Baltimore", psc="Z2DA")
    o("barracks", "Construct Barracks Complex, Fort Example", "236220", "VA", 38, text(("construction of a new barracks complex", "construct a four-story barracks", "provide site utilities, structural steel, masonry, roofing and HVAC"), T, days=900, extra="A bonding capacity of $60,000,000 for a single project is required."), value=61_000_000, sa="", city="Petersburg", psc="Y1FC", agency="DEPT OF THE ARMY.USACE (FICTIONAL)")
    o("cdc", "Design-Build Child Development Center, Example Base", "236220", "VA", 33, "The Contractor shall design and construct a new child development center with roofing and HVAC. Award will be made on a best value trade-off basis. Proposals shall be submitted by email to offers@example.mil.", sa="", city="Norfolk", psc="Y1CZ", agency="DEPT OF THE AIR FORCE (FICTIONAL)")
    o("nc", "Replace Roof, Reserve Center Example", "238160", "NC", 26, text(rf, T), city="Raleigh", psc="Z2GZ")
    o("ss", "Sources Sought: Roof Replacement Program, Example Shipyard", "238160", "VA", 14, "This is a sources sought notice for market research only. The Government is seeking small businesses able to replace roofs at Example Shipyard. Interested firms shall email a capability statement to smallbiz@example.mil. No award will be made from this notice.", sa="", typ="Sources Sought", city="Portsmouth")
    o("noloc", "Replace Packaged HVAC Units, Multiple Buildings", "238220", "", 19, text(hv, T), sa=SB)
    o("eighta", "Roof Replacement, Example Research Lab", "238160", "MD", 22, text(rf, T), sa="8(a) Set-Aside (FAR 19.8)", city="Beltsville", agency="DEPT OF AGRICULTURE (FICTIONAL)")
    o("presol", "Replace Cooling Towers, Example Data Center", "238220", "VA", None, "This is a presolicitation notice. The Government intends to issue a solicitation to replace two cooling towers. The solicitation is expected in about 15 days.", typ="Presolicitation", city="Chesapeake", psc="Z2AA")
    o("saved", "Boiler Plant Renovation, Example Naval Hospital", "238220", "VA", 30, text(("boiler plant renovation", "replace three boilers", "replace pumps and controls"), T, (D(5), True), D(6)), city="Portsmouth", psc="Z2DA", value=1_900_000)
    o("moved", "Replace Exhaust Fans, Shop 7, Example Depot", "238220", "MD", 26, text(("exhaust fan replacement", "replace twelve exhaust fans"), T, rfq=True, days=60), city="Aberdeen", status="pursuing", typ="Combined Synopsis/Solicitation", value=165_000)
    # ---- being pursued
    o("rtu", "Replace Rooftop HVAC Units, Building 214, Naval Station Example", "238220", "VA", 6, text(hv, T, (D(3), True), D(2)), city="Norfolk", psc="J041", status="pursuing", posted=-20, value=640_000)
    o("rooftop", "Building 70 Roof Replacement, Fort Example", "238160", "MD", 28, text(rf, T, (D(8), False), D(12), ev="Award will be made on a best value trade-off basis; technical approach and past performance, when combined, are approximately equal to price. Offerors shall provide two (2) similar projects completed within the past five (5) years for the past performance evaluation.",
      extra="The technical volume shall not exceed 15 pages. Proposals shall use 12-point Times New Roman font with one-inch margins. Volume I - Technical Approach; Volume II - Past Performance; Volume III - Price. Offerors shall acknowledge Amendment 0001. The contractor shall submit an Accident Prevention Plan in accordance with EM 385-1-1 before starting work."), city="Fort Meade", psc="Z2JZ", status="pursuing", posted=-15, value=1_400_000, agency="DEPT OF THE ARMY.USACE BALTIMORE (FICTIONAL)")
    o("quote", "Replace Rooftop Unit, Example Outpatient Clinic", "238220", "VA", 11, text(("replacement of one rooftop HVAC unit", "remove and dispose of one 10-ton rooftop unit", "furnish and install one new 10-ton unit with curb adapter and startup"), T, rfq=True, days=60), city="Virginia Beach", psc="J041", status="pursuing", typ="Combined Synopsis/Solicitation", agency="VETERANS AFFAIRS, DEPARTMENT OF (FICTIONAL)")
    o("ductwork", "Renovate Ductwork, Admin Building, Example Depot", "238220", "VA", 20, text(("ductwork renovation", "clean and reseal existing ductwork", "replace damaged diffusers"), T), city="Richmond", status="pursuing")
    o("generator", "Replace Pump Station Heating, Example Reservoir", "238220", "MD", 15, text(("heating replacement", "replace unit heaters"), T, rfq=True), city="Frederick", status="pursuing", typ="Combined Synopsis/Solicitation")
    # ---- history
    o("submitted", "Replace Roof, Building 9, Example Annex", "238160", "VA", 4, text(rf, T, None, D(-5)), city="Norfolk", status="pursuing", posted=-40)
    o("won1", "Replace Boilers, Example Courthouse", "238220", "VA", -70, text(("boiler replacement", "replace two boilers"), T), city="Norfolk", status="won", posted=-120, submitted_at=D(-71).isoformat(), bid_amount=412_000, outcome="won", outcome_value=412_000, outcome_notes="Kickoff was easy because we had the submittals ready. Ask for the as-built drawings earlier.")
    o("won2", "Roof Repair, Example Post Office", "238160", "MD", -160, text(rf, T), city="Annapolis", status="won", posted=-200, submitted_at=D(-161).isoformat(), bid_amount=96_500, outcome="won", outcome_value=96_500)
    o("lost1", "Replace HVAC, Example Training Center", "238220", "VA", -45, text(hv, T), city="Quantico", status="lost", posted=-90, submitted_at=D(-46).isoformat(), bid_amount=688_000, outcome="lost", outcome_notes="Lost on price by 6 percent. Winner self-performed controls. Get a second controls quote next time.")
    o("lost2", "Reroof Barracks 4, Example Base", "238160", "VA", -110, text(rf, T), city="Yorktown", status="lost", posted=-150, submitted_at=D(-111).isoformat(), bid_amount=1_240_000, outcome="lost", outcome_notes="Technical rated acceptable, past performance rated neutral. Need one more military roof as a prime.")
    o("passed", "Paint Interior Offices, Example Annex", "238320", "VA", 9, text(("interior painting", "paint offices"), T, rfq=True), city="Norfolk", status="passed")
    return R


PP = [("Library Roof and Rooftop Unit Renewal (fictional)", "City of Example Public Works (fictional)", "Example, MD", "", 860_000, "2024-02", "2024-09", "Replaced a 21,000 square foot roof with TPO and four rooftop units while the library stayed open.", "Prime contractor. Self-performed roofing and HVAC.", "Finished on schedule within the original contract value.", "Morgan Hale, Project Manager (fictional)", "mhale@example.gov", False),
      ("Building 214 Roof Replacement (fictional)", "U.S. Army Corps of Engineers (fictional contract)", "Example, VA", "DEMO24C0001", 1_180_000, "2025-04", "2025-10", "Removed 32,000 square feet of built-up roof and installed a 60-mil TPO system on an occupied administrative building.", "Self-performed tear-off, insulation and membrane. Subcontracted coping.", "Finished nine days early. Final inspection closed with no deficiencies.", "Jordan Ellis (fictional)", "jellis@example.mil", False),
      ("Clinic Rooftop Unit Replacements (fictional)", "Example Health System (fictional)", "Example, VA", "", 410_000, "2025-03", "2025-06", "Replaced three 10-ton and two 15-ton units at an operating outpatient clinic.", "Self-performed mechanical work and roof tie-ins.", "No unplanned outages.", "Casey Morgan (fictional)", "cmorgan@example.org", False),
      ("Private Data Center Cooling Upgrade (fictional)", "Undisclosed client (fictional)", "Example, VA", "", 2_300_000, "2025-01", "2025-11", "Cooling upgrade in an operating data center.", "Mechanical prime.", "", "", "", True)]
SNIPS = [("Company overview", "capability", "Tidewater Mechanical & Roofing (fictional) replaces HVAC systems and low-slope roofs in occupied public buildings."), ("Safety approach", "safety", "A competent person inspects fall protection every morning before work starts. Crews hold a short safety talk each day."),
         ("Quality control steps", "quality", "The foreman completes a checklist each day. The QC manager reviews submittals before they go to the agency."), ("Key personnel: superintendent", "personnel", "Sam Ortiz (fictional), superintendent, runs our occupied-building projects."), ("Working in occupied buildings", "management", "We agree on quiet hours, access routes and shutdown windows with the building manager before mobilizing.")]
NOTES = [("Example Courthouse Boilers (fictional)", [(-3, "Crew of 5 on site 7 to 3:30. Set boiler 2 on the pad. Crane delayed 1 hour by wind. No safety incidents. Tomorrow start piping."), (-4, "Crew of 5. Demolished old boiler 2. Inspector checked the pad and approved it. Weather clear, 48 degrees. Tomorrow set new boiler."), (-5, "Crew of 4, one absent. Isolated and drained boiler 2. Found damaged gasket on the header, ordered replacement."), (-6, "Crew of 5. Finished startup on boiler 1. Owner walked the job. No incidents.")]),
         ("Example Post Office Roof (fictional)", [(-20, "Punch list complete. Final walk with the building manager. Two warranty documents still to send."), (-21, "Crew of 3. Installed walkway pads and cleaned gutters. Rain after 2 pm, stopped early.")])]


def pdf(title):
    from reportlab.pdfgen import canvas
    b = io.BytesIO(); c = canvas.Canvas(b, pagesize=(612, 792)); c.setFont("Helvetica-Bold", 15); c.drawString(72, 700, title); c.setFont("Helvetica", 11); c.drawString(72, 676, "FICTIONAL PLACEHOLDER FOR A PRODUCT DEMONSTRATION. NOT A REAL DOCUMENT."); c.save()
    return "data:application/pdf;base64," + base64.b64encode(b.getvalue()).decode()


def wipe(se):
    from app import database as DB
    from sqlalchemy import inspect as I
    for m in DB.Base.registry.mappers:
        C = m.class_
        if "company_id" in {a.key for a in I(C).mapper.column_attrs}: se.query(C).filter(C.company_id == CID).delete(synchronize_session=False)
    se.query(DB.Company).filter(DB.Company.id == CID).delete(); se.commit()


def build(password=None):
    from app import database as DB, notify as N, propgen as G
    import app.main as M
    from fastapi.testclient import TestClient
    DB.init_db(); se = DB.SessionLocal(); T = N.today_et()
    os.environ["SKIP_BACKGROUND_MATCH"] = "1"; wipe(se)
    se.add(DB.Company(id=CID, name="Tidewater Mechanical & Roofing (fictional demo)", naics=["238220", "238160", "236220"], services=["HVAC", "Roofing", "rooftop unit replacement", "low-slope roof replacement"], regions=["VA", "MD", "DC"],
                      bonding_capacity=3_000_000, aggregate_bonding=8_000_000, certifications=["Small Business"], certs_confirmed=False, small_business=True, business_zip="23502", max_travel_miles=250, role_pref="both", pref_min_value=50_000, pref_max_value=3_000_000,
                      uei="DEM0TDW4K7Q2", cage_code="0DEM0", website="tidewater.example", plan_status="trial", trial_ends_at=datetime.utcnow() + timedelta(days=30), notify_enabled=False, notify_email="", digest_frequency="off"))
    import secrets
    se.add(DB.User(id=UID, email="founder-demo@constructbid.invalid", password_hash=M.hp(password or secrets.token_urlsafe(24)), name="Demo Owner", company_id=CID)); se.commit()
    ids = {}
    for r in opps(T):
        k = r.pop("key"); oid = "demo-" + uuid.uuid4().hex[:10]; ids[k] = oid; r.setdefault("scope", "")
        se.add(DB.Opportunity(id=oid, company_id=CID, source="sam.gov", sam_notice_id=None, created_at=datetime.utcnow() - timedelta(days=3), **r))
    for p in PP:
        se.add(DB.PastPerformance(id="demo-" + uuid.uuid4().hex[:10], company_id=CID, **dict(zip(("project_name", "customer", "location", "contract_number", "contract_value", "start_date", "end_date", "scope", "work_performed", "outcome", "reference_name", "reference_contact", "confidential"), p))))
    for t, c, x in SNIPS: se.add(DB.ContentSnippet(id="demo-" + uuid.uuid4().hex[:8], company_id=CID, title=t, category=c, content=x))
    for n, c, e in (("General liability certificate (fictional).pdf", "insurance", 6), ("Surety letter (fictional).pdf", "bonding", 120), ("Mechanical license (fictional).pdf", "license", -4), ("Capability statement (fictional).pdf", "capability_statement", None)):
        se.add(DB.Document(id="demo-" + uuid.uuid4().hex[:8], company_id=CID, name=n, category=c, file_type="application/pdf", file_data=pdf(n[:-4]), expires_on=(T + timedelta(days=e)).isoformat() if e is not None else None, created_at=datetime.utcnow()))
    st = se.get(DB.CompanySetting, CID)
    if not st: st = DB.CompanySetting(company_id=CID); se.add(st)
    st.notify_prefs = {"saved_ids": [ids["saved"]]}; st.proposal_defaults = {"signer": "Dana Reyes, President (fictional)", "poc": "Dana Reyes, 757-555-0142, dana@tidewater.example", "years": "14", "employees": "38"}
    se.commit()
    hdr = {"Authorization": "Bearer " + M.ct(UID, CID, 0)}
    if os.environ.get("PREVIEW_PASSWORD"): hdr["x-preview-auth"] = base64.b64encode(f"x:{os.environ['PREVIEW_PASSWORD']}".encode()).decode()
    c = TestClient(M.app)
    def call(m, u, **k):
        r = c.request(m, u, headers=hdr, **k)
        if r.status_code >= 400: raise RuntimeError(f"{m} {u} {r.status_code} {r.text[:200]}")
        return r.json()
    # records that didn't come from SAM.gov, so their labels can be compared
    csv = "Title,Agency,Solicitation,Due date,Location,NAICS,Set-aside,Value,Description\n" + f'"Replace School Gym Roof (fictional)","Example County Schools (fictional)",DEMO-IFB-12,{(T + timedelta(days=18)).isoformat()},VA,238160,,420000,"Remove and replace a 14,000 square foot low-slope roof. A bid bond is required."\n'
    call("POST", "/api/opportunities/import", json={"csv": csv, "filename": "county-bids.csv"})
    call("POST", "/api/opportunities", json={"title": "Replace Boiler, Example Church (fictional)", "agency": "Example Church (fictional)", "naics": "238220", "location": "VA", "due_date": (T + timedelta(days=16)).isoformat(), "value": 85000, "set_aside": "", "scope": "Replace one gas boiler. Owner wants one price."})
    # field reports
    for name, reps in NOTES:
        fp = call("POST", "/api/field-projects", json={"name": name})
        for i, (d, txt) in enumerate(reps):
            fr = call("POST", "/api/field-reports", json={"project_id": fp["id"], "report_date": (T + timedelta(days=d)).isoformat(), "notes": txt, "mode": "structure"})
            if i: call("PUT", f"/api/field-reports/{fr['id']}", json={"sections": fr["sections"], "status": "final", "updated_at": fr["updated_at"]})
    # proposals
    def prop(key, ans, lines, finish, pps=0, forms="all", skip=()):
        pid = call("POST", "/api/proposals", json={"opportunity_id": ids[key]})["id"]; g = call("GET", f"/api/proposals/{pid}"); base = lambda s: G.base_key(s["key"], s["title"])
        picks = [x["id"] for x in g["pp_rank"] if not x["confidential"]][:pps]
        am = [i["id"][6:] for i in g["req"]["items"] if i["id"].startswith("amend_")]
        call("PUT", f"/api/proposals/{pid}", json={"version": g["version"], "answers": {**g["answers"], **ans}, "price_lines": lines, "picks": {"past_performance": picks, "snippets": []}, "acks": {"amendments": am if finish else [], "eligibility": {k: True for k in ("setaside", "size", "sam", "reps")} if finish else {}, "attachments_read": finish}})
        g = call("GET", f"/api/proposals/{pid}"); dr = {x["key"]: x for x in call("POST", f"/api/proposals/{pid}/draft-all")["sections"]}
        for s in g["sections"]:
            if s["key"] in dr and base(s) not in skip:
                b = dr[s["key"]]["text"]; s["body"] = b
                if finish: s["body"] = G.MARK.sub("", b).replace("  ", " ").strip(); s["reviewed"] = True
                else: s["status"] = "suggested"; s["suggested_hash"] = dr[s["key"]]["suggested_hash"]
        pk = {}; sig = []
        for r in g["pack"]["rows"]:
            if forms == "all" or (forms == "some" and r["id"].startswith("amend_")):
                did = call("POST", "/api/documents", json={"name": f"{r['name'].split(' (')[0]} signed (fictional).pdf", "category": "bid_document", "file_type": "application/pdf", "file_data": pdf(r["name"].split(" (")[0])})["id"]
                pk[r["id"]] = {"status": "signed" if r["needs_signature"] else "confirmed", "files": [did]}
                if r["needs_signature"]: sig.append("sig_" + r["id"][5:])
        call("PUT", f"/api/proposals/{pid}", json={"version": g["version"], "sections": g["sections"], "package": pk, "signatures": sig, "forms": [{**f, "have": forms == "all"} for f in g["forms"]]})
        g = call("GET", f"/api/proposals/{pid}"); P("proposal", key, "ready" if g["readiness"]["ready"] else f"{g['readiness']['blocking']} open"); return pid, g
    unit = {"approach": "remove and dispose of existing 10-ton rooftop unit; furnish and install one new 10-ton unit with curb adapter; reconnect power and controls; start up, test and balance; train facility staff", "validity_days": "60", "wd_used": "yes"}
    roof = {"approach": "mobilize and set up staging in the north lot; remove existing built-up roof down to deck in sections we can dry-in the same day; replace wet insulation; install tapered insulation and 60-mil TPO; replace drains, flashings and coping; final inspection w/ COR",
            "materials": "60-mil fully adhered TPO membrane; tapered polyiso insulation", "protection": "keep building watertight every night; protect air intakes; barricade drop zones", "inspections": "daily foreman inspection of seams; manufacturer inspection at final",
            "duration": "95", "phases": "submittals, material order and mobilization, 35 days; roof replacement, 50 days; closeout, 10 days", "long_lead": "TPO membrane, about 3 weeks after submittal approval", "submittal_day": "3", "review_days": "10", "safety_lead": "Luis Ortega, Safety Manager (fictional)", "hazards": "fall hazards at roof edges, controlled with guardrail; crane lifts under a lift plan", "wd_used": "yes", "validity_days": "90"}
    done, g = prop("quote", unit, [{"clin": "0001", "description": "Remove and replace one 10-ton rooftop HVAC unit, complete", "qty": 1, "unit": "LS", "unit_price": 48250}], True)
    prop("rooftop", {**roof, "duration": "110", "lead_plan": "", "submittal_day": "", "review_days": ""}, [{"clin": "0001", "description": "Building 70 roof replacement, complete", "qty": 1, "unit": "LS", "unit_price": 1386500}], False, 2, "some", skip=("safety",))
    prop("rtu", {"approach": "remove four rooftop units; install four new units; test and balance"}, [], False, 0, "none", skip=("schedule", "pricing", "past_performance", "overview"))
    sub, g = prop("submitted", roof, [{"clin": "0001", "description": "Building 9 roof replacement, complete", "qty": 1, "unit": "LS", "unit_price": 742000}], True, 2)
    # checklist on the bid that is due first
    cl = call("GET", f"/api/opportunities/{ids['rtu']}/checklist")["items"]
    for x in cl[:3]: x["state"] = "done"; x["done"] = True
    cl += [{"text": "Get the surety's bid bond", "state": "open", "kind": "required", "custom": True, "due": (T + timedelta(days=1)).isoformat(), "key": "custom:1"}]
    call("PUT", f"/api/opportunities/{ids['rtu']}/checklist", json={"items": cl})
    # first look records what is there; then the government side changes
    N.scan(se, CID); se.expire_all()
    def edit(k, **v):
        x = se.get(DB.Opportunity, ids[k])
        for a, b in v.items(): setattr(x, a, b)
        se.commit()
    raw = dict(se.get(DB.CompanySetting, CID).notify_prefs); raw["last_scan_at"] = (datetime.utcnow() - timedelta(hours=2)).isoformat(); se.get(DB.CompanySetting, CID).notify_prefs = raw; se.commit()
    due = lambda n: dict(due_date=(T + timedelta(days=n)).isoformat(), response_deadline_raw=(T + timedelta(days=n)).isoformat() + "T14:00:00-05:00")
    edit("saved", **due(37)); edit("moved", **due(16)); edit("generator", sam_type="Cancelled")
    x = se.get(DB.Opportunity, ids["ductwork"]); edit("ductwork", description_text=x.description_text + " The Contractor shall replace the rooftop exhaust fan serving Room 210 and submit an air balance report.")
    x = se.get(DB.Opportunity, ids["rooftop"]); edit("rooftop", description_text=x.description_text + " Amendment 0002 is issued to add a second roof hatch. Offerors shall acknowledge Amendment 0002.")
    nid = "demo-" + uuid.uuid4().hex[:10]; ids["fresh"] = nid; sample = next(r for r in opps(T) if r["key"] == "ahu"); sample.pop("key")
    se.add(DB.Opportunity(id=nid, company_id=CID, source="sam.gov", created_at=datetime.utcnow(), **{**sample, "scope": "", "title": "Replace Dedicated Outdoor Air Units, Example Lab (fictional)", "sam_sol_number": "DEMO27R1999", **due(27)})); se.commit()
    N.scan(se, CID); se.expire_all()
    # the offer goes in after its reminder went out, then the solicitation is amended
    g_ = call("GET", f"/api/proposals/{sub}"); g_ = g_ if isinstance(g_, dict) else g_.json(); call("PUT", f"/api/proposals/{sub}", json={"version": g_["version"], "acks": {**g_["acks"], "checked": [*(g_["acks"].get("checked") or []), *[c["id"] for c in g_["readiness"]["compare"]]]}})      # the fictional contractor compared each requirement
    call("POST", f"/api/proposals/{sub}/submitted", json={"submitted_at": T.isoformat(), "method": "Email to the contracting officer", "ref": "Confirmation email received 1:12 PM (fictional)"})
    call("PUT", f"/api/opportunities/{ids['submitted']}", json={"bid_amount": 742000}) if "bid_amount" in M.OppUpdate.model_fields else edit("submitted", bid_amount=742000)
    x = se.get(DB.Opportunity, ids["submitted"]); edit("submitted", description_text=(x.description_text or "") + " Amendment 0001 is issued to correct the wage determination. Offerors shall acknowledge Amendment 0001.")
    N.scan(se, CID)
    ns = se.query(DB.Notification).filter(DB.Notification.company_id == CID).all()
    for i, n in enumerate(sorted(ns, key=lambda n: n.kind)):
        n.delivery = "suppressed"; n.last_error = "email is off"
        if n.kind in ("doc_expiry",) and "Expired" in n.title: n.read_at = datetime.utcnow()
    se.commit()
    import collections
    P("opportunities", se.query(DB.Opportunity).filter(DB.Opportunity.company_id == CID).count(), "| notifications", dict(collections.Counter(n.kind for n in ns)))
    L = call("GET", "/api/opportunities"); P("recommendations", dict(collections.Counter(o["rec"]["key"] for o in L)), "| starting list", sum(1 for o in L if (o["rec"].get("focus") or {}).get("pick")))
    P("emails sent: 0 | public notices added: 0"); se.close(); return ids


def exists():
    """A deploy must never erase what was done inside the walkthrough company."""
    from app.database import SessionLocal, Company, User, init_db
    init_db(); se = SessionLocal()
    try: return bool(se.get(Company, CID) and se.get(User, UID))
    finally: se.close()


def main(local=False):
    if not local and not (os.environ.get("COPY_TARGET_IS_PREVIEW") == "1" and os.environ.get("FOUNDER_DEMO") == "1"): P("not staging; skipped"); return
    if not local and os.environ.get("FOUNDER_DEMO_REBUILD") != "1" and exists():
        P("walkthrough company already there; left exactly as it is (FOUNDER_DEMO_REBUILD=1 rebuilds it)"); return
    build("demo-local-password" if local else None); P("done")


if __name__ == "__main__":
    try: main(len(sys.argv) > 1 and sys.argv[1] == "local")
    except Exception as e:
        import traceback; P("ERROR", type(e).__name__, str(e)[:300]); traceback.print_exc()
