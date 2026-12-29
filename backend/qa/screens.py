"""Screenshots and layout checks of the walkthrough company and of setup for four contractor types.
python qa/screens.py <out dir>   (local server, throwaway database, fictional data)"""
import os, sys, json, time, socket, subprocess, tempfile, uuid
HERE = os.path.dirname(os.path.abspath(__file__)); BE = os.path.dirname(HERE); sys.path[:0] = [HERE, BE]
import httpx
from playwright.sync_api import sync_playwright
from demo_proposals import CHROME
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True); ONLY = set(sys.argv[2].split(",")) if len(sys.argv) > 2 else None
WIDTHS = {320: 640, 375: 812, 390: 844, 430: 932, 768: 1024, 1024: 768, 1280: 860, 1440: 900, 1920: 1080}
if os.environ.get('SHOT_WIDTHS'): WIDTHS = {int(x): WIDTHS[int(x)] for x in os.environ['SHOT_WIDTHS'].split(',')}
want = lambda k: ONLY is None or k in ONLY
db = os.path.join(tempfile.mkdtemp(), "s.db"); E = {k: v for k, v in os.environ.items() if not k.startswith(("STRIPE", "SAM_", "ANTHROPIC", "RESEND", "PREVIEW", "COPY_", "PROPOSAL_AI"))}
E.update(DATABASE_URL="sqlite:///" + db, JWT_SECRET="demo-secret-local", CUSTOMER_EMAIL_MODE="off", DISABLE_SCHEDULER="1", SKIP_BACKGROUND_MATCH="1", PYTHONPATH=BE)
r = subprocess.run([sys.executable, "-W", "ignore", "-m", "scripts.founder_demo", "local"], cwd=BE, env=E, capture_output=True, text=True); assert "[FOUNDER] done" in r.stdout, r.stdout[-1500:] + r.stderr[-1500:]
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); base = f"http://127.0.0.1:{port}"
srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=BE, env=E, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
for _ in range(60):
    try:
        if httpx.get(base + "/app", timeout=1).status_code == 200: break
    except Exception: pass
    time.sleep(.5)
BAD = []
CHECK = """() => { const o=document.documentElement.scrollWidth-innerWidth; const vis=e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&getComputedStyle(e).visibility!=='hidden'};
 const small=innerWidth<=430?[...document.querySelectorAll('main button, main select, main input:not([type=checkbox]):not([type=radio]):not([type=file]), #panel button')].filter(e=>vis(e)&&!e.classList.contains('linkbtn')&&!e.closest('.cal,.stgrid,.search,.cell')&&!/^(cev|t)\\b/.test(e.className)&&e.getBoundingClientRect().height<32).map(e=>(e.className||e.tagName)+':'+Math.round(e.getBoundingClientRect().height)+':'+(e.innerText||'').slice(0,20)):[];
 return {o, small:[...new Set(small)].slice(0,6)} }"""
def check(pg, name):
    c = pg.evaluate(CHECK)
    if c["o"] > 0 or c["small"]: BAD.append((name, c))
def shot(pg, name, full=True): pg.screenshot(path=os.path.join(OUT, name + ".png"), full_page=full); check(pg, name)
def login(b, w, h, email, pw, dark=False):
    c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 600 else 1, color_scheme="dark" if dark else "light", has_touch=w < 600, accept_downloads=True); pg = c.new_page()
    pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); pg.on("dialog", lambda d: d.accept())
    pg.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(base) else rt.abort())
    pg.goto(base + "/app"); pg.fill("#loginForm input[name=email]", email); pg.fill("#loginForm input[name=password]", pw); pg.press("#loginForm input[name=password]", "Enter")
    pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=60000); pg.wait_for_timeout(900)
    if dark: pg.evaluate("() => setTheme('dark')"); pg.wait_for_timeout(300)
    return pg
TYPES = {"A Atlantic": dict(name="Atlantic Mechanical & Construction (fictional)", trades=["HVAC", "Roofing", "General building construction"], svc="commercial renovation, rooftop unit replacement", st=["VA", "MD", "DC"], zip="23502", radius="250", role="both", mn="100,000", mx="5,000,000", bond=("have", "2,000,000", "6,000,000"), small="yes", cert="none"),
         "B Blue Ridge Roofing": dict(name="Blue Ridge Roofing Specialists (fictional)", trades=["Roofing"], svc="low-slope roof replacement, roof repair", st=["VA"], zip="22801", radius="150", role="prime", mn="25,000", mx="350,000", bond=("have", "350,000", ""), small="yes", cert="none"),
         "C Chesapeake": dict(name="Chesapeake Federal Builders (fictional)", trades=["General building construction", "HVAC", "Roofing"], svc="design-build, commercial renovation", st=["VA", "MD", "DC", "PA", "DE"], zip="21201", radius="", role="prime", mn="1,000,000", mx="15,000,000", bond=("have", "15,000,000", "40,000,000"), small="yes", cert="HUBZone"),
         "D Dominion": dict(name="Dominion Start Construction (fictional)", trades=["General building construction"], svc="", st=["VA"], zip="", radius="", role="", mn="", mx="", bond=("unknown", "", ""), small="unknown", cert="unknown")}
def onboard(b, key, t, w=1280, h=860, shots=True):
    email = f"ob-{uuid.uuid4().hex[:6]}@example.com"; httpx.post(base + "/api/signup", json={"email": email, "password": "ob-password-1", "company_name": "My Company"}).raise_for_status()
    pg = login(b, w, h, email, "ob-password-1"); pg.evaluate("() => go('onboarding')"); pg.wait_for_selector("#obName", timeout=20000); tag = f"onboarding-{key.split()[0]}-{w}"; acts = 0
    def nx():
        pg.click("[data-obnext]"); pg.wait_for_timeout(700); m = pg.query_selector("#obMsg"); assert not (m and m.inner_text().strip()), m.inner_text()
    pg.fill("#obName", t["name"]); nx()
    for x in t["trades"]:
        pg.fill("#obQ", x.split()[0]); pg.wait_for_timeout(200); pg.click(f".obchip:has-text('{x.split()[0]}')"); acts += 2; pg.wait_for_timeout(100)
    pg.fill("#obQ", ""); pg.wait_for_timeout(200); pg.fill("#obServices", t["svc"]); shots and shot(pg, tag + "-1-work"); nx()
    for x in t["st"]: pg.click(f'[data-obstate="{x}"]'); acts += 1
    pg.fill("#obZip", t["zip"]); pg.select_option("#obRadius", t["radius"]); shots and shot(pg, tag + "-2-where"); nx()
    if t["role"]: pg.click(f'[data-obset="role"][data-v="{t["role"]}"]')
    pg.fill("#obMin", t["mn"]); pg.fill("#obMax", t["mx"]); pg.click(f'[data-obset="bondMode"][data-v="{t["bond"][0]}"]')
    if t["bond"][0] == "have": pg.fill("#obBond", t["bond"][1]); pg.fill("#obAgg", t["bond"][2])
    shots and shot(pg, tag + "-3-jobs"); nx()
    pg.click(f'[data-obset="small"][data-v="{t["small"]}"]'); c = t["cert"]; pg.click(f'[data-obset="certMode"][data-v="{c if c in ("none", "unknown") else "have"}"]')
    if c not in ("none", "unknown"): pg.check(f'[data-obcert="{c}"]')
    shots and shot(pg, tag + "-4-eligibility"); nx(); shots and shot(pg, tag + "-5-done")
    prof = pg.evaluate("() => P.company.co")
    # the same fictional inventory for every type, so the dashboards can be compared
    from sqlalchemy import create_engine, text as Q
    en = create_engine("sqlite:///" + db)
    with en.begin() as cx:
        cols = [r_[1] for r_ in cx.execute(Q("pragma table_info(opportunities)"))]; sel = ",".join("lower(hex(randomblob(6)))" if x == "id" else ":cid" if x == "company_id" else "'new'" if x == "status" else x for x in cols)
        cx.execute(Q(f"insert into opportunities ({','.join(cols)}) select {sel} from opportunities where company_id='co-demo-tidewater' and source='sam.gov' and status not in ('won','lost')"), {"cid": prof["id"]})
    pg.click("[data-obfinish]"); pg.wait_for_function("() => S.loaded && S.opps.length", timeout=30000); pg.wait_for_timeout(900); shots and shot(pg, f"dashboard-{key.split()[0]}-{w}")
    res = pg.evaluate("() => { const a=OPPS(); const c=counts(a); return {start:c.start,strong:c.strong,worth:c.worth,less:c.less,blocker:c.blocker,notfit:c.notfit,sub:c.sub,all:c.all,picks:bestPicks(a,5).map(x=>x.titleClean.slice(0,60))} }")
    print("[ONBOARD]", key, w, json.dumps({k: prof[k] for k in ("naics", "services", "regions", "bonding_capacity", "role_pref", "small_business", "certifications", "certs_confirmed", "profile_notes")})); print("   ", json.dumps(res), "errors", pg.errs, flush=True)
    if shots and w > 600: pg.evaluate("() => go('opps',{tab:'review'})"); pg.wait_for_timeout(500); pg.evaluate("()=>{S.rf='start';render()}"); pg.wait_for_timeout(300); shot(pg, f"startlist-{key.split()[0]}-{w}", False)
    pg.context.close()
try:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]); D = ("founder-demo@constructbid.invalid", "demo-local-password")
        if want("main"):
            for w, h in WIDTHS.items():
                for dark in (False, True):
                    pg = login(b, w, h, *D, dark=dark); t = f"{w}{'-dark' if dark else ''}"
                    for v in ("today", "opps", "pipe", "cal", "props", "library", "field", "insights", "notif", "recomp", "company", "settings"):
                        pg.evaluate(f"() => go('{v}')"); pg.wait_for_timeout(1100); shot(pg, f"{v}-{t}")
                    for nm, title in (("sam", "Repair Roof Leaks"), ("import", "School Gym"), ("blocker", "Barracks Complex"), ("elig", "Example VA Campus")):
                        pg.evaluate("t => openOpp(S.opps.find(o=>o.title.includes(t)).id)", title); pg.wait_for_timeout(1300); shot(pg, f"panel-{nm}-{t}", False)
                        ov = pg.evaluate("() => { const q=document.querySelector('#panel .scroll')||document.querySelector('#panel'); return q.scrollWidth-q.clientWidth }")
                        if ov > 0: BAD.append((f"panel-{nm}-{t}", {"panel overflow": ov}))
                        pg.evaluate("() => closePanel()"); pg.wait_for_timeout(250)
                    # the last thing on a page must not sit under the fixed bar at the bottom of a phone
                    for v in ("opps", "company", "settings", "library"):
                        pg.evaluate(f"() => go('{v}')"); pg.wait_for_timeout(700); pg.evaluate("() => scrollTo(0, document.documentElement.scrollHeight)"); pg.wait_for_timeout(200)
                        hid = pg.evaluate("() => { const n=document.querySelector('nav.tabbar'); if(!n||!n.offsetHeight) return 0; const top=n.getBoundingClientRect().top; const b=[...document.querySelectorAll('main button, main input, main a')].filter(e=>e.offsetHeight&&!e.closest('details:not([open])')&&!e.closest('nav,.savebar,[class*=sticky]')&&getComputedStyle(e).position!=='fixed'); return Math.max(0,...b.map(e=>e.getBoundingClientRect().bottom-top)) }")
                        if hid > 0: BAD.append((f"{v}-{t}", {"under the bottom bar": hid}))
                    ids = pg.evaluate("() => OPPS().filter(x=>!x.closed).slice(0,3).map(x=>x.id)"); pg.evaluate("a => { a.forEach(i=>toggleCmp(i)); go('compare') }", ids); pg.wait_for_timeout(900); shot(pg, f"compare-{t}"); pg.evaluate("a => a.forEach(i=>toggleCmp(i))", ids)
                    for nm, title in (("part", "Building 70"), ("done", "Outpatient Clinic")):
                        pid = pg.evaluate("t => S.props.find(x=>x.opportunity_title.includes(t)).id", title); pg.evaluate("i => { P.ptab='req'; go('proposal/'+i) }", pid); pg.wait_for_selector(".steps .step", timeout=20000); pg.wait_for_timeout(500)
                        for tab in ("req", "work", "pack", "review", "export"): pg.click(f'.steps [data-ptab="{tab}"]'); pg.wait_for_timeout(700); shot(pg, f"proposal-{nm}-{tab}-{t}")
                    if pg.errs: BAD.append((t, {"errors": pg.errs}))
                    pg.context.close(); print("[SCREENS]", t, flush=True)
        if want("public"):
            for w, h in WIDTHS.items():
                for dark in (False, True):
                    c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2 if w < 600 else 1, color_scheme="dark" if dark else "light", has_touch=w < 600); q = c.new_page(); t = f"{w}{'-dark' if dark else ''}"; q.route("**/*", lambda rt: rt.continue_() if rt.request.url.startswith(base) else rt.abort())
                    q.goto(base + "/"); q.wait_for_timeout(500); shot(q, f"landing-{t}"); q.goto(base + "/check"); q.wait_for_selector("[data-covtrade]", timeout=30000); q.wait_for_timeout(300); shot(q, f"market-{t}")
                    q.evaluate("() => { S.auth='signup'; render() }"); q.wait_for_selector("#signupForm"); shot(q, f"signup-{t}"); q.evaluate("() => { S.auth=null; render() }"); q.wait_for_selector("#loginForm"); shot(q, f"login-{t}"); c.close()
            print("[PUBLIC] done", flush=True)
        if want("email"):
            pg = login(b, 1280, 860, *D); pg.evaluate("() => go('notif')"); pg.wait_for_timeout(1200)
            its = pg.evaluate("() => S.notif.items.map(x=>[x.id,x.kind,x.title])"); seen = set()
            tok = pg.evaluate("() => S.token")
            for i, k, ti in its:
                key = k + ("-early" if "earlier" in ti else "-extended" if "extended" in ti else "-after" if "Building 9" in ti else "")
                if key in seen: continue
                seen.add(key); m = httpx.get(f"{base}/api/notifications/{i}/email", headers={"Authorization": "Bearer " + tok}).json(); q = b.new_page(viewport={"width": 680, "height": 760}); q.set_content(m["html"]); q.wait_for_timeout(150); q.screenshot(path=os.path.join(OUT, f"email-{key}.png"), full_page=True); q.close()
            print("[EMAIL]", sorted(seen))
        if want("onboard"):
            for k, t in TYPES.items(): onboard(b, k, t)
            onboard(b, "A Atlantic", TYPES["A Atlantic"], 375, 812); onboard(b, "D Dominion", TYPES["D Dominion"], 320, 640)
        b.close()
finally: srv.terminate()
print("[PROBLEMS]", len(BAD)); [print("  ", n, json.dumps(c)[:300]) for n, c in BAD]
