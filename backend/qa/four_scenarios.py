"""Four complete fictional proposals through the application's own screens (Dec 29 assignment, Phase 3).

  python qa/four_scenarios.py local <out dir> [1,2,3,4]

1 simple construction quote, 2 technical and price proposal, 3 multi-volume solicitation, 4 a finished proposal whose
solicitation is then amended (new deadline, form, page limit, pricing and scope). Each scenario downloads the working and
final Word file(s) and ZIP, and results.json records what the app said at each point. Everything is fictional."""
import os, re, sys, json, time, zipfile
from demo_proposals import *
from fixtures_solicitations import ELEC_RFP, ELEC_RFP_TEXT, BOILER_RFP, BOILER_RFP_TEXT, BOILER_AMENDMENT, SROOF_RFP, SROOF_RFP_TEXT, RENO_RFP, RENO_RFP_TEXT, CONFLICT_RFP, CONFLICT_RFP_TEXT
OUT = sys.argv[2]; ONLY = set((sys.argv[3] if len(sys.argv) > 3 else "1,2,3,4,5,6,7,8").split(",")); RES = {}
import four_scenarios_data as DATA
if os.environ.get("ORIGINAL") != "1": DATA.corrected()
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
        for _ in range(60):                                   # looked up again each time: ticking one can redraw the page
            cb = self.pg.locator("[data-pack]:not(:checked),[data-patt]:not(:checked)")
            if not cb.count(): break
            try: cb.first.check(timeout=5000)
            except Exception: pass
            self.pg.wait_for_timeout(80)
        self.save(); self.tab("work")
        for k, t in self.sections():
            self.section(k); self.answer(ans)
            if self.pg.query_selector("[data-pladd]") and not self.pg.query_selector("[data-pl]"): self.price(price)
            if pp and ("past_performance" in k):
                for i in self.pg.eval_on_selector_all("[data-ppadd]", "e => e.map(x => x.dataset.ppadd)")[:getattr(self, "maxpp", 9)]: self.pg.click(f'[data-ppadd="{i}"]'); self.pg.wait_for_timeout(600)
                self.relevance(k, ans)
        self.save()
        if self.pg.query_selector("[data-pdraftall]"): self.draft_all()
        else:
            for k, t in self.sections():
                self.section(k)
                if not self.pg.input_value("#pedit").strip(): self.draft()
    def relevance(self, key, ans):
        """Say how each chosen project is like this one, in the app's own question for it, then draft the section again."""
        self.save(); self.pg.reload(); self.pg.wait_for_selector("nav.steps", timeout=30000); self.pg.wait_for_timeout(900); self.tab("work"); self.section(key)
        n = {re.sub(r"[^a-z0-9]", "", v.lower()): i for i, v in self.pg.evaluate("() => PDX().library.past_performance.map(p=>[p.id,p.project_name])")}; a = {}
        for k, v in ans.items():
            if k.startswith("REL__"):
                for nm, i in n.items():
                    if nm.startswith(k[5:]): a["rel_" + re.sub(r"[^a-z0-9]", "", i.lower())[:30]] = v
        if self.answer(a): self.pg.fill("#pedit", ""); self.draft("draft")
        RES.setdefault("relevance_answers", []).append([key, len(a)])
    def finish_sections(self):
        left = {}
        for k, t in sorted(self.sections(), key=lambda x: x[0] == "compliance"):
            self.section(k)
            if k == "compliance": self.pg.fill("#pedit", ""); self.draft("draft")
            x = self.resolve()
            if x: left[t] = x
            self.reviewed()
        self.save(); return left
    def eligibility(self):
        """The contractor ticks what only it can confirm. These companies are fictional, so are the confirmations."""
        self.tab("req"); n = 0
        for _ in range(20):
            b = self.pg.query_selector("[data-pelig]:not(:checked)")
            if not b: break
            b.check(); n += 1; self.pg.wait_for_timeout(900)
        return n
    def finals(self, n, name):
        RES.setdefault(n, {})["eligibility_ticked"] = self.eligibility(); RES[n]["eligibility"] = self.pg.evaluate("() => (PDX().eligibility||[]).map(e=>[e.label,e.state,e.text||e.say||''])"); self.shot(f"{n}-can-you-bid", True)
        self.tab("review"); self.shot(f"{n}-readiness", True); RES[n]["review_found"] = self.pg.evaluate("() => PDX().readiness.groups.flatMap(g=>g.items.filter(i=>i.kind).map(i=>[i.kind,i.text,i.a&&i.a.quote,i.b&&i.b.quote]))"); RES[n]["contractor_confirmed"] = []
        for _ in range(60):
            b = self.pg.query_selector(".xf [data-pconfirm]")
            if not b: break
            RES[n]["contractor_confirmed"].append(b.evaluate("e => e.closest('.xcmp') ? 'compared: ' + (e.closest('li').querySelector('.cm-a').textContent||'').slice(0,90) : e.closest('.xf').querySelector('b').textContent")); b.click(); self.pg.wait_for_timeout(1300)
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
            ui.start_proposal(ids[ROOF_RFP["title"]]); ui.tab("work"); ui.include("subcontracting", "quality", "compliance"); ui.save(); ui.fill(ROOF_FINAL, ROOF_PRICE); RES.setdefault("3", {})["left"] = ui.finish_sections()
            ui.tab("pack"); rows = ui.pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name])")
            for i, n in rows:
                if n.startswith("Bid guarantee"):
                    ui.pg.select_option(f'[data-pkst="{i}"]', "separate"); ui.pg.wait_for_timeout(1300); ui.shot("3-bond-planned-needs-how", True)
                    ui.pg.fill(f'[data-pkx="method"][data-id="{i}"]', "Courier, from our surety"); ui.pg.dispatch_event(f'[data-pkx="method"][data-id="{i}"]', "change"); ui.pg.wait_for_timeout(1000); ui.pg.fill(f'[data-pkx="by"][data-id="{i}"]', "2027-03-02"); ui.pg.dispatch_event(f'[data-pkx="by"][data-id="{i}"]', "change"); ui.pg.wait_for_timeout(1300)
                else: ui.attach(i, f"{n.split(' (')[0]} signed - FICTIONAL.pdf", FORM(n + " stand-in")); ui.status(i, "signed") if n.startswith("SF") else None
            if ui.pg.query_selector('[data-pkmode="volumes"]'): ui.pg.check('[data-pkmode="volumes"]'); ui.pg.wait_for_timeout(1300)
            ui.shot("3-package", True); ui.finals("3", "multi-volume")
        if "4" in ONLY:
            ui.maxpp = 2; oid = ids[BOILER_RFP["title"]]; ui.start_proposal(oid); ui.tab("work"); ui.include("compliance"); ui.save(); ui.fill(BOIL_ANS, BOIL_PRICE); ui.finish_sections(); ui.tab("pack")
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
                if "past_performance" in k and not pg.query_selector("[data-pprm],[data-ppdel]") and "Scope of work" not in pg.input_value("#pedit"):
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
            ui.fill(ELEC_ANS, ELEC_PRICE); ui.shot("2-workspace", True); RES.setdefault("2", {})["left"] = ui.finish_sections()
            ui.tab("pack")
            for i, n in ui.pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name])"): ui.attach(i, f"{n.split(' (')[0]} signed - FICTIONAL.pdf", FORM(n + " stand-in")); ui.status(i, "signed")
            ui.tab("review"); ui.shot("2-readiness", True); ui.finals("2", "technical-and-price"); RES["errors_volt"] = ui.errs; ui.b.close()
        MORE = {"5": ("small-roofing", TIDE, SROOF_RFP, SROOF_RFP_TEXT, "Department of the Army, Camp Example (fictional)", SROOF_ANS, SROOF_PRICE, TIDE_PP, ("quality", "safety", "staffing", "compliance")),
                "6": ("renovation", ATLANTIC, RENO_RFP, RENO_RFP_TEXT, "GSA Example Region (fictional)", RENO_ANS, RENO_PRICE, RENO_PP, ("staffing", "management", "quality", "safety", "subcontracting", "compliance")),
                "7": ("incomplete-company", ATLANTIC, RENO_RFP, RENO_RFP_TEXT, "GSA Example Region (fictional)", RENO_THIN, [], [], ()),
                "8": ("solicitation-conflict-answered-by-the-buyer", ATLANTIC, CONFLICT_RFP, CONFLICT_RFP_TEXT, "National Institutes of Example (fictional)", CONF_ANS, CONF_PRICE, [], ("compliance",))}
        for n, (nm, co, o, text, ag, ans, price, pps, inc) in MORE.items():
            if n not in ONLY: continue
            co = {k: v for k, v in co.items() if not (n == "7" and k in ("uei", "cage_code", "bonding_capacity", "aggregate_bonding"))}; e, p_, h = account(base, co, nm); i = import_opps(base, h, [(o, text, ag)])
            httpx.put(f"{base}/api/opportunities/{i[o['title']]}/details", headers=h, json={"due_date": o["due_date"], "due_time": o["response_deadline_raw"][11:16], "due_zone": "ET"}).raise_for_status()
            ui = S(pw, base, OUT); ui.login(e, p_)
            if pps: ui.add_pp(pps)
            ui.start_proposal(i[o["title"]]); ui.tab("work"); ui.include(*inc); ui.save(); ui.fill(ans, price)
            if n == "7": r = RES.setdefault("7", {}); ui.tab("review"); ui.shot("7-readiness", True); r["readiness"] = ui.state(); ui.tab("export"); ui.shot("7-export", True); pid = ui.pg.evaluate("() => S.viewArg"); r["final_blocked"] = httpx.get(f"{base}/api/proposals/{pid}/export.docx?final=1", headers=h).status_code; ui.download("docx", "7-incomplete-company-working-draft.docx")
            else:
                RES.setdefault(n, {})["left"] = ui.finish_sections(); ui.tab("pack")
                for a, b in ui.pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name])"): ui.attach(a, f"{b.split(' (')[0]} signed - FICTIONAL.pdf", FORM(b + " stand-in")); ui.status(a, "signed")
                if n == "8": ui.tab("review"); ui.shot("8-readiness", True); RES[n]["before_answer"] = ui.state(); RES[n]["conflicts_shown"] = ui.pg.evaluate("() => PDX().readiness.groups.find(g=>g.id==='consistency').items.map(i=>i.text)")
                if n == "8":                                                  # what each answer rests on. The emails are fictional, like the rest
                    pid = ui.pg.evaluate("() => S.viewArg"); RES[n]["final_blocked_before_answer"] = {u_: httpx.get(f"{base}/api/proposals/{pid}/{u_}", headers=h).status_code for u_ in ("export.docx?final=1", "package.zip?final=1")}
                    for want in ("90", "120", "6"):
                        f = next(x for x in ui.pg.query_selector_all("form[data-psettle]") if x.query_selector(f'input[name=follow][value="{want}"]')); f.query_selector(f'input[name=follow][value="{want}"]').check(); f.query_selector("select[name=source]").select_option("answer"); f.query_selector("input[name=ref]").fill("FICTIONAL email from contracting officer Jordan Lee, January 12, 2027"); f.query_selector("button.primary").click(); ui.pg.wait_for_timeout(1500)
                    ui.shot("8-after-answer", True); RES[n]["after_answer_before_redraft"] = ui.state()["open"]; ui.tab("work")          # the matrix still quoted the limit nobody follows now: the app said so
                    for k, t in ui.sections():
                        if k == "compliance": ui.section(k); ui.pg.fill("#pedit", ""); ui.draft("draft"); ui.resolve(); ui.reviewed()
                    ui.save()
                    RES[n]["after_answer"] = ui.state()
                ui.finals(n, nm)
            RES[n]["errors"] = ui.errs; ui.b.close()
    json.dump(RES, open(os.path.join(OUT, "results.json"), "w"), indent=1)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True); base, srv = start_local()
    try: go(base)
    finally: srv.terminate()
