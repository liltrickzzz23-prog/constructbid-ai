"""Four complete fictional proposals through the application's own screens (Dec 29 assignment, Phase 3).

  python qa/four_scenarios.py local <out dir> [1,2,3,4]

1 simple construction quote, 2 technical and price proposal, 3 multi-volume solicitation, 4 a finished proposal whose
solicitation is then amended (new deadline, form, page limit, pricing and scope). Each scenario downloads the working and
final Word file(s) and ZIP, and results.json records what the app said at each point. Everything is fictional."""
import os, sys, json, time, zipfile
from demo_proposals import *
from fixtures_solicitations import ELEC_RFP, ELEC_RFP_TEXT, BOILER_RFP, BOILER_RFP_TEXT, BOILER_AMENDMENT
OUT = sys.argv[2]; ONLY = set((sys.argv[3] if len(sys.argv) > 3 else "1,2,3,4").split(",")); RES = {}
VOLT = {"name": "Volt and Panel Electric (fictional)", "naics": ["238210"], "services": ["electrical"], "regions": ["VA"], "bonding_capacity": 1_500_000, "aggregate_bonding": 3_000_000, "uei": "VLTPNL8K2Q41", "cage_code": "8VP27", "role_pref": "prime", "small_business": True, "business_zip": "23220"}
ELEC_ANS = {"signer": "Priya Shah, Owner", "poc": "Priya Shah, Owner, 804-555-0128, priya@voltpanel.example", "validity_days": "90", "years": "11", "employees": "16", "strengths": "licensed master electrician on every job; switchgear and service work in occupied buildings",
    "approach": "field verify existing gear and conduit; submit switchgear shop drawings and product data; build temporary power for critical loads; remove existing switchgear during the approved weekend outage; set and terminate new switchgear; acceptance testing by an independent testing firm; energize and commission; turn over O&M manuals and train staff",
    "materials": "480-volt, 2,000-amp switchgear with metering as specified", "materials_status": "quoted", "equipment": "rent a 200 kW temporary generator; own gear dollies and hoists", "protection": "keep temporary power on critical loads; barricade the electrical room; 14 days written notice before every outage",
    "inspections": "torque check of every termination; insulation resistance test; primary injection test of main breaker", "pm_name": "Priya Shah, 18 years in commercial electrical construction", "super_name": "Tom Weller, 14 years running electrical service work, including two switchgear replacements in occupied buildings",
    "quals": "Tom Weller holds an OSHA 30 card dated 2025; Priya Shah holds a Virginia master electrician license", "staff_status": "employed", "crew": "6", "duration": "210", "before_work": "approved outage plan; submittal approval; base access for the crew",
    "phases": "submittals and engineering, 30 days; switchgear procurement and temporary power preparation, 130 days; switchgear installation, 25 days; testing and commissioning, 15 days; closeout and O&M manuals, 10 days",
    "long_lead": "switchgear, 16 weeks after submittal approval", "submittal_day": "14", "review_days": "14", "subs": "independent acceptance testing firm", "subs_status": "requested", "self_perform": "all electrical removal and installation", "sub_coord": "superintendent walks the test plan with the testing firm a week before the outage",
    "qc": "foreman checks each day's work against the drawings", "qc_who": "Tom Weller, who can stop the work", "qc_points": "before the outage; before energizing; before turnover", "safety_lead": "Tom Weller", "hazards": "arc flash, controlled by working de-energized under lockout; lifting heavy gear with rated hoists", "safety_docs": "outage plan and lockout plan before each shutdown; daily huddle", "wd_used": "yes",
    "site_known": "electrical room has one 42-inch door, so gear must be split for delivery", "pm": "Priya Shah runs the job and is the government's one point of contact", "reporting": "weekly email with a three-week look-ahead", "changes": "written question the same day; no extra work until the contracting officer approves it"}
ELEC_PP = [{"project_name": "Service and Switchgear Replacement, Example Medical Tower (fictional)", "customer": "Example Health System (fictional)", "location": "Example, VA", "contract_value": 610000, "start_date": "2024-01", "end_date": "2024-08", "scope": "Replacement of a 480-volt, 1,600-amp main switchgear lineup in an occupied medical office building.", "work_performed": "Self-performed removal, installation and temporary power.", "outcome": "Two weekend outages, both restored on time."}]
BOIL_ANS = {**ROOF_ANSWERS, "site_known": "boilers sit in a ground-floor mechanical room with an areaway hatch", "site_visit_done": "", "approach": "isolate and drain the old system; remove two cast-iron boilers in sections; set two condensing boilers on existing pads; install pumps, venting and controls; start up; test and balance; train maintenance staff",
    "materials": "two condensing boilers, pumps, stainless venting and controls as specified", "materials_status": "requested", "equipment": "rent a chain fall and gantry; own pipe threading equipment", "protection": "keep the first floor open; dust barrier at the mechanical room; hot work permits", "inspections": "pressure test of new piping; combustion analysis at start-up; test and balance report",
    "duration": "88", "phases": "submittals, 20 days; demolition of boilers, 10 days; boiler installation, 40 days; start-up, testing and balance, 12 days; closeout, 6 days", "long_lead": "condensing boilers, 2 weeks after submittal approval", "submittal_day": "2", "review_days": "10", "lead_plan": "",
    "hazards": "hot work, controlled by permit and fire watch; heavy lifts with rated rigging; confined areaway", "safety_lead": "Luis Ortega, Safety Manager (fictional)", "subs": "test and balance; controls programming", "subs_status": "planned"}
FORM = lambda t: tiny_pdf(t, ["Signature block: fictional"])


def doc_text(path):
    from docx import Document
    d = Document(path); return "\n".join([p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])


class S(UI):
    def state(self): self.pg.wait_for_function("() => !P.pdraft.dirty && !P.psaving", timeout=60000); self.pg.wait_for_timeout(700); return self.pg.evaluate("() => { const d=PDX(); return {ready:d.readiness.ready, open:d.readiness.groups.filter(g=>g.mandatory).flatMap(g=>g.items.map(i=>g.id+': '+i.text)), deliveries:d.readiness.groups.find(g=>g.id==='deliveries').items.map(i=>i.text), notes:d.readiness.groups.find(g=>g.id==='manual').items.map(i=>i.text), rows:d.pack.rows.map(r=>[r.name,r.label,r.facts]), stages:d.pack.stages.map(s=>[s.label,s.done,s.detail])} }")
    def include(self, *keys):
        for k in keys:
            if not self.pg.query_selector(f'.pwlist [data-psec="{k}"]'): continue
            self.section(k)
            if not self.pg.is_checked("[data-pinc]"): self.pg.check("[data-pinc]"); self.pg.wait_for_timeout(300)
    def sections(self): return self.pg.evaluate("() => P.pdraft.sections.filter(s=>s.included!==false).map(s=>[s.key,s.title])")
    def fill(self, ans, price, pp=True):
        self.tab("req")
        for cb in self.pg.query_selector_all("[data-pack],[data-patt]"):
            if not cb.is_checked(): cb.check(); self.pg.wait_for_timeout(60)
        self.save(); self.tab("work")
        for k, t in self.sections():
            self.section(k); self.answer(ans)
            if self.pg.query_selector("[data-pladd]") and not self.pg.query_selector("[data-pl]"): self.price(price)
            if pp and ("past_performance" in k):
                for i in self.pg.eval_on_selector_all("[data-ppadd]", "e => e.map(x => x.dataset.ppadd)"): self.pg.click(f'[data-ppadd="{i}"]'); self.pg.wait_for_timeout(600)
        self.save()
        if self.pg.query_selector("[data-pdraftall]"): self.draft_all()
        else:
            for k, t in self.sections():
                self.section(k)
                if not self.pg.input_value("#pedit").strip(): self.draft()
    def finish_sections(self):
        left = {}
        for k, t in sorted(self.sections(), key=lambda x: x[0] == "compliance"):
            self.section(k)
            if k == "compliance": self.pg.fill("#pedit", ""); self.draft("draft")
            x = self.resolve()
            if x: left[t] = x
            self.reviewed()
        self.save(); return left
    def finals(self, n, name):
        st = self.state(); r = RES.setdefault(n, {}); r["readiness"] = st
        self.tab("export"); wip = self.download("docx", f"{n}-{name}-working-draft.docx"); r["draft_notes_in_draft"] = "Working draft" in doc_text(wip) or "WORKING DRAFT" in doc_text(wip)
        if st["ready"]:
            fin = self.download("docx-final", f"{n}-{name}-final.docx"); self.pg.set_input_files("[data-pchkfile]", fin); self.pg.wait_for_selector("#fchk", timeout=20000); self.pg.wait_for_timeout(500); r["format_check"] = self.pg.inner_text("#fchk")
            self.tab("pack"); z = self.package(True, f"{n}-{name}-package.zip"); r["zip"] = [(i.filename, i.file_size) for i in zipfile.ZipFile(z).infolist()]
        else: log("NOT READY", n, json.dumps(st["open"])[:1500])


def go(base):
    e1, p1, h1 = account(base, ATLANTIC, "atlantic"); e2, p2, h2 = account(base, VOLT, "volt")
    roof_ag = "US Army Corps of Engineers, Baltimore District (fictional solicitation)"
    ids = import_opps(base, h1, [(ROOF_RFP, ROOF_RFP_TEXT, roof_ag), (HVAC_RFQ, HVAC_RFQ_TEXT, "Department of Veterans Affairs (fictional solicitation)"), (BOILER_RFP, BOILER_RFP_TEXT, "Example Community College (fictional)")])
    idv = import_opps(base, h2, [(ELEC_RFP, ELEC_RFP_TEXT, "NASA Example Research Center (fictional solicitation)")])
    for h, i, o in ((h1, ids, ROOF_RFP), (h1, ids, HVAC_RFQ), (h1, ids, BOILER_RFP), (h2, idv, ELEC_RFP)):      # the time of day, as the contractor would enter it
        httpx.put(f"{base}/api/opportunities/{i[o['title']]}/details", headers=h, json={"due_date": o["due_date"], "due_time": o["response_deadline_raw"][11:16], "due_zone": "ET"}).raise_for_status()
    with sync_playwright() as pw:
        if ONLY & {"1", "3", "4"}:
            ui = S(pw, base, OUT); ui.login(e1, p1); ui.add_pp(PP)
        if "1" in ONLY:
            ui.start_proposal(ids[HVAC_RFQ["title"]]); ui.shot("1-requirements", True); ui.fill(QUOTE_ANSWERS, QUOTE_PRICE); ui.finish_sections()
            ui.tab("pack")
            for i, n in ui.pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name])"): ui.attach(i, f"{n.split(' (')[0]} signed - FICTIONAL.pdf", FORM(n + " stand-in")); ui.status(i, "signed")
            ui.finals("1", "simple-quote")
        if "3" in ONLY:
            ui.start_proposal(ids[ROOF_RFP["title"]]); ui.tab("work"); ui.include("subcontracting", "quality", "compliance"); ui.save(); ui.fill({**ROOF_ANSWERS, "materials_status": "quoted", "subs_status": "requested", "site_visit_done": "", "before_work": "installation access for the crew through the visitor center; accident prevention plan accepted"}, ROOF_PRICE); RES.setdefault("3", {})["left"] = ui.finish_sections()
            ui.tab("pack"); rows = ui.pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name])")
            for i, n in rows:
                if n.startswith("Bid guarantee"):
                    ui.pg.select_option(f'[data-pkst="{i}"]', "separate"); ui.pg.wait_for_timeout(1300); ui.shot("3-bond-planned-needs-how", True)
                    ui.pg.fill(f'[data-pkx="method"][data-id="{i}"]', "Courier, from our surety"); ui.pg.dispatch_event(f'[data-pkx="method"][data-id="{i}"]', "change"); ui.pg.wait_for_timeout(1000); ui.pg.fill(f'[data-pkx="by"][data-id="{i}"]', "2027-03-02"); ui.pg.dispatch_event(f'[data-pkx="by"][data-id="{i}"]', "change"); ui.pg.wait_for_timeout(1300)
                else: ui.attach(i, f"{n.split(' (')[0]} signed - FICTIONAL.pdf", FORM(n + " stand-in")); ui.status(i, "signed") if n.startswith("SF") else None
            if ui.pg.query_selector('[data-pkmode="volumes"]'): ui.pg.check('[data-pkmode="volumes"]'); ui.pg.wait_for_timeout(1300)
            ui.shot("3-package", True); ui.finals("3", "multi-volume")
        if "4" in ONLY:
            oid = ids[BOILER_RFP["title"]]; ui.start_proposal(oid); ui.tab("work"); ui.include("compliance"); ui.save(); ui.fill(BOIL_ANS, [{"clin": "0001", "description": "Boiler plant replacement, complete, lump sum", "qty": "1", "unit": "LS", "unit_price": "684000"}]); ui.finish_sections(); ui.tab("pack")
            for i, n in ui.pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name])"): ui.attach(i, f"{n.split(' (')[0]} signed - FICTIONAL.pdf", FORM(n + " stand-in")); ui.status(i, "signed")
            ui.finals("4", "before-amendment"); RES["4-before"] = RES.pop("4"); pid = ui.pg.evaluate("S.viewArg")
            # the buyer amends it: entered on the opportunity's Documents section
            pg = ui.pg; pg.evaluate("id => { go('opps',{tab:'all'}); openOpp(id); }", oid); pg.wait_for_selector("form[data-ownedit]", state="attached"); pg.click("details[data-k=ownedit] summary"); A = BOILER_AMENDMENT
            for k in ("amendment_no", "add_text", "due_date", "due_time"): pg.fill(f"form[data-ownedit] [name={k}]", A[k])
            pg.select_option("form[data-ownedit] [name=due_zone]", A["due_zone"]); ui.shot("4-amendment-form"); pg.click("form[data-ownedit] button.primary"); pg.wait_for_timeout(1500)
            pg.evaluate("i => { closePanel(true); P.ptab='req'; go('proposal/'+i); }", pid); pg.wait_for_selector("nav.steps", timeout=20000); pg.wait_for_timeout(900); ui.shot("4-changes", True)
            r = RES["4"] = {"changes": pg.evaluate("() => PDX().open_changes.map(c=>[c.label,c.before,c.after,c.sections.map(s=>s.title)])"), "after_amendment": ui.state()}
            tok = h1; r["final_blocked"] = {u: httpx.get(f"{base}/api/proposals/{pid}/{u}", headers=tok).status_code for u in ("export.docx?final=1", "package.zip?final=1")}
            # the contractor works through it: answers, price, text, form, then marks each change handled
            ui.tab("work")
            for k, t in ui.sections():
                ui.section(k)
                if pg.query_selector("[data-pladd]"):
                    n = pg.evaluate("() => P.pdraft.price_lines.length"); pg.click("[data-pladd]"); pg.wait_for_timeout(200)
                    for a, v in {"clin": "0002", "description": "Additional gas piping (unit price)", "qty": "50", "unit": "LF", "unit_price": "62"}.items(): pg.fill(f'[data-pl="{n}"][data-plk="{a}"]', v)
                    ui.save()
            for k, t in ui.sections():
                ui.section(k)
                if k in ("technical",) or "technical" in k: pg.fill("[data-pans=approach]", BOIL_ANS["approach"].replace("start up;", "replace the gas regulator serving the boilers; start up;"))
            ui.save(); ui.tab("pack")
            for i, n, s in pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name,r.settled])"):
                if not s:
                    ui.attach(i, f"{n.split(' (')[0]} - FICTIONAL.pdf", FORM(n + " stand-in"))
                    if not i.startswith("amend_"): ui.status(i, "signed" if "insur" not in n.lower() else "prepared")
            ui.tab("req")
            for cb in pg.query_selector_all("[data-pack]"):
                if not cb.is_checked(): cb.check(); pg.wait_for_timeout(60)
            ui.save(); ui.tab("work")
            for k, t in ui.sections():
                ui.section(k); ui.pg.fill("#pedit", ""); ui.draft("draft") if "past_performance" not in k else None
                if "past_performance" in k:
                    for i in pg.eval_on_selector_all("[data-ppadd]", "e => e.map(x => x.dataset.ppadd)"): pg.click(f'[data-ppadd="{i}"]'); pg.wait_for_timeout(500)
            r["left"] = ui.finish_sections(); ui.tab("req"); pg.wait_for_timeout(300); r["open_before_settling"] = ui.state()["open"]
            for _ in range(12):
                b = pg.query_selector("[data-chgok]")
                if not b: break
                b.click(); pg.wait_for_timeout(1100)
            ui.finals("4", "after-amendment")
            r["change_history"] = pg.evaluate("() => PDX().change_history.map(c=>[c.label,c.before,c.after])")
        if ONLY & {"1", "3", "4"}: RES["errors_atlantic"] = ui.errs; ui.b.close()
        if "2" in ONLY:
            ui = S(pw, base, OUT); ui.login(e2, p2); ui.add_pp(ELEC_PP); ui.start_proposal(idv[ELEC_RFP["title"]]); ui.shot("2-requirements", True); ui.tab("work"); ui.include("staffing", "management", "quality", "safety", "subcontracting", "compliance"); ui.save()
            ui.fill(ELEC_ANS, [{"clin": "0001", "description": "Replace main switchgear, Building 12, complete", "qty": "1", "unit": "LS", "unit_price": "548700"}]); ui.shot("2-workspace", True); RES.setdefault("2", {})["left"] = ui.finish_sections()
            ui.tab("pack")
            for i, n in ui.pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name])"): ui.attach(i, f"{n.split(' (')[0]} signed - FICTIONAL.pdf", FORM(n + " stand-in")); ui.status(i, "signed")
            ui.tab("review"); ui.shot("2-readiness", True); ui.finals("2", "technical-and-price"); RES["errors_volt"] = ui.errs; ui.b.close()
    json.dump(RES, open(os.path.join(OUT, "results.json"), "w"), indent=1)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True); base, srv = start_local()
    try: go(base)
    finally: srv.terminate()
