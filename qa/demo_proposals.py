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

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); BE = os.path.join(ROOT, "backend")
sys.path.insert(0, os.path.join(BE, "tests"))
from fixtures_solicitations import ROOF_RFP, ROOF_RFP_TEXT, HVAC_RFQ, HVAC_RFQ_TEXT
from playwright.sync_api import sync_playwright
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
LOG = []
def log(*a): LOG.append(" ".join(str(x) for x in a)); print(*a, flush=True)

ATLANTIC = {"name": "Atlantic Mechanical & Construction (fictional)", "naics": ["236220", "238220", "238160"], "services": ["HVAC", "commercial renovation", "roofing"],
            "regions": ["VA", "MD", "DC"], "bonding_capacity": 2_000_000, "aggregate_bonding": 6_000_000, "uei": "ATLMC4K7Q2N8", "cage_code": "9ZX41",
            "small_business": True, "website": "atlanticmc.example", "business_zip": "23502"}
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
    "duration": "95", "phases": "submittals and mobilization, 15 days; east wing roof, 35 days; west wing roof, 35 days; closeout, 10 days",
    "long_lead": "TPO membrane and tapered insulation, about 4 weeks after submittal approval",
    "safety_lead": "Luis Ortega, Safety Manager (fictional)",
    "hazards": "fall hazards at roof edges, controlled with guardrail and warning lines; crane lifts under a lift plan; asbestos mastic at curbs abated by a licensed subcontractor before our work",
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


class UI:
    def __init__(self, pw, base, out, width=1366):
        self.b = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        self.base = base; self.out = out; self.errs = []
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
        pg.click("#panel .pf [data-propstart]"); pg.wait_for_selector(".steps", timeout=20000); pg.wait_for_timeout(600)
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
                n += 1
        return n
    def draft(self, how="draft"):
        pg = self.pg; pg.click(f'[data-pdraft="{how}"]'); pg.wait_for_selector("#pcand", timeout=20000)
        btn = "[data-pcand='use']" if pg.is_visible("[data-pcand='use']") else "[data-pcand='append']"
        pg.click(btn); pg.wait_for_timeout(1200)
    def resolve(self, leave_out_add=True):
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
                    if b: b.click(); done = True; break
                if done: break
                b = mk.query_selector("[data-mka='drop']")
                if b and leave_out_add and ("optional" in txt.lower()):
                    b.click(); done = True; break
                left.append(txt.split("\n")[1] if "\n" in txt else txt)
            if not done: break
            pg.wait_for_timeout(150)
        return left
    def reviewed(self):
        pg = self.pg
        if not pg.is_checked("[data-previewed]"): pg.check("[data-previewed]"); pg.wait_for_timeout(900)
    def save(self): self.pg.click(".acts [data-psave]"); self.pg.wait_for_timeout(1200)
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
    for r in PP: httpx.post(base + "/api/past-performance", headers=h1, json=r, timeout=30).raise_for_status()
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
        ui.section("cover"); ui.draft()
        ui.save(); ui.shot("p1-workspace", True)
        ui.tab("review"); ui.shot("p1-readiness", True)
        ui.tab("export"); ui.download("docx", "1-incomplete-working-draft.docx"); ui.print_pdf(pid, tok2, "1-incomplete-working-draft-print.pdf")
        log("example 1 readiness", ui.pg.evaluate("() => P.prop[S.viewArg].readiness.blocking"), "open items")
        ui.b.close()
        # ---------- 2. complete proposal
        ui = UI(pw, base, out); ui.login(e1, p1)
        pid = ui.start_proposal(ids1[ROOF_RFP["title"]])
        ui.tab("work")
        keys = ui.pg.evaluate("() => P.pdraft.sections.filter(s=>s.included!==false).map(s=>[s.key,s.title])")
        log("roof sections", keys)
        leftover = {}
        for key, title in keys:
            ui.section(key)
            ui.answer(ROOF_ANSWERS)
            if "price" in key or key == "pricing":
                for i, l in enumerate(ROOF_PRICE):
                    ui.pg.click("[data-pladd]"); ui.pg.wait_for_timeout(150)
                    for k, v in l.items(): ui.pg.fill(f'[data-pl="{i}"][data-plk="{k}"]', v)
                ui.save()
            if "past_performance" in key:
                for i in range(len(PP)):
                    opts = ui.pg.eval_on_selector_all("[data-pinsert] option[value^='pp:']", "els => els.map(e => e.value)")
                    ui.pg.select_option("[data-pinsert]", opts[i]); ui.pg.wait_for_timeout(700)
            else:
                ui.draft()
            left = ui.resolve()
            if key == "understanding":
                ui.pg.fill("#pedit", ui.pg.input_value("#pedit") + "\n\nThe main risks are keeping an occupied building dry during tear-off and lifting materials safely over an active parking lot. "
                           "We limit each day's tear-off to what we can make watertight the same day and lift only under an approved lift plan with the lot closed below.")
            if left: leftover[title] = left
            ui.reviewed()
        ui.save()
        if leftover: log("items not auto-resolved", json.dumps(leftover)[:800])
        ui.shot("p2-workspace", True)
        ui.tab("req")
        for cb in ui.pg.query_selector_all("[data-pform],[data-psig],[data-pack],[data-patt]"):
            if not cb.is_checked(): cb.check(); ui.pg.wait_for_timeout(60)
        ui.save(); ui.shot("p2-requirements", True)
        ui.tab("review"); ui.shot("p2-readiness", True)
        ready = ui.pg.evaluate("() => P.prop[S.viewArg].readiness.ready")
        open_items = ui.pg.evaluate("() => P.prop[S.viewArg].readiness.groups.filter(g=>g.mandatory).flatMap(g=>g.items.map(i=>g.label+': '+i.text))")
        log("example 2 ready", ready, json.dumps(open_items)[:1500])
        ui.tab("export"); ui.shot("p2-export")
        ui.download("docx", "2-complete-proposal-working-copy.docx")
        if ready:
            ui.download("docx-final", "2-complete-proposal.docx"); ui.print_pdf(pid, tok1, "2-complete-proposal-print.pdf", final=True)
        # ---------- 3. simple quote
        pid = ui.start_proposal(ids1[HVAC_RFQ["title"]])
        ui.shot("p3-requirements", True)
        ui.tab("work")
        keys = ui.pg.evaluate("() => P.pdraft.sections.filter(s=>s.included!==false).map(s=>[s.key,s.title])")
        log("quote sections", keys)
        keys = sorted(keys, key=lambda k: k[0] != "pricing")          # price first, so the letter can state the total
        for key, title in keys:
            ui.section(key); ui.answer(QUOTE_ANSWERS)
            if key == "pricing":
                for i, l in enumerate(QUOTE_PRICE):
                    ui.pg.click("[data-pladd]"); ui.pg.wait_for_timeout(150)
                    for k, v in l.items(): ui.pg.fill(f'[data-pl="{i}"][data-plk="{k}"]', v)
                ui.save()
            ui.draft(); left = ui.resolve()
            if left: log("quote leftover", title, left)
            ui.reviewed()
        ui.save()
        ui.tab("req")
        for cb in ui.pg.query_selector_all("[data-pform],[data-psig],[data-pack],[data-patt]"):
            if not cb.is_checked(): cb.check(); ui.pg.wait_for_timeout(60)
        ui.save()
        ui.tab("review"); ui.shot("p3-readiness", True)
        ready3 = ui.pg.evaluate("() => P.prop[S.viewArg].readiness.ready")
        log("example 3 ready", ready3, json.dumps(ui.pg.evaluate("() => P.prop[S.viewArg].readiness.groups.filter(g=>g.mandatory).flatMap(g=>g.items.map(i=>i.text))"))[:800])
        ui.tab("export")
        if ready3: ui.download("docx-final", "3-simple-quote.docx"); ui.print_pdf(pid, tok1, "3-simple-quote-print.pdf", final=True)
        else: ui.download("docx", "3-simple-quote-working-draft.docx")
        # phone check of the workspace
        ui.pg.set_viewport_size({"width": 375, "height": 812}); ui.tab("work"); ui.shot("p3-phone-work", True); ui.tab("export"); ui.shot("p3-phone-export", True)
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
