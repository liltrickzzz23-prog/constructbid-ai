"""The customer discovery demonstration, through the real application's own screens, on this machine only. python qa/contractor_demo.py <out dir> [desktop|phone]
Makes: a silent screen recording, numbered screenshots, the finished Word file, its PDF print view and the ZIP package, and results.json with what the app said at each step."""
import os, sys, re, json, time, uuid, csv, io, tempfile, subprocess, socket, zipfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); BE = os.path.dirname(HERE); sys.path[:0] = [HERE, BE, os.path.join(BE, "tests")]
ARGV = sys.argv[:]; sys.argv = [sys.argv[0], 'local', sys.argv[1]]  # the shared helpers read their own arguments on import
import httpx, demo_proposals as DP, four_scenarios as FS, demo_contractor_docs as M
sys.argv = ARGV
from playwright.sync_api import sync_playwright
OUT = sys.argv[1]; PHONE = len(sys.argv) > 2 and sys.argv[2] == "phone"; R = {"steps": [], "checks": []}; T0 = [0]
SLOW = float(os.environ.get("DEMO_PACE", "1"))
def ok(n, c, d=""): R["checks"].append([n, bool(c), str(d)[:300]]); print("PASS" if c else "FAIL", n, "" if c else str(d)[:400], flush=True)
def server():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); db = os.path.join(tempfile.mkdtemp(), "demo.db")
    e = {k: v for k, v in os.environ.items() if not k.startswith(("STRIPE", "SAM_", "ANTHROPIC", "RESEND", "PREVIEW", "COPY_", "PROPOSAL_AI", "SKIP_"))}
    e.update(DATABASE_URL="sqlite:///" + db, JWT_SECRET=uuid.uuid4().hex * 2, CUSTOMER_EMAIL_MODE="off", DISABLE_BACKGROUND_JOBS="1", SAM_EXTRACT_URL="http://127.0.0.1:9/none", ATTACHMENTS_PROTOTYPE="1", PYTHONPATH=BE)
    code = """
import csv,tempfile,sys
sys.path[:0]=['qa','tests']
from app import database as DB, sync as SY   # before the test helper, which points at its own database
import test_sync as TS, demo_contractor_docs as M
DB.init_db(); se=DB.SessionLocal(); f=tempfile.mktemp(suffix='.csv'); w=csv.DictWriter(open(f,'w',newline='',encoding='cp1252',errors='replace'),fieldnames=TS.EXTRACT_HEADER); w.writeheader()
import hashlib
for sol,title,na,city,st,z,sa,due,typ,text,ag in M.NOTICES:
    r=TS._row(hashlib.md5(sol.encode()).hexdigest(),sol,title,typ=typ,naics=na,due=due.isoformat()+'T14:00:00-05:00',desc=text,state=st,dept=ag,office='EXAMPLE CONTRACTING OFFICE (FICTIONAL)')
    r.update(PopCity=city,PopState=st,PopZip=z,SetASideCode=sa,SetASide={'SBA':'Total Small Business Set-Aside (FAR 19.5)','SDVOSBC':'Service-Disabled Veteran-Owned Small Business (SDVOSB) Set-Aside (FAR 19.14)','8A':'8(a) Set-Aside (FAR 19.8)'}.get(sa,''),PostedDate=(M.D(-18 if sol==M.SOL else -3)).isoformat(),ClassificationCode='Z2DB' if na=='236220' else 'Z2JZ',PrimaryContactFullname='Jordan Lee (fictional)',PrimaryContactEmail='contracting@example.gov',Link=''); w.writerow(r)
import gc; del w; gc.collect(); c=SY.import_extract_file(se,f); print(c)
from datetime import datetime as DT
se.add(DB.SyncRun(id='demo-import',kind='extract',trigger='scheduled',status='success',started_at=DT.utcnow(),finished_at=DT.utcnow(),counts=c)); se.commit()
"""
    print(subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=BE, env=e, capture_output=True, text=True).stdout[-300:])
    p = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=BE, env=e, stdout=open("/tmp/demo_server.log", "w"), stderr=subprocess.STDOUT); base = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            if httpx.get(base + "/app", timeout=1).status_code == 200: break
        except Exception: pass
        time.sleep(.4)
    return base, p
CAP = """t=>{ let b=document.getElementById('demoCap'); if(!b){ b=document.createElement('div'); b.id='demoCap'; b.style.cssText='position:fixed;left:0;right:0;bottom:0;z-index:99999;background:#14181d;color:#fff;font:600 17px/1.35 system-ui,sans-serif;padding:11px 20px;text-align:center;pointer-events:none'; document.body.appendChild(b); } b.textContent=t; b.style.display=t?'block':'none'; }"""
def go():
    os.makedirs(OUT, exist_ok=True); base, srv = server(); DP.log = lambda *a: None
    try:
        with sync_playwright() as pw:
            ui = FS.S.__new__(FS.S); ui.b = pw.chromium.launch(executable_path=DP.CHROME, args=["--no-sandbox"]); ui.base = base; ui.out = OUT; ui.errs = []; ui.eff = DP.Effort(); vp = {"width": 390, "height": 844} if PHONE else {"width": 1280, "height": 800}
            cx = ui.b.new_context(viewport=vp, accept_downloads=True, has_touch=PHONE, device_scale_factor=1, **({} if PHONE else {"record_video_dir": OUT + "/_v", "record_video_size": vp})); pg = ui.pg = cx.new_page()
            pg.on("pageerror", lambda e: ui.errs.append(str(e)[:200])); pg.on("dialog", lambda d: d.accept()); pg.on("response", lambda r: r.status >= 500 and "past-winners" not in r.url and "recompetes" not in r.url and ui.errs.append(f"{r.status} {r.url[-60:]}"))
            for u in ("**/past-winners*", "**/api/recompetes?*"): pg.route(u, lambda r: r.fulfill(status=503, content_type="application/json", body='{"detail":"Award records are unavailable right now."}'))
            pg.route("**/analyze*", lambda r: r.fulfill(status=200, content_type="application/json", body='{"rec":null,"public":null,"company":null,"ai_unavailable":"demo"}'))
            n = [0]; T0[0] = time.time()
            def cap(t): pg.evaluate(CAP, t)
            def step(name, text, hold=2.2, full=False, shot=True):
                """One beat of the demonstration: a caption for the recording, a clean screenshot without it."""
                R["steps"].append([round(time.time() - T0[0], 1), name, text]); pg.wait_for_timeout(250)
                if shot: n[0] += 1; cap(""); pg.screenshot(path=f"{OUT}/{n[0]:02d}-{name}.png", full_page=full); w = pg.evaluate("() => document.documentElement.scrollWidth - innerWidth"); ok(f"fits the screen: {name}", w <= 0, w)
                cap(text); pg.wait_for_timeout(int(hold * 1000 * SLOW))
            def at(sel, text=None):
                l = pg.locator(sel).first; l.scroll_into_view_if_needed(timeout=8000); pg.wait_for_timeout(250); return l
            # 1. onboarding
            pg.goto(base + "/app"); pg.wait_for_timeout(700); b = pg.query_selector("[data-auth=signup]"); b and b.click(); pg.wait_for_selector("#signupForm"); cap("1. A fictional contractor signs up. Everything in this recording is made up.")
            pg.fill("input[name=name]", "Renee Alvarez"); pg.fill("input[name=company]", M.CO["name"]); pg.fill("input[name=email]", "renee@patuxentcrest.example"); pg.fill("#suPw", "demo-" + uuid.uuid4().hex[:12]); pg.wait_for_timeout(int(900 * SLOW)); pg.click("#signupForm button.btn.primary"); pg.wait_for_selector(".obwrap h2", timeout=60000); pg.wait_for_timeout(700)
            co = M.CO; i = 0
            while i < 9 and not pg.query_selector("[data-obfinish]"):
                i += 1; pg.wait_for_function("() => document.querySelector('[data-obfinish]') || document.querySelector('[data-obnext]')", timeout=60000)
                if pg.query_selector("[data-obfinish]"): break
                for t in co["trades"]:
                    q = pg.locator(f"[data-obtrade]:has-text('{t}'), label:has([data-obtrade]):has-text('{t}')"); 
                    if q.count() and "on" not in (q.first.get_attribute("class") or ""): q.first.click(); pg.wait_for_timeout(150)
                if pg.query_selector("#obServices"): pg.fill("#obServices", co["services"])
                for s in co["states"]:
                    q = pg.query_selector(f'[data-obstate="{s}"]')
                    if q and "on" not in (q.get_attribute("class") or "") and q.get_attribute("aria-pressed") != "true": q.click(); pg.wait_for_timeout(120)
                if pg.query_selector("#obZip"): pg.fill("#obZip", co["zip"]); pg.select_option("#obRadius", co["radius"])
                if pg.query_selector('[data-obset="role"]'): pg.click('[data-obset="role"][data-v="prime"]')
                if pg.query_selector('[data-obset="bondMode"]'): pg.click('[data-obset="bondMode"][data-v="have"]'); pg.wait_for_timeout(200); pg.fill("#obBond", co["bond"]); pg.fill("#obAgg", co["agg"])
                if pg.query_selector('[data-obset="small"]'): pg.click('[data-obset="small"][data-v="yes"]')
                if pg.query_selector('[data-obset="certMode"]'): pg.click('[data-obset="certMode"][data-v="unknown"]')
                step(f"setup-{i}", ["1. Setup asks what you build.", "1. Where you work.", "1. What you can bond.", "1. Your size and certifications. “Not sure” is a fine answer."][min(i - 1, 3)], 1.6); pg.click("[data-obnext]"); pg.wait_for_timeout(900)
            pg.wait_for_selector("[data-obfinish]", timeout=30000); step("setup-done", "1. That's the whole setup.", 1.2); pg.click("[data-obfinish]"); pg.wait_for_function("() => S.loaded", timeout=60000)
            H = {"Authorization": "Bearer " + pg.evaluate("() => localStorage.getItem('cb_token')")}; api = lambda m, u, **q: httpx.request(m, base + u, headers=H, timeout=60, **q)
            for _ in range(40):
                if len(api("GET", "/api/opportunities").json()) >= 8: break
                time.sleep(.5)
            r_ = api("PUT", "/api/company", json={"uei": "FICTIONAL0X1", "cage": "0FIC0", "address": "0000 Example Road, Laurel, MD 20707 (fictional)", "phone": "301-555-0148"}); R["company"] = r_.status_code
            # earlier jobs are in the library before the demo starts
            ui.add_pp(M.PP); pg.evaluate("() => { S.loaded=false; S._loading=false; go('today') }"); pg.wait_for_function("() => S.loaded", timeout=60000); pg.wait_for_timeout(900)
            step("today", "2. Today: what fits, what's due and what to do first.", 3); pg.evaluate("() => go('opps')"); pg.wait_for_timeout(900); step("opportunities", "2. Jobs in your trades and area, sorted by fit. Each says why.", 3)
            L = api("GET", "/api/opportunities").json(); by = {o["title"]: o["id"] for o in L}; R["list"] = pg.evaluate("() => OPPS().map(x=>[x.title,x.rec&&x.rec.key,x.rec&&x.rec.label,bucket(x)])")
            def open_(frag, tab="all"): i = next(v for k, v in by.items() if frag in k); pg.evaluate("a => { go('opps',{tab:a[1]}); openOpp(a[0]) }", [i, tab]); pg.wait_for_selector("#panel .decision", timeout=30000); pg.wait_for_function("i => S.intel[i] && !S.intel[i].loading", arg=i, timeout=60000); pg.wait_for_timeout(700); return i
            oid = open_("Renovate Clinic Wing"); R["strong"] = pg.inner_text("#panel .decision")[:1500]; step("strong-match", "3. A strong match: right trade, about 14 miles away, inside the bonding limit.", 4)
            i = open_("Dental Clinic"); R["eligibility"] = pg.inner_text("#panel .decision")[:1500]; step("eligibility-question", "4. Set aside for veteran-owned firms. Not “no”: a question only you can answer.", 4)
            i = open_("Hospital Mechanical"); R["decline"] = pg.inner_text("#panel .decision")[:1500]; step("decline", "5. Needs $30 million in bonding. It says so before you open a single document.", 3.5); pg.evaluate("i => setStatus(i,'passed')", i); pg.wait_for_timeout(900)
            # 6-9. the solicitation and its papers
            oid = open_("Renovate Clinic Wing"); pg.evaluate("() => jumpPsec('dates')"); pg.wait_for_timeout(600); step("dates-from-notice", "6. Dates read from the notice, each with the sentence it came from.", 3)
            pg.evaluate("i => setStatus(i,'pursuing')", oid); pg.wait_for_timeout(1100); pg.evaluate("i => { go('opps',{tab:'pursuing'}); openOpp(i) }", oid); pg.wait_for_selector("[data-atup]", state="attached", timeout=20000); pg.wait_for_timeout(1100); pg.evaluate("() => jumpPsec('docs')"); pg.wait_for_timeout(500)
            cap("8. Add the solicitation, the work statement, the price schedule and the amendment.")
            with pg.expect_file_chooser() as fc: pg.click("label:has([data-atup])")
            fc.value.set_files([{"name": a, "mimeType": b, "buffer": f()} for a, b, f in M.FILES]); pg.wait_for_function("i => S.att[i] && !S.att[i].up", arg=oid, timeout=120000); pg.wait_for_timeout(1500); pg.evaluate("() => jumpPsec('docs')"); pg.wait_for_timeout(700)
            step("documents", "8. What it found in each file, with the page. It also says what it couldn't read.", 4); R["documents"] = pg.inner_text(".attb")[:4000]
            tp = pg.query_selector(".cst, [data-ctl]"); tp and tp.scroll_into_view_if_needed(); pg.wait_for_timeout(400); step("amendment", "9. The amendment moved the due date. The app shows both and asks which one controls.", 4.5)
            ch = api("GET", f"/api/opportunities/{oid}/changes").json(); R["changes"] = [[t["label"], [[s["label"], s["value"]] for s in t["says"]]] for t in ch.get("topics", [])]
            for _ in range(8):
                todo = pg.evaluate("""() => { for(const li of document.querySelectorAll('#panel li')){ const r=[...li.querySelectorAll('input[data-ctl]')]; if(r.length&&!r.some(x=>x.checked)){ const am=r.find(x=>/Amendment/i.test(x.closest('label').innerText))||r[0]; return `[data-ctl="${am.dataset.ctl}"][data-doc="${am.dataset.doc}"][data-val="${CSS.escape(am.dataset.val)}"]`; } } return null }""")
                if not todo: break
                pg.evaluate("s => document.querySelector(s).click()", todo); pg.wait_for_timeout(900)
            for c_ in pg.evaluate("() => [...document.querySelectorAll('[data-atrev]')].map(x=>x.dataset.atrev)"): q = pg.query_selector(f'[data-atrev="{c_}"]:not(:checked)'); q and q.evaluate("e => e.click()"); pg.wait_for_timeout(700)
            step("amendment-settled", "9. You decide: the amendment controls. Nothing was changed behind your back.", 3)
            # 11-13. the proposal
            pg.evaluate("i => { go('opps',{tab:'pursuing'}); openOpp(i) }", oid); pg.wait_for_selector("#panel .pf [data-propstart]", timeout=20000); pg.click("#panel .pf [data-propstart]"); pg.wait_for_selector("nav.steps", timeout=20000); pg.wait_for_timeout(900); pid = pg.evaluate("() => S.viewArg")
            step("proposal-requirements", "11. Start a proposal. Every requirement is listed with its source.", 3.5)
            for cb in pg.query_selector_all("[data-pack]"): cb.is_checked() or cb.check()          # the amendment is acknowledged with the offer
            ui.save(); ui.tab("work"); ui.include("staffing", "compliance"); ui.save(); cap("12. Short questions, in your words. Earlier jobs and company answers are reused.")
            ui.fill(M.ANS, M.PRICE); ui.section(next(k for k, t in ui.sections() if "past" in k)); step("past-performance", "12. Two earlier jobs, typed once, reused here.", 3); ui.section(next(k for k, t in ui.sections() if "pric" in k or "price" in t.lower())); step("pricing", "13. Your price lines. The app adds them up and never fills in a price.", 3); R["left"] = ui.finish_sections(); k_ = next(k for k, t in ui.sections() if "technical" in k); ui.section(k_); step("writing", "12. A draft made from your own answers. You edit it, you own it.", 3)
            for _ in range(3): pg.reload(); pg.wait_for_selector("nav.steps", timeout=30000); pg.wait_for_timeout(800); break
            ok("saved work survives a refresh", len(api("GET", f"/api/proposals/{pid}").json()["price_lines"]) == 2); ui.tab("pack")
            for a, nm in pg.evaluate("() => PDX().pack.rows.filter(r=>!r.id.startsWith('amend_')).map(r=>[r.id,r.name])"): ui.attach(a, f"{nm.split(' (')[0]} signed - FICTIONAL.pdf", FS.FORM(nm + " stand-in")); ui.status(a, "signed")
            ui.eligibility(); ui.tab("review"); R["before_fix"] = ui.state(); pg.evaluate("() => scrollTo(0,0)"); step("caught", "14. It stops you: the text promises a unit price for hidden ductwork. No price line has it.", 5); ok("the missing price line is caught", any("ductwork" in x.lower() and "unit price" in x.lower() for x in R["before_fix"]["open"]), R["before_fix"]["open"]); ok("final files are locked until it's fixed", api("GET", f"/api/proposals/{pid}/export.docx?final=1").status_code == 409)
            ui.tab("work"); ui.section(next(k for k, t in ui.sections() if "pric" in k or "price" in t.lower())); m = pg.evaluate("() => P.pdraft.price_lines.length"); pg.click("[data-pladd]"); pg.wait_for_timeout(200)
            for a, v in M.PRICE3.items(): pg.fill(f'[data-pl="{m}"][data-plk="{a}"]', v)
            ui.save(); step("fixed", "15. Add the line. It's item 0003 from the amendment.", 3); ui.section(k_)
            for k, t in ui.sections():
                if k in ("cover",) or "pric" in k or "price" in t.lower() or k == "compliance": ui.section(k); pg.fill("#pedit", ""); ui.draft("draft"); ui.resolve(); ui.reviewed()
            ui.finish_sections(); ui.tab("review"); pg.evaluate("() => scrollTo(0,0)"); step("compare", "15. Then read each requirement next to your own words. This check is yours.", 4.5)
            for _ in range(60):
                b = pg.query_selector(".xf [data-pconfirm]")
                if not b: break
                R.setdefault("confirmed", []).append(b.evaluate("e => e.closest('.xcmp') ? 'compared' : e.closest('.xf').querySelector('b').textContent")); b.evaluate("e => e.click()"); pg.wait_for_timeout(700)
            R["after"] = ui.state(); ok("nothing is left before export", R["after"]["ready"], R["after"]["open"]); pg.evaluate("() => scrollTo(0,0)"); step("ready", "16. Ready for you to submit. It never says “compliant”, because it can't know that.", 4)
            ui.tab("export"); f = ui.download("docx-final", "Finished proposal (fictional).docx"); step("export", "16. Download the Word file.", 2); ui.tab("pack"); step("package", "17. The package: what's in it, what goes separately, what's still yours to do.", 3.5); z = ui.package(True, "Submission package (fictional).zip"); R["zip"] = zipfile.ZipFile(z).namelist()
            pg.evaluate("() => go('pipe')"); pg.wait_for_timeout(1000); step("pipeline", "18. The pipeline: what you're pursuing, what you passed on, what's due next.", 3.5); cap("Recorded from the working product on a private test copy. The company, job and documents are fictional."); pg.wait_for_timeout(int(2500 * SLOW)); R["seconds"] = round(time.time() - T0[0]); ok("no errors on any page", not ui.errs, ui.errs[:5])
            R["effort"] = ui.eff.d; tok = H; v = pg.video; cx.close()
            if v: shutil.move(v.path(), OUT + "/recording.webm"); shutil.rmtree(OUT + "/_v", ignore_errors=True)
            ui.b.close()
    finally: srv.terminate(); json.dump(R, open(OUT + "/results.json", "w"), indent=1)
    print("DONE", sum(c for _, c, _ in R["checks"]), "passed", sum(not c for _, c, _ in R["checks"]), "failed", R.get("seconds"))
go()
