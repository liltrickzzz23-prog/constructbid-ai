"""Builds the three proposal demonstrations through the application's own screens (Dec 26 assignment, Phase 2F).

Usage: python qa/demo_proposals.py <base url | local> <output dir> [token for an existing session is never needed]

Everything is fictional: companies, people, contract numbers, solicitations. Two solicitations are synthetic
(qa/../backend/tests/fixtures_solicitations.py). They enter the app the way a contractor's own opportunities do: through
the CSV import on the Opportunities page (the API call the import screen makes). Every proposal step after that runs in
a real browser through the visible interface: answering section questions, Start a draft, using the draft, inserting
past performance, resolving marked items, marking sections reviewed, ticking forms, signatures and amendments, and the
export buttons. Downloads are the files the app returned.

Outputs: 1-incomplete-working-draft.docx, 2-complete-proposal.docx, 3-simple-quote.docx, their print views as PDF,
screenshots, and demo_log.json (what each step did, which accounts were used)."""
import os, sys, json, csv, io, time, uuid, shutil, subprocess, tempfile, socket
import httpx

HERE = os.path.dirname(os.path.abspath(__file__)); BE = ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(BE, "tests"))
from fixtures_solicitations import ROOF_RFP, ROOF_RFP_TEXT, HVAC_RFQ, HVAC_RFQ_TEXT
from playwright.sync_api import sync_playwright
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
COMPANY_Q = {"signer", "poc", "years", "employees", "strengths", "qc", "safety_stats"}
LOG = []
def log(*a): LOG.append(" ".join(str(x) for x in a)); print(*a, flush=True)

ATLANTIC = {"name": "Atlantic Mechanical & Construction (fictional)", "naics": ["236220", "238220", "238160"], "services": ["HVAC", "commercial renovation", "roofing"],
            "regions": ["VA", "MD", "DC"], "bonding_capacity": 2_000_000, "aggregate_bonding": 6_000_000, "uei": "ATLMC4K7Q2N8", "cage_code": "9ZX41",
            "role_pref": "prime", "small_business": True, "website": "atlanticmc.example", "business_zip": "23502"}
HARBOR = {"name": "Harbor Point Builders (fictional)", "naics": ["236220"], "services": ["general construction"], "regions": ["MD"]}
PP = [
    {"project_name": "Building 214 Roof Replacement, Joint Base Example (fictional)", "customer": "U.S. Army Corps of Engineers, Norfolk District (fictional contract)",
     "location": "Joint Base Example, VA", "contract_number": "W91236-24-C-9001 (fictional)", "contract_value": 1180000, "start_date": "2024-04", "end_date": "2024-10",
     "scope": "Removal of 32,000 square feet of built-up roofing and installation of a 60-mil fully adhered TPO system with tapered polyiso insulation on an occupied administrative building.",
     "work_performed": "Self-performed tear-off, insulation and membrane work; subcontracted sheet metal coping.",
     "outcome": "Completed nine days before the contract completion date; final inspection closed with no deficiencies.",
     "reference_name": "Jordan Ellis, Contracting Officer's Representative (fictional)", "reference_contact": "jordan.ellis@example.mil, 757-555-0110"},
    {"project_name": "Central Library Roof and HVAC Renewal, City of Example (fictional)", "customer": "City of Example Public Works (fictional)", "location": "Example, MD",
     "contract_value": 860000, "start_date": "2023-02", "end_date": "2023-09",
     "scope": "Replacement of a 21,000 square foot modified bitumen roof with TPO and replacement of four rooftop HVAC units while the library stayed open.",
     "work_performed": "General contractor; self-performed roofing and HVAC installation.", "outcome": "Completed on schedule within the original contract value.",
     "reference_name": "Morgan Hale, Project Manager (fictional)", "reference_contact": "mhale@example.gov, 410-555-0177"},
    {"project_name": "Clinic Rooftop Unit Replacements, Example Health System (fictional)", "customer": "Example Health System (fictional)", "location": "Example, VA",
     "contract_value": 410000, "start_date": "2025-03", "end_date": "2025-06",
     "scope": "Replacement of three 10-ton and two 15-ton packaged rooftop units, curb adapters and controls at an operating outpatient clinic.",
     "work_performed": "Self-performed mechanical and roofing tie-ins; subcontracted controls programming.", "outcome": "Completed with no unplanned outages to clinic operations.",
     "reference_name": "Casey Morgan, Facilities Director (fictional)", "reference_contact": "cmorgan@example.org, 757-555-0190"},
]
ROOF_ANSWERS = {
    "signer": "Dana Reyes, President", "poc": "Dana Reyes, President, 757-555-0142, dana.reyes@atlanticmc.example", "validity_days": "90",
    "years": "14", "employees": "38",
    "strengths": "self-perform roofing and HVAC crews; most work on occupied government and municipal buildings; in-house safety manager",
    "site_known": "building is a two-story administrative building with rooftop units over the east wing; only crane access is the north parking lot",
    "site_visit_done": "yes",
    "approach": ("mobilize and set up staging in north lot w/ approved crane plan; remove existing BUR down to deck in sections we can dry-in the same day; "
                 "survey deck and replace damaged deck only as directed by the COR; replace wet insulation identified by infrared survey; "
                 "install tapered polyiso and 60-mil fully adhered TPO per specs; replace drains, flashings, curbs and coping; install walkway pads at RTUs; "
                 "final inspection w/ COR and manufacturer"),
    "materials": "60-mil fully adhered TPO membrane and tapered polyiso insulation as specified; manufacturer to be selected from the specification's approved list",
    "equipment": "rent a 40-ton crane for loading; own two roof hoists and material carts",
    "protection": "keep building watertight every night; protect HVAC intakes from fumes and dust; barricade drop zones; keep egress routes open",
    "inspections": "daily foreman inspection of seams; manufacturer inspection at 50% and final; infrared survey before closing each section",
    "duration": "95", "phases": "submittals, material order and mobilization, 35 days; east wing roof, 25 days; west wing roof, 25 days; closeout, 10 days",
    "long_lead": "TPO membrane and tapered insulation, about 4 weeks after submittal approval",
    "safety_lead": "Luis Ortega, Safety Manager (fictional)",
    "hazards": "fall hazards at roof edges, controlled with guardrail and warning lines; crane lifts under a lift plan; asbestos mastic at curbs abated by a licensed subcontractor before our work",
    "lead_plan": "submit TPO and insulation product data in the first week after notice to proceed; order material the day submittals are approved; complete curb abatement and the deck survey while material is on order",
    "subs": "licensed asbestos abatement at the curbs; sheet metal coping",
    "wd_used": "yes", "qc": "foreman checklist each day; QC manager reviews submittals; punch list walk before final",
}
ROOF_PRICE = [{"clin": "0001", "description": "Building 70 roof replacement, complete, per the Statement of Work", "qty": "1", "unit": "LS", "unit_price": "1486500"},
              {"clin": "0002", "description": "Replace wet insulation beyond base quantity (unit price)", "qty": "2000", "unit": "SF", "unit_price": "6.75"}]
QUOTE_ANSWERS = {"signer": "Dana Reyes, President", "poc": "Dana Reyes, President, 757-555-0142, dana.reyes@atlanticmc.example", "validity_days": "60",
                 "approach": ("remove and dispose of existing 10-ton packaged rooftop unit; furnish and install one new 10-ton packaged unit with curb adapter; "
                              "reconnect power and controls; start up, test and balance; train facility staff"), "wd_used": "yes"}
QUOTE_PRICE = [{"clin": "0001", "description": "Remove and replace one 10-ton rooftop packaged HVAC unit, complete", "qty": "1", "unit": "LS", "unit_price": "48250"}]


def start_local():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    db = os.path.join(tempfile.mkdtemp(), "demo.db")
    e = {k: v for k, v in os.environ.items() if not k.startswith(("STRIPE", "SAM_", "ANTHROPIC", "RESEND", "PREVIEW", "COPY_", "PROPOSAL_AI"))}
    e.update(DATABASE_URL="sqlite:///" + db, JWT_SECRET="demo-secret-local", CUSTOMER_EMAIL_MODE="off", DISABLE_SCHEDULER="1", SKIP_BACKGROUND_MATCH="1", PYTHONPATH=BE)
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=BE, env=e, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            if httpx.get(base + "/app", timeout=1).status_code == 200: break
        except Exception: pass
        time.sleep(.5)
    return base, p


def account(base, profile, tag):
    email = f"demo-{tag}-{uuid.uuid4().hex[:6]}@example.com"; pwd = "demo-" + uuid.uuid4().hex[:10]
    r = httpx.post(base + "/api/signup", json={"email": email, "password": pwd, "company_name": profile["name"]}, timeout=30); r.raise_for_status()
    h = {"Authorization": "Bearer " + r.json()["token"]}
    httpx.put(base + "/api/company", headers=h, json=profile, timeout=30).raise_for_status()
    log("account", tag, email)
    return email, pwd, h


def import_opps(base, h, rows):
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["Title", "Agency", "Solicitation", "Due date", "Location", "NAICS", "Set-aside", "Description"])
    for o, text, agency in rows: w.writerow([o["title"], agency, o["sam_sol_number"], o["due_date"], o["pop_state"], o["naics"], o["set_aside"], text])
    r = httpx.post(base + "/api/opportunities/import", headers=h, json={"csv": buf.getvalue(), "filename": "fictional-solicitations.csv"}, timeout=60); r.raise_for_status()
    opps = httpx.get(base + "/api/opportunities", headers=h, timeout=60).json()
    ids = {o["title"]: o["id"] for o in opps}
    log("imported", r.json().get("added", r.json()))
    return ids


def tiny_pdf(title, lines):
    """A one-page stand-in for a signed form. It says plainly that it is fictional."""
    from reportlab.pdfgen import canvas
    b = io.BytesIO(); c = canvas.Canvas(b, pagesize=(612, 792)); c.setFont("Helvetica-Bold", 15); c.drawString(72, 700, title); c.setFont("Helvetica", 11)
    for i, l in enumerate(["FICTIONAL PLACEHOLDER FOR A PRODUCT DEMONSTRATION. NOT A GOVERNMENT FORM."] + lines): c.drawString(72, 670 - 18 * i, l)
    c.save(); return b.getvalue()


class Effort:
    """Counts what a person would do on screen. Clicks and typing are counted, not timed."""
    def __init__(self): self.d = {}
    def add(self, k, n=1, words=0): x = self.d.setdefault(k, {"n": 0, "words": 0}); x["n"] += n; x["words"] += words


class UI:
    def __init__(self, pw, base, out, width=1366):
        self.b = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        self.base = base; self.out = out; self.errs = []; self.eff = Effort()
        self.pg = self.b.new_page(viewport={"width": width, "height": 900}, accept_downloads=True)
        self.pg.on("pageerror", lambda ex: self.errs.append(str(ex)))
        self.pg.on("dialog", lambda dlg: dlg.accept())
    def login(self, email, pwd):
        pg = self.pg; pg.goto(self.base + "/app"); pg.wait_for_selector("#loginForm", timeout=30000)
        pg.fill("#loginForm input[name=email]", email); pg.fill("#loginForm input[name=password]", pwd); pg.press("#loginForm input[name=password]", "Enter")
        pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=60000); pg.wait_for_timeout(800)
    def shot(self, name, full=False): self.pg.screenshot(path=os.path.join(self.out, name + ".png"), full_page=full)
    def start_proposal(self, oid):
        pg = self.pg
        pg.evaluate("id => { go('opps',{tab:'all'}); openOpp(id); }", oid); pg.wait_for_selector("#panel [data-status='pursuing']", timeout=20000)
        pg.click("#panel [data-status='pursuing']"); pg.wait_for_selector("#panel .pf [data-propstart]", timeout=20000)
        pg.click("#panel .pf [data-propstart]"); pg.wait_for_selector("nav.steps", timeout=20000); pg.wait_for_timeout(600)
        return pg.evaluate("() => S.viewArg")
    def section(self, key):
        pg = self.pg
        if not pg.is_visible(".pwlist") and pg.is_visible("[data-psecsel]"): pg.select_option("[data-psecsel]", key)
        else: pg.click(f'.pwlist [data-psec="{key}"]')
        pg.wait_for_timeout(250)
    def answer(self, answers):
        pg = self.pg; n = 0
        for el in pg.query_selector_all("[data-pans]"):
            qid = el.get_attribute("data-pans")
            if qid in answers and not (el.input_value() or "").strip():
                if el.evaluate("e => e.tagName") == "SELECT": el.select_option(answers[qid])
                else: el.fill(str(answers[qid]))
                n += 1; self.eff.add("Company answers, saved for every proposal" if qid in COMPANY_Q else "Answers about this project", 1, len(str(answers[qid]).split()))
        return n
    def draft(self, how="draft"):
        pg = self.pg; pg.click(f'[data-pdraft="{how}"]'); pg.wait_for_selector("#pcand", timeout=20000)
        btn = "[data-pcand='use']" if pg.is_visible("[data-pcand='use']") else "[data-pcand='append']"
        pg.click(btn); pg.wait_for_timeout(1200)
    def resolve(self, leave_out_add=True):
        for _ in range(6):                            # the page redrew between finding a button and pressing it: look again
            try: return self._resolve(leave_out_add)
            except Exception as e:
                if "not attached" not in str(e): raise
                self.pg.wait_for_timeout(700)
        return self._resolve(leave_out_add)
    def _resolve(self, leave_out_add=True):
        """Click through marked items: Confirmed / It's true / Leave out (only optional ADD items)."""
        pg = self.pg; left = []
        for _ in range(40):
            bs = pg.query_selector_all(".mk")
            if not bs: break
            done = False
            for mk in bs:
                txt = mk.inner_text()
                for sel in ("[data-mka='ok']", "[data-mka='keep']"):
                    b = mk.query_selector(sel)
                    if b: b.click(); self.eff.add("Highlighted statements checked"); done = True; break
                if done: break
                b = mk.query_selector("[data-mka='drop']")
                if b and leave_out_add and ("optional" in txt.lower()):
                    b.click(); self.eff.add("Optional items left out"); done = True; break
                left.append(txt.split("\n")[1] if "\n" in txt else txt)
            if not done: break
            pg.wait_for_timeout(150)
        return left
    def reviewed(self):
        pg = self.pg
        if not pg.is_checked("[data-previewed]"): pg.check("[data-previewed]"); self.eff.add("Sections read and marked reviewed"); pg.wait_for_timeout(900)
    def save(self): self.pg.click(".acts [data-psave]"); self.pg.wait_for_timeout(1200)
    def draft_all(self):
        self.pg.click("[data-pdraftall]"); self.eff.add("Draft buttons"); self.pg.wait_for_function("() => !document.querySelector('[data-pdraftall]')", timeout=30000); self.pg.wait_for_timeout(900)
    def price(self, lines):
        for i, l in enumerate(lines):
            self.pg.click("[data-pladd]"); self.pg.wait_for_timeout(150)
            for k, v in l.items(): self.pg.fill(f'[data-pl="{i}"][data-plk="{k}"]', v); self.eff.add("Price fields", 1, len(v.split()))
        self.save()
    def status(self, iid, v, note=None):
        self.pg.select_option(f'[data-pkst="{iid}"]', v); self.pg.wait_for_timeout(300); self.pg.wait_for_function("() => !P.pdraft.dirty && !P.psaving", timeout=60000); self.pg.wait_for_timeout(900); self.eff.add("Package steps")
        if note: self.pg.fill(f'[data-pknote="{iid}"]', note); self.pg.dispatch_event(f'[data-pknote="{iid}"]', "change"); self.pg.wait_for_timeout(1300); self.eff.add("Package steps", 1, len(note.split()))
    def attach(self, iid, name, data):
        n = self.pg.evaluate("i => ((P.pdraft.package||{})[i]||{files:[]}).files.length", iid)
        with self.pg.expect_file_chooser() as fc: self.pg.click(f'label:has([data-pkfile="{iid}"])')      # the way a person does it: the page may refresh while the file window is open
        fc.value.set_files({"name": name, "mimeType": "application/pdf", "buffer": data}); self.pg.wait_for_function("a => ((P.pdraft.package||{})[a[0]]||{files:[]}).files.length > a[1] && !P.pdraft.dirty && !P.psaving", arg=[iid, n], timeout=60000); self.pg.wait_for_timeout(500); self.eff.add("Files attached")
    def package(self, final, name):
        with self.pg.expect_download(timeout=30000) as dl: self.pg.click(f'[data-ppack="{1 if final else 0}"]')
        path = os.path.join(self.out, name); dl.value.save_as(path); log("package", name, os.path.getsize(path), "bytes"); return path
    def add_pp(self, recs):
        pg = self.pg; pg.evaluate("() => { P.libTab='pp'; go('library'); }"); pg.wait_for_selector("[data-ppnew]", timeout=20000)
        for r_ in recs:
            pg.click("[data-ppnew]"); pg.wait_for_selector("#ppForm")
            for k, v in r_.items(): pg.fill(f'#ppForm [name="{k}"]', str(v)); self.eff.add("Library: past performance fields", 1, len(str(v).split()))
            pg.click("#ppForm .btn.primary"); pg.wait_for_selector("#ppForm", state="detached", timeout=20000); pg.wait_for_timeout(300)
    def tab(self, k): self.pg.click(f'.steps [data-ptab="{k}"]'); self.pg.wait_for_timeout(700)
    def download(self, what, name):
        with self.pg.expect_download(timeout=30000) as dl: self.pg.click(f'[data-pexport="{what}"]')
        path = os.path.join(self.out, name); dl.value.save_as(path); log("downloaded", name, os.path.getsize(path), "bytes"); return path
    def print_pdf(self, pid, token, name, final=False):
        ctx = self.b.new_context(); p2 = ctx.new_page()
        p2.route("**/*", lambda rt: rt.continue_(headers={**rt.request.headers, "authorization": "Bearer " + token}) if "/api/proposals/" in rt.request.url else rt.continue_())
        p2.goto(f"{self.base}/api/proposals/{pid}/print{'?final=1' if final else ''}"); p2.wait_for_timeout(500)
        p2.pdf(path=os.path.join(self.out, name), format="Letter", print_background=True); ctx.close(); log("print pdf", name)


def run(base, out):
    os.makedirs(out, exist_ok=True)
    roof_agency = "US Army Corps of Engineers, Baltimore District (fictional solicitation)"
    hvac_agency = "Department of Veterans Affairs, Network Contracting Office (fictional solicitation)"
    e1, p1, h1 = account(base, ATLANTIC, "atlantic")
    ids1 = import_opps(base, h1, [(ROOF_RFP, ROOF_RFP_TEXT, roof_agency), (HVAC_RFQ, HVAC_RFQ_TEXT, hvac_agency)])
    e2, p2, h2 = account(base, HARBOR, "harbor")
    ids2 = import_opps(base, h2, [(ROOF_RFP, ROOF_RFP_TEXT, roof_agency)])
    tok1 = h1["Authorization"].split()[1]; tok2 = h2["Authorization"].split()[1]
    with sync_playwright() as pw:
        # ---------- 1. incomplete working draft (new contractor, minimal profile)
        ui = UI(pw, base, out); ui.login(e2, p2)
        pid = ui.start_proposal(ids2[ROOF_RFP["title"]]); ui.shot("p1-requirements", True)
        ui.tab("work")
        tech = ui.pg.evaluate("() => P.pdraft.sections.find(s=>/technical/.test(s.key)).key")
        ui.section(tech); ui.answer({"approach": "tear off roof to deck; new insulation; install TPO membrane"}); ui.draft()
        ui.section("schedule"); ui.answer({"duration": "130", "phases": "submittals, 10 days; roofing, 90 days; closeout, 10 days", "long_lead": "TPO membrane, 6 weeks after submittal approval"}); ui.draft()
        ui.section("cover"); ui.draft()
        ui.save(); ui.shot("p1-workspace", True)
        ui.tab("pack"); ui.shot("p1-package", True)
        ui.tab("review"); ui.shot("p1-readiness", True)
        ui.tab("export"); ui.download("docx", "1-incomplete-working-draft.docx"); ui.print_pdf(pid, tok2, "1-incomplete-working-draft-print.pdf")
        ui.tab("pack"); ui.package(False, "1-incomplete-working-package.zip")
        log("example 1 readiness", ui.pg.evaluate("() => P.prop[S.viewArg].readiness.blocking"), "open items", json.dumps(ui.pg.evaluate("() => P.prop[S.viewArg].readiness.groups.find(g=>g.id==='consistency').items.map(i=>i.text)")))
        ui.b.close()
        # ---------- 2. complete proposal
        t0 = time.time(); ui = UI(pw, base, out); ui.login(e1, p1)
        ui.add_pp(PP)
        pid = ui.start_proposal(ids1[ROOF_RFP["title"]])
        ui.tab("work")
        keys = ui.pg.evaluate("() => P.pdraft.sections.filter(s=>s.included!==false).map(s=>[s.key,s.title])")
        log("roof sections", keys)
        for key, title in keys:                                   # answer first, then draft everything together
            ui.section(key); ui.answer(ROOF_ANSWERS)
            if "price" in key or key == "pricing": ui.price(ROOF_PRICE)
            if "past_performance" in key:
                ui.shot("p2-pastperf-ranked"); n = ui.pg.eval_on_selector_all("[data-ppadd]", "e => e.map(x => x.dataset.ppadd)")
                log("ranked past performance", json.dumps(ui.pg.evaluate("() => PDX().pp_rank.map(k=>[k.fit,k.score,k.why,k.watch])")))
                for i in n: ui.pg.click(f'[data-ppadd="{i}"]'); ui.pg.wait_for_timeout(700); ui.eff.add("Projects added from the Library")
        # subcontracted work is asked for in the subcontracting section, which the contractor turns on
        ui.section("subcontracting"); ui.pg.check("[data-pinc]"); ui.pg.wait_for_timeout(300); ui.answer(ROOF_ANSWERS); ui.section("quality"); ui.pg.check("[data-pinc]"); ui.pg.wait_for_timeout(300); ui.answer(ROOF_ANSWERS); ui.save()
        # amendments and attachments first, so the drafts can state them
        ui.tab("req")
        for cb in ui.pg.query_selector_all("[data-pack],[data-patt]"):
            if not cb.is_checked(): cb.check(); ui.eff.add("Amendments and attachments confirmed read"); ui.pg.wait_for_timeout(60)
        ui.save(); ui.tab("work"); ui.shot("p2-before-draft"); ui.draft_all(); ui.shot("p2-drafted")
        det = sum(ui.pg.evaluate("() => P.pdraft.sections.filter(s=>s.included!==false).map(s=>(s.body||'').split(/\\s+/).filter(Boolean).length)"))
        leftover = {}
        for key, title in ui.pg.evaluate("() => P.pdraft.sections.filter(s=>s.included!==false).map(s=>[s.key,s.title])"):
            ui.section(key)
            if key == "understanding":
                para = ("The main risks are keeping an occupied building dry during tear-off and lifting materials safely over an active parking lot. "
                        "We limit each day's tear-off to what we can make watertight the same day and lift only under an approved lift plan with the lot closed below.")
                ui.pg.fill("#pedit", ui.pg.input_value("#pedit") + "\n\n" + para); ui.eff.add("Paragraphs written by hand", 1, len(para.split()))
            left = ui.resolve()
            if left: leftover[title] = left
            ui.reviewed()
        ui.save()
        if leftover: log("items not auto-resolved", json.dumps(leftover)[:800])
        ui.shot("p2-workspace", True); ui.tab("req"); ui.shot("p2-requirements", True)
        ui.tab("pack"); ui.shot("p2-package-start", True)
        ids = ui.pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name])"); log("package rows", ids)
        sf = next(i for i, n in ids if n.startswith("SF 1442")); bg = next(i for i, n in ids if n.startswith("Bid guarantee"))
        ui.attach(sf, "SF 1442 signed - FICTIONAL.pdf", tiny_pdf("SF 1442 stand-in", ["Atlantic Mechanical & Construction (fictional)", "Signature block: Dana Reyes, President (fictional)"])); ui.status(sf, "signed")
        ui.status(bg, "separate", "Original bond from our surety, by courier before the deadline")
        am = [i for i, n in ids if i.startswith("amend_")]
        ui.attach(am[0], "Amendment 0001 signed - FICTIONAL.pdf", tiny_pdf("Amendment 0001 stand-in", ["Acknowledged by Dana Reyes, President (fictional)"])); ui.attach(am[1], "Amendment 0002 signed - FICTIONAL.pdf", tiny_pdf("Amendment 0002 stand-in", ["Acknowledged by Dana Reyes, President (fictional)"]))
        if ui.pg.query_selector('[data-pkmode="volumes"]'): ui.pg.check('[data-pkmode="volumes"]'); ui.pg.wait_for_timeout(1300)
        ui.shot("p2-package", True)
        ui.tab("review"); ui.shot("p2-readiness", True)
        ready = ui.pg.evaluate("() => PDX().readiness.ready")
        open_items = ui.pg.evaluate("() => PDX().readiness.groups.filter(g=>g.mandatory).flatMap(g=>g.items.map(i=>g.label+': '+i.text))")
        log("example 2 ready", ready, json.dumps(open_items)[:1500]); log("estimate", json.dumps(ui.pg.evaluate("() => PDX().format.estimate")))
        ui.tab("export"); ui.shot("p2-export", True)
        if ready:
            fin = ui.download("docx-final", "2-complete-proposal.docx"); ui.print_pdf(pid, tok1, "2-complete-proposal-print.pdf", final=True)
            ui.tab("pack"); ui.package(True, "2-complete-package.zip"); ui.tab("export")
            ui.pg.set_input_files("[data-pchkfile]", os.path.join(out, "2-complete-proposal-print.pdf")); ui.pg.wait_for_selector("#fchk", timeout=20000); ui.shot("p2-check-pdf", True); log("check pdf", ui.pg.inner_text("#fchk"))
            ui.pg.set_input_files("[data-pchkfile]", fin); ui.pg.wait_for_timeout(1500); log("check docx", ui.pg.inner_text("#fchk"))
        items = ui.pg.evaluate("() => PDX().req.items.filter(i=>i.source!=='missing').length")
        EFF = {"automated_run_seconds": round(time.time() - t0), "counts": ui.eff.d, "requirements_read_from_solicitation": items, "words_drafted_by_the_app": det, "simulated_ai_words": 0,
               "external_left": ui.pg.evaluate("() => PDX().pack.rows.filter(r=>r.state==='separate').map(r=>r.name)")}
        json.dump(EFF, open(os.path.join(out, "effort.json"), "w"), indent=1); log("effort", json.dumps(EFF))
        # ---------- 3. simple quote
        pid = ui.start_proposal(ids1[HVAC_RFQ["title"]])
        ui.shot("p3-requirements", True)
        ui.tab("work")
        keys = ui.pg.evaluate("() => P.pdraft.sections.filter(s=>s.included!==false).map(s=>[s.key,s.title])")
        log("quote sections", keys)
        keys = sorted(keys, key=lambda k: k[0] != "pricing")          # price first, so the letter can state the total
        for key, title in keys:
            ui.section(key); ui.answer(QUOTE_ANSWERS)
            if key == "pricing": ui.price(QUOTE_PRICE)
            ui.draft(); left = ui.resolve()
            if left: log("quote leftover", title, left)
            ui.reviewed()
        ui.save()
        ui.tab("req")
        for cb in ui.pg.query_selector_all("[data-pform],[data-psig],[data-pack],[data-patt]"):
            if not cb.is_checked(): cb.check(); ui.pg.wait_for_timeout(60)
        ui.save(); ui.tab("pack"); ui.shot("p3-package", True)
        ui.tab("review"); ui.shot("p3-readiness", True)
        ready3 = ui.pg.evaluate("() => P.prop[S.viewArg].readiness.ready")
        log("example 3 ready", ready3, json.dumps(ui.pg.evaluate("() => P.prop[S.viewArg].readiness.groups.filter(g=>g.mandatory).flatMap(g=>g.items.map(i=>i.text))"))[:800])
        ui.tab("export")
        if ready3: ui.download("docx-final", "3-simple-quote.docx"); ui.print_pdf(pid, tok1, "3-simple-quote-print.pdf", final=True)
        else: ui.download("docx", "3-simple-quote-working-draft.docx")
        # phone check of the workspace
        ui.pg.set_viewport_size({"width": 375, "height": 812}); ui.tab("work"); ui.shot("p3-phone-work", True); ui.tab("pack"); ui.shot("p3-phone-package", True); ui.tab("review"); ui.shot("p3-phone-readiness", True); ui.tab("export"); ui.shot("p3-phone-export", True)
        log("page errors", ui.errs)
        ui.b.close()
    json.dump({"log": LOG, "accounts": {"atlantic": e1, "harbor": e2}}, open(os.path.join(out, "demo_log.json"), "w"), indent=1)


if __name__ == "__main__":
    base, out = sys.argv[1], sys.argv[2]
    proc = None
    if base == "local": base, proc = start_local()
    try: run(base, out)
    finally:
        if proc: proc.terminate()
