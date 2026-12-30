"""Acceptance walk of the deployed staging site by six fictional contractors, through the screens a person uses (Dec 29
assignment, Phase 9). Staging only: STAGING_ACCEPT=1 runs it in the pre-deploy against the site that is already live.

  python scripts/accept_walk.py all            every contractor, three at a time
  python scripts/accept_walk.py one <1-6>      one contractor

Every account is new and fictional (@constructbid.invalid) and is removed at the end. AI readings, AI questions and
USAspending.gov look-ups are stubbed to "unavailable", so no paid call is made; those three are reported as NOT VERIFIED.
Times are how long the automated browser took. They say nothing about how long a person needs. Prints [ACCEPT] lines."""
import os, sys, re, io, json, time, uuid, base64, zipfile, subprocess, tempfile, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); BE = os.path.dirname(HERE); sys.path[:0] = [BE, os.path.join(BE, "qa"), os.path.join(BE, "tests")]
P = lambda *a: print("[ACCEPT]", *a, flush=True)
C = {"1": dict(n="Atlantic Mechanical and Roofing (accept test)", t=["HVAC", "Roofing"], svc="rooftop unit replacement, low-slope roofing", st=["VA", "MD", "DC"], bond="2000000", agg="6000000", small="yes", cert="none", zip="23502", radius="250", role="both", w=1440),
     "2": dict(n="Volt and Panel Electric (accept test)", t=["Electrical"], svc="switchgear, service upgrades", st=["VA"], bond="1500000", agg="", small="yes", cert="none", zip="23220", radius="150", role="prime", w=390),
     "3": dict(n="Chesapeake Federal Builders (accept test)", t=["General construction", "Renovation and alterations", "HVAC", "Roofing"], svc="design-build", st=["VA", "MD", "DC", "PA", "DE"], bond="15000000", agg="40000000", small="yes", cert="HUBZone", zip="21201", radius="", role="prime", w=1366),
     "4": dict(n="Dominion Start Construction (accept test)", t=["General construction"], svc="", st=["VA"], bond=None, agg="", small="unknown", cert="unknown", zip="", radius="", role="", w=375),
     "5": dict(n="Old Line Fencing (accept test)", t=["Fencing"], svc="chain link fence, gates", st=["DE"], bond="300000", agg="", small="yes", cert="none", zip="19901", radius="100", role="prime", w=1280),
     "6": dict(n="Bayline Mechanical (accept test)", t=["HVAC", "Plumbing"], svc="boiler replacement", st=["VA", "NC"], bond="3000000", agg="8000000", small="yes", cert="none", zip="23510", radius="250", role="prime", w=1280),
     "7": dict(n="Tidewater Roof Works (accept test)", t=["Roofing"], svc="low-slope roofing, TPO", st=["VA", "NC"], bond="1000000", agg="2000000", small="yes", cert="none", zip="23510", radius="150", role="prime", w=1440, dark=True),
     "8": dict(n="Small Bond Builders (accept test)", t=["General construction"], svc="small renovations", st=["VA", "MD"], bond="150000", agg="", small="yes", cert="none", zip="23220", radius="100", role="prime", w=820),
     "9": dict(n="Three Certs Construction (accept test)", t=["General construction", "Electrical"], svc="", st=["VA", "MD", "DC"], bond="5000000", agg="12000000", small="yes", cert="HUBZone", certs=["HUBZone", "SDVOSB", "WOSB"], zip="20001", radius="50", role="prime", w=820, dark=True),
     "10": dict(n="Second Tier Plumbing (accept test)", t=["Plumbing"], svc="subcontract plumbing", st=["VA"], bond="500000", agg="", small="yes", cert="none", zip="23219", radius="50", role="sub", w=390),
     "11": dict(n="Five State Mechanical (accept test)", t=["HVAC"], svc="chillers, boilers", st=["VA", "TX", "FL", "GA", "NC"], bond="8000000", agg="20000000", small="yes", cert="none", zip="30303", radius="", role="prime", w=1440, slow=True)}


def one(k, base, cookie):
    import httpx
    from playwright.sync_api import sync_playwright
    import demo_proposals as DP, four_scenarios as FS
    from fixtures_solicitations import ROOF_RFP, ROOF_RFP_TEXT, HVAC_RFQ, HVAC_RFQ_TEXT, ELEC_RFP, ELEC_RFP_TEXT, BOILER_RFP, BOILER_RFP_TEXT, BOILER_AMENDMENT, SROOF_RFP, SROOF_RFP_TEXT, RENO_RFP, RENO_RFP_TEXT
    import fixtures_attachments as FA
    DP.log = lambda *a: None; FS.log = lambda *a: None
    c = C[k]; out = tempfile.mkdtemp(); FS.OUT = out; R = {"pass": 0, "fail": [], "t": {}, "unverified": set()}; host = base.split("//")[1].split("/")[0].split(":")[0]; shots = []
    def ok(name, cond, detail=""):
        if cond: R["pass"] += 1
        else: R["fail"].append(f"{name}: {str(detail)[:300]}"); P(k, "FAIL", name, "|", str(detail)[:400])
    class T:
        def __init__(s, n): s.n = n
        def __enter__(s): s.a = time.time()
        def __exit__(s, *e): R["t"][s.n] = round(time.time() - s.a, 1)
    with sync_playwright() as pw:
        ui = FS.S.__new__(FS.S); ui.b = pw.chromium.launch(executable_path=DP.CHROME, args=["--no-sandbox"]); ui.base = base; ui.out = out; ui.errs = []; ui.eff = DP.Effort()
        phone = c["w"] < 600; cx = ui.b.new_context(viewport={"width": c["w"], "height": 844 if phone else 900}, accept_downloads=True, has_touch=phone, color_scheme="dark" if k in ("4", "5") or c.get("dark") else "light")
        cx.add_init_script("""(()=>{ const g=()=>JSON.parse(sessionStorage.getItem('_eff')||'{"clicks":0,"keys":0,"fields":0}'); const p=o=>sessionStorage.setItem('_eff',JSON.stringify(o));
          addEventListener('click',e=>{ if(!e.isTrusted) return; const o=g(); o.clicks++; p(o); },true); let last=null; addEventListener('input',e=>{ const t=e.target; if(!('value' in t)||t.type==='checkbox'||t.type==='radio') return; const o=g(); if(t!==last){ o.fields++; last=t; } o.keys=(o.keys||0)+Math.max(1,(t.value||'').length-(t._l||0)); t._l=(t.value||'').length; p(o); },true); })()""")
        if cookie: cx.add_cookies([{"name": "cb_preview", "value": cookie, "domain": host, "path": "/", "secure": base.startswith("https"), "httpOnly": True}])
        pg = ui.pg = cx.new_page(); bad = []; EFF = {}
        def mark(n):
            try: e = pg.evaluate("() => JSON.parse(sessionStorage.getItem('_eff')||'{}')"); EFF[n] = {**e, "seconds": round(time.time() - BEGIN, 1)}
            except Exception: pass
        BEGIN = time.time()
        if c.get("slow"): cdp = cx.new_cdp_session(pg); cdp.send("Network.enable"); cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 300, "downloadThroughput": 200000, "uploadThroughput": 90000})
        pg.on("pageerror", lambda e: ui.errs.append("script: " + str(e)[:200])); pg.on("dialog", lambda d: d.accept()); pg.on("response", lambda r: r.status >= 500 and bad.append(f"{r.status} {r.url.split('?')[0][-70:]}"))
        off = '{"rec":null,"public":null,"company":null,"ai_unavailable":"walk"}'
        pg.route("**/analyze*", lambda r: r.fulfill(status=200, content_type="application/json", body=off)); pg.route("**/ask-ai*", lambda r: r.fulfill(status=503, content_type="application/json", body='{"detail":"AI is off"}'))
        for u in ("**/past-winners*", "**/api/recompetes?*"): pg.route(u, lambda r: r.fulfill(status=503, content_type="application/json", body='{"detail":"Award records are unavailable right now."}'))
        R["unverified"] |= {"AI reading of notices (stubbed, no paid calls)", "award history and recompete look-ups (stubbed)", "email delivery (off)", "billing (off)"}
        def snap(n):
            f = os.path.join(out, n + ".jpg"); pg.screenshot(path=f, type="jpeg", quality=52, scale="css"); shots.append((n, f))
        def wide(n): v = pg.evaluate("() => document.documentElement.scrollWidth - innerWidth"); ok("no sideways scroll: " + n, v <= 0, v)
        def view(v): pg.evaluate("v => go(v)", v); pg.wait_for_timeout(1300); wide(v)
        api = lambda m, u, **q: httpx.request(m, base + u, headers={"Authorization": "Bearer " + pg.evaluate("() => localStorage.getItem('cb_token')")}, cookies={"cb_preview": cookie} if cookie else None, timeout=90, **q)
        try:
            # ---- landing, market check, account
            with T("landing page to market answer"):
                pg.goto(base + "/", wait_until="domcontentloaded"); ok("landing says what it does and doesn't do", "What it does, and what it doesn't" in pg.inner_text("body")); wide("landing"); k == "1" and snap("1-landing")
                pg.click("a:has-text('See what')"); pg.wait_for_selector("#covForm", timeout=40000)
                pg.wait_for_selector("[data-covtrade]", timeout=30000)
                for t in c["t"]: pg.locator(f"label:has([data-covtrade]):has-text('{t}')").first.click()
                if c["svc"]: pg.fill("#covServices", c["svc"])
                pg.click("#covForm .btn.primary"); pg.wait_for_selector("[data-covstate]")
                for s in c["st"]: pg.click(f"[data-covstate={s}]")
                pg.click("#covForm .btn.primary"); pg.wait_for_selector("#covBond"); c["bond"] and pg.fill("#covBond", c["bond"])
                for x in c.get("certs") or ([c["cert"]] if c["cert"] == "HUBZone" else []): pg.check(f"[data-covcert='{x}']")
                pg.click("#covForm .btn.primary"); pg.wait_for_selector("#covRes", timeout=90000)
            v = re.sub(r"\s+", " ", pg.inner_text("#covRes")); P(k, "market answer:", v[:420]); wide("market check"); snap(f"{k}-market"); mark("market answer")
            with T("account and setup"):
                pg.click("#covRes [data-auth=signup]"); pg.wait_for_selector("#signupForm"); em = f"accept-{k}-{uuid.uuid4().hex[:6]}@constructbid.invalid"
                pg.fill("input[name=name]", "Test Person"); pg.fill("input[name=company]", c["n"]); pg.fill("input[name=email]", em); pg.fill("#suPw", "Accept-" + uuid.uuid4().hex[:12]); pg.click("#signupForm button.btn.primary"); pg.wait_for_selector(".obwrap h2", timeout=60000); pg.wait_for_timeout(800)
                ok("market answers carried into setup", "from your market check" in pg.inner_text(".obwrap"), pg.inner_text(".obwrap")[:200])
                co = api("GET", "/api/company").json(); ok("trades, states and bonding carried over", co["naics"] and co["regions"] == c["st"] and (co["bonding_capacity"] or 0) == float(c["bond"] or 0), {x: co[x] for x in ("naics", "regions", "bonding_capacity")}); ok("a blank bonding answer is not stored as a no", c["bond"] or (co.get("profile_notes") or {}).get("bonding") != "na", co.get("profile_notes"))
                for _ in range(8):                                            # whatever steps are left
                    pg.wait_for_function("() => document.querySelector('[data-obfinish]') || document.querySelector('[data-obnext]:not([disabled])')", timeout=60000)
                    if pg.query_selector("[data-obfinish]"): break
                    if pg.query_selector("#obZip"): c["zip"] and pg.fill("#obZip", c["zip"]); c["radius"] and pg.select_option("#obRadius", c["radius"])
                    if pg.query_selector("#obMin"):
                        c["role"] and pg.click(f'[data-obset="role"][data-v="{c["role"]}"]'); bm = "have" if c["bond"] else "unknown"; pg.query_selector(f'[data-obset="bondMode"].on[data-v="{bm}"]') or pg.click(f'[data-obset="bondMode"][data-v="{bm}"]')
                        c["agg"] and pg.fill("#obAgg", c["agg"])
                    if pg.query_selector('[data-obset="small"]'):
                        if not pg.query_selector(f'[data-obset="small"].on[data-v="{c["small"]}"]'): pg.click(f'[data-obset="small"][data-v="{c["small"]}"]')
                        w = c["cert"] if c["cert"] in ("none", "unknown") else "have"
                        if not pg.query_selector(f'[data-obset="certMode"].on[data-v="{w}"]'): pg.click(f'[data-obset="certMode"][data-v="{w}"]')
                        k == "4" and snap("4-setup-unknown")
                    pg.click("[data-obnext]"); pg.wait_for_timeout(1300)
                pg.wait_for_selector("[data-obfinish]", timeout=30000); pg.click("[data-obfinish]"); pg.wait_for_function("() => S.loaded", timeout=60000)
            mark("setup finished"); co = api("GET", "/api/company").json(); ok("business ZIP asked and saved", not c["zip"] or co.get("business_zip") == c["zip"], co.get("business_zip")); ok("setup saved", co["name"] == c["n"] and co["regions"] == c["st"], co["name"])
            if k == "4": ok("unknown answers kept as unknown", (co.get("profile_notes") or {}).get("bonding") == "unknown" and co.get("small_business") is None and not co.get("certs_confirmed"), co.get("profile_notes"))
            with T("first matches appear"):
                n = 0
                for _ in range(40):
                    n = len(api("GET", "/api/opportunities").json())
                    if n: break
                    pg.wait_for_timeout(3000)
            mark("first matches")
            # ---- today, list, detail
            pg.evaluate("() => { S.loaded=false; S._loading=false; render() }"); pg.wait_for_function("() => S.loaded", timeout=60000); view("today"); snap(f"{k}-today"); t = pg.inner_text("main"); soon = pg.evaluate("() => OPPS().filter(x=>bucket(x)==='review'&&x.rec.key==='strong'&&x.days!==null&&x.days>=0&&x.days<=7).length"); ok("strong fits closing this week are announced", ("within a week" in t and "Nothing is waiting" not in t) if soon else True, soon); ok("today starts with what needs action", t.index("Needs you now") < (t.index("Worth") if "Worth" in t else 1e9))
            view("opps"); snap(f"{k}-opps"); cnt = pg.evaluate("() => counts(OPPS())"); P(k, "matches", n, json.dumps(cnt)); ok("no unexplained trade score in the list", not re.search(r"\b100\b\s*(?:%|/)", pg.inner_text("main")))
            if k == "4" and cnt["review"] >= 12: ok("short starting list with a reason", pg.wait_for_selector(".sstart", timeout=15000) is not None, cnt); snap("4-short-list")
            if k == "5": ok("few or no strong matches is said plainly", cnt["strong"] < 5, cnt); view("today"); P(k, "today with little supply:", re.sub(r"\s+", " ", pg.inner_text("main"))[:700]); snap("5-limited-supply"); view("opps")
            ids = pg.evaluate("() => OPPS().filter(x=>bucket(x)==='review').slice(0,4).map(x=>x.id)") or pg.evaluate("() => OPPS().filter(x=>!x.closed).slice(0,4).map(x=>x.id)")
            if ids:
                with T("read one opportunity's summary"):
                    pg.evaluate("i => openOpp(i)", ids[0]); pg.wait_for_selector("#panel .decision", timeout=30000); pg.wait_for_function("i => S.intel[i] && !S.intel[i].loading && S.notice[i] && !S.notice[i].loading", arg=ids[0], timeout=60000)
                mark("first opportunity read"); d = pg.inner_text("#panel .decision"); ok("eight answers on real data", all(q in d for q in ("What is the work?", "Where is it?", "due", "Can we qualify?", "Can we handle it?", "What could stop us?", "What don’t we know?", "Do this next")), d[:200]); snap(f"{k}-detail")
                pg.click("#panel .psnav [data-psec=dates]"); pg.wait_for_timeout(500); ok("section navigation", pg.evaluate("S.psec") == "dates", pg.evaluate("S.psec")); ov = pg.evaluate("() => { const s=document.querySelector('#panel .scroll'); return s.scrollWidth-s.clientWidth }"); ok("detail fits the screen", ov <= 0, ov)
                pg.evaluate("i => { save(i) }", ids[0]); pg.wait_for_timeout(700); pg.evaluate("() => closePanel()")
                if len(ids) > 1:
                    for i in ids[:2]: pg.evaluate("i => toggleCmp(i)", i)
                    view("compare"); m = pg.inner_text("main"); ok("compare uses words, not scores", "match" in m.lower() and not re.search(r"(?m)^\s*100\s*$", m), m[:200]); k == "3" and snap("3-compare"); pg.evaluate("() => { S.cmp=[]; try{localStorage.removeItem('cb_cmp')}catch(e){} }")
                    pg.evaluate("i => setStatus(i,'passed')", ids[1]); pg.wait_for_timeout(900); ok("pass recorded", next(o for o in api("GET", "/api/opportunities").json() if o["id"] == ids[1])["status"] == "passed")
            # ---- proposals
            agency = "Example Agency (fictional solicitation)"; H = {"Authorization": "Bearer " + pg.evaluate("() => localStorage.getItem('cb_token')")}
            JOB = {"1": (HVAC_RFQ, HVAC_RFQ_TEXT), "2": (ELEC_RFP, ELEC_RFP_TEXT), "3": (ROOF_RFP, ROOF_RFP_TEXT), "4": (HVAC_RFQ, HVAC_RFQ_TEXT), "5": (HVAC_RFQ, HVAC_RFQ_TEXT), "6": (BOILER_RFP, BOILER_RFP_TEXT), "7": (SROOF_RFP, SROOF_RFP_TEXT), "8": (RENO_RFP, RENO_RFP_TEXT), "9": (RENO_RFP, RENO_RFP_TEXT)}.get(k, (HVAC_RFQ, HVAC_RFQ_TEXT))
            view("opps"); pg.click("[data-addopen]"); pg.click("[data-impopen]"); import csv
            b = io.StringIO(); w = csv.writer(b); w.writerow(["Title", "Agency", "Solicitation", "Due date", "Location", "NAICS", "Set-aside", "Description"]); w.writerow([JOB[0]["title"], agency, JOB[0]["sam_sol_number"], JOB[0]["due_date"], JOB[0]["pop_state"], JOB[0]["naics"], JOB[0]["set_aside"], JOB[1]])
            with T("import a solicitation"):
                pg.set_input_files("#impFile", {"name": "my-bids.csv", "mimeType": "text/csv", "buffer": b.getvalue().encode()}); pg.wait_for_selector("[data-impgo]", timeout=30000); pg.click("[data-impgo]"); pg.wait_for_timeout(2500)
            oid = next(o["id"] for o in api("GET", "/api/opportunities").json() if o["title"] == JOB[0]["title"])
            r = api("PUT", f"/api/opportunities/{oid}/details", json={"due_date": JOB[0]["due_date"], "due_time": JOB[0]["response_deadline_raw"][11:16], "due_zone": "ET"}); ok("deadline time and zone saved", r.status_code == 200, r.text[:200])
            pg.evaluate("() => { S.loaded=false; S._loading=false; render() }"); pg.wait_for_function("() => S.loaded", timeout=60000); final = None
            def sign():
                ui.tab("pack")
                for i, n_ in pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name])"):
                    ui.attach(i, f"{n_.split(' (')[0]} - FICTIONAL.pdf", FS.FORM(n_ + " stand-in")); not i.startswith("amend_") and ui.status(i, "signed")
            def export(nm):
                st = ui.state(); ok(f"{nm}: ready", st["ready"], st["open"][:6])
                if not st["ready"]: return None
                ui.tab("export"); f = ui.download("docx-final", nm + ".docx"); ui.tab("pack"); z = ui.package(True, nm + ".zip"); names = zipfile.ZipFile(z).namelist(); tx = FS.doc_text(f); ok(f"{nm}: final has no drafting marks", "[[" not in tx and "WORKING DRAFT" not in tx.upper(), tx[:100]); ok(f"{nm}: package has a contents list", any("Read first" in x for x in names), names); P(k, "package", names); return f
            if k in ("1", "2", "3", "6", "7"):
                ui.add_pp({"2": FS.ELEC_PP, "7": FS.TIDE_PP}.get(k, DP.PP)); A = {"7": {**FS.SROOF_ANS, "signer": "Test Person, Owner"}, "1": DP.QUOTE_ANSWERS, "2": FS.ELEC_ANS, "3": {**DP.ROOF_ANSWERS, "materials_status": "quoted", "site_visit_done": "", "before_work": "installation access for the crew"}, "6": FS.BOIL_ANS}[k]
                A = {**A, "uei": "TESTACCEPT12", "cage": "0TST1", "pm_name": "Test Manager (fictional), 12 years in federal work", "super_name": "Test Super (fictional), 9 years"}; PR_ = {"7": FS.SROOF_PRICE, "1": DP.QUOTE_PRICE, "2": [{"clin": "0001", "description": "Replace main switchgear, complete", "qty": "1", "unit": "LS", "unit_price": "548700"}], "3": DP.ROOF_PRICE, "6": [{"clin": "0001", "description": "Boiler plant replacement, lump sum", "qty": "1", "unit": "LS", "unit_price": "684000"}]}[k]
                with T("proposal: start to final files (scripted answers)"):
                    pid = ui.start_proposal(oid); wide("proposal requirements"); snap(f"{k}-proposal-req"); ui.tab("work"); k in ("2", "3") and ui.include("staffing", "subcontracting", "quality"); ui.save(); ui.fill(A, PR_); left = ui.finish_sections(); left and P(k, "left to resolve", left); wide("proposal writing"); snap(f"{k}-proposal-write"); sign()
                    if k == "3": pg.query_selector('[data-pkmode="volumes"]') and pg.check('[data-pkmode="volumes"]'); pg.wait_for_timeout(1500)
                    ui.tab("review"); wide("proposal readiness"); snap(f"{k}-proposal-ready"); final = export(f"{k}-final")
                if k == "3":                                                 # a document that disagrees with the notice holds the final file
                    pg.evaluate("i => { go('opps',{tab:'pursuing'}); openOpp(i) }", oid); pg.wait_for_selector("[data-atup]", state="attached", timeout=20000); pg.wait_for_timeout(1500); pg.evaluate("() => jumpPsec('docs')")
                    with pg.expect_file_chooser() as fc: pg.click("label:has([data-atup])")
                    pg.wait_for_timeout(1500); pg.evaluate("() => renderPanel()"); fc.value.set_files({"name": "SOW.pdf", "mimeType": "application/pdf", "buffer": FA.sow_pdf()}); pg.wait_for_selector(".cfl", state="attached", timeout=90000); pg.evaluate("() => jumpPsec('docs')"); pg.wait_for_timeout(600); snap("3-attachment")
                    ok("attached document read with page references", "page 2" in pg.inner_text(".attb") and "Partly read" in pg.inner_text(".attb"), pg.inner_text(".attb")[:300]); ok("a conflict locks the final file on the server", api("GET", f"/api/proposals/{pid}/export.docx?final=1").status_code == 409)
                    while pg.query_selector('.cfl:not(.ok) [data-v="notice"]'): pg.click('.cfl:not(.ok) [data-v="notice"]'); pg.wait_for_timeout(900)
                    pg.check("[data-atrev]"); pg.wait_for_timeout(900); ok("settling it opens the final file again", api("GET", f"/api/proposals/{pid}/export.docx?final=1").status_code == 200)
                if k == "6":
                    with T("amendment: record, revise, export again (scripted answers)"):
                        pg.evaluate("i => { go('opps',{tab:'pursuing'}); openOpp(i) }", oid); pg.wait_for_selector("form[data-ownedit]", state="attached", timeout=20000); pg.evaluate("() => jumpPsec('docs')"); pg.click("details[data-k=ownedit] summary")
                        for f in ("amendment_no", "add_text", "due_date", "due_time"): pg.fill(f"form[data-ownedit] [name={f}]", BOILER_AMENDMENT[f])
                        pg.select_option("form[data-ownedit] [name=due_zone]", "ET"); pg.click("form[data-ownedit] button.primary"); pg.wait_for_timeout(3000); ok("the amendment locks the final file", api("GET", f"/api/proposals/{pid}/export.docx?final=1").status_code == 409)
                        pg.evaluate("i => { closePanel(true); P.ptab='req'; go('proposal/'+i) }", pid); pg.wait_for_selector("nav.steps", timeout=30000); pg.wait_for_timeout(900); ch = pg.evaluate("() => PDX().open_changes.map(c=>c.aspect)"); ok("each change is named", {"deadline", "amendment", "scope", "forms", "pages"} <= set(ch), ch); snap("6-changes")
                        for cb in pg.query_selector_all("[data-pack]"): (not cb.is_checked()) and cb.check()
                        ui.save(); ui.tab("work")
                        for s_, _t in ui.sections():
                            ui.section(s_)
                            if "technical" in s_: pg.fill("[data-pans=approach]", FS.BOIL_ANS["approach"].replace("start up;", "replace the gas regulator serving the boilers; start up;")); ui.save(); pg.fill("#pedit", ""); ui.draft()
                            elif s_ in ("cover", "understanding"): pg.fill("#pedit", ""); ui.draft()
                        ui.finish_sections(); ui.tab("pack")
                        for i, n_, s_ in pg.evaluate("() => PDX().pack.rows.map(r=>[r.id,r.name,r.settled])"):
                            if not s_: ui.attach(i, f"{n_.split(' (')[0]} - FICTIONAL.pdf", FS.FORM(n_)); not i.startswith("amend_") and ui.status(i, "prepared")
                        ui.tab("req")
                        for _ in range(12):
                            q = pg.query_selector("[data-chgok]")
                            if not q: break
                            pg.click("[data-chgok]:not([disabled])"); pg.wait_for_timeout(1300)
                        final = export("6-after-amendment")
                with T("record the submission and the result"):
                    pg.evaluate("i => { P.ptab='export'; go('proposal/'+i) }", pid); pg.wait_for_selector("#psubForm", timeout=30000); pg.fill("#psubForm input[name=at]", time.strftime("%Y-%m-%d", time.gmtime(time.time() - 6 * 3600))); pg.click("#psubForm button"); pg.wait_for_timeout(2200)
                    ok("submission recorded", next(o for o in api("GET", "/api/opportunities").json() if o["id"] == oid)["status"] == "submitted"); res = "won" if k in ("1", "6") else "lost"; pg.evaluate("a => setStatus(a[0],a[1])", [oid, res]); pg.wait_for_timeout(1200); ok(f"{res} recorded", next(o for o in api("GET", "/api/opportunities").json() if o["id"] == oid)["status"] == res)
            else:
                pid = ui.start_proposal(oid); ui.tab("review"); st = ui.state(); ok("an unfinished proposal is not called ready", not st["ready"] and len(st["open"]) > 2, st["open"][:3]); ok("the server refuses final files too", api("GET", f"/api/proposals/{pid}/package.zip?final=1").status_code == 409); wide("proposal readiness"); snap(f"{k}-proposal-not-ready")
                pg.evaluate("i => openOpp(i)", oid); pg.wait_for_selector("#panel [data-clstate]", timeout=20000); pg.evaluate("() => jumpPsec('prep')"); pg.click("#panel [data-clstate='0']"); pg.wait_for_timeout(700); pg.fill("#panel form[data-cladd2] input[name=text]", "Call the supplier"); pg.click("#panel form[data-cladd2] button"); pg.wait_for_timeout(900); cl = api("GET", f"/api/opportunities/{oid}/checklist").json()["items"]; ok("checklist tick and own task saved", any(i.get("custom") for i in cl) and any((i.get("state") or "") == "done" or i.get("done") for i in cl), cl[:2]); pg.evaluate("() => closePanel()")
            # ---- calendar, notifications and the rest
            mark("proposal")
            view("cal"); pg.wait_for_timeout(1200); snap(f"{k}-calendar")
            r = api("POST", "/api/calendar.ics", json={"ids": pg.evaluate("() => calIds()")}); ok("calendar file", r.status_code == 200 and "BEGIN:VCALENDAR" in r.text, r.text[:80]); n_ev = r.text.count("BEGIN:VEVENT")
            try:
                import icalendar; ok("an independent reader accepts the calendar file", len([x for x in icalendar.Calendar.from_ical(r.text).walk("VEVENT")]) == n_ev); P(k, "calendar events", n_ev)
            except ImportError: R["unverified"].add("independent calendar reader (not installed)")
            for v_ in ("notif", "pipe", "props", "insights", "library", "company", "settings", "field", "recomp"): view(v_); (k, v_) in {("1", "pipe"), ("6", "props"), ("4", "company"), ("3", "insights"), ("2", "notif")} and snap(f"{k}-{v_}")
            pg.evaluate("() => { P.libTab='snips'; go('library') }"); r = api("POST", "/api/content-snippets", json={"title": "Safety approach", "content": "Daily huddle.", "category": "safety"}); ok("library entry saved", r.status_code == 200, r.text[:100])
            if k in ("1", "4"):
                view("field"); pg.wait_for_selector("#frNew textarea", timeout=20000); pg.fill("#frNew textarea", "Crew of 5 on site 7 to 3:30. Set new unit on curb. No incidents."); q = pg.query_selector("#frNew input[name=project_name]"); q and q.fill("Clinic RTU (fictional)"); b_ = pg.query_selector("button:has-text('Start from a blank template')"); b_ and b_.click(); pg.wait_for_timeout(1500); ok("field report starts without AI", "No incidents" in pg.inner_text("main") or "Clinic RTU" in pg.inner_text("main") or pg.query_selector("main textarea") is not None); snap(f"{k}-field")
            r = api("GET", "/api/account/export"); ok("full data export", r.status_code == 200 and len(r.content) > 500, r.status_code)
            if (os.environ.get("ACCEPT_AUDIT") or "") and k in os.environ["ACCEPT_AUDIT"].split(","):
                import ui_audit; pg.remove_listener if False else None; F_, st_ = ui_audit.audit(pg, k, P); R["audit"] = st_; R["audit_findings"] = len(F_)
            pg.reload()
            try: pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=60000)
            except Exception: P(k, "after refresh:", pg.evaluate("() => [S.view, S.loaded, S._loading, S.err, !!S.token]")); raise; ok("still signed in after a refresh", pg.query_selector("nav.side, nav.tabbar") is not None)
        except Exception as e:
            R["fail"].append(f"walk stopped: {type(e).__name__}: {str(e)[:260]}"); P(k, "STOPPED", type(e).__name__, str(e)[:500], "|", " < ".join(f"{f.lineno}" for f in traceback.extract_tb(e.__traceback__) if "accept_walk" in f.filename)); snap(f"{k}-stopped")
        ok("no script errors", not ui.errs, ui.errs[:4]); bad = [x for x in bad if not re.search("recompetes|past-winners|ask-ai", x)]; ok("no server errors", not bad, bad[:6]); ui.b.close()
    P("RESULT", k, c["n"], json.dumps({"width": c["w"], "pass": R["pass"], "fail": R["fail"], "seconds_automated": R["t"], "effort": EFF, "audit": [R.get("audit"), R.get("audit_findings")], "not_verified": sorted(R["unverified"])}))
    if os.environ.get("ACCEPT_SHOTS") == "1":
        want = set((os.environ.get("ACCEPT_SHOT_NAMES") or "").split(",")) - {""}
        for n_, f in shots:
            if want and n_ not in want: continue
            s = base64.b64encode(open(f, "rb").read()).decode(); m = (len(s) + 3499) // 3500
            for i in range(m): print(f"[SWALKIMG] {n_} {i + 1}/{m} {s[i * 3500:(i + 1) * 3500]}", flush=True); time.sleep(.25)
    if os.environ.get("ACCEPT_KEEP"): os.makedirs(os.environ["ACCEPT_KEEP"], exist_ok=True); [__import__("shutil").copy(f, os.environ["ACCEPT_KEEP"]) for f in [os.path.join(out, x) for x in os.listdir(out)] if os.path.isfile(f)]


def clean():
    """Only the companies this script makes: the name ends with (accept test) and every user is @constructbid.invalid."""
    from app import database as D
    se = D.SessionLocal(); n = 0
    try:
        for co in se.query(D.Company).filter(D.Company.name.like("%(accept test)")).all():
            us = se.query(D.User).filter(D.User.company_id == co.id).all()
            if any(not u.email.endswith("@constructbid.invalid") or not u.email.startswith("accept-") for u in us): continue
            for m in D.Base.registry.mappers:
                T = m.class_
                if T is not D.Company and "company_id" in T.__table__.columns: se.query(T).filter(T.company_id == co.id).delete(synchronize_session=False)
            se.delete(co); n += 1
        se.commit(); P("test companies removed", n)
    finally: se.close()


def main():
    base = os.environ.get("WALK_BASE") or "https://" + (os.environ.get("RAILWAY_PUBLIC_DOMAIN") or "constructbid-preview-production.up.railway.app"); cookie = ""
    local = base.startswith("http://127.0.0.1")
    if not local:
        if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or os.environ.get("STAGING_ACCEPT") != "1" or not os.environ.get("PREVIEW_PASSWORD"): return
        import app.main as M; cookie = M._hash_pw(os.environ["PREVIEW_PASSWORD"])
    if len(sys.argv) > 2 and sys.argv[1] == "one": return one(sys.argv[2], base, cookie)
    import httpx
    P("live build", httpx.get(base + "/api/status", cookies={"cb_preview": cookie} if cookie else None, timeout=30).json().get("build"))
    if not local:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright", "icalendar"], capture_output=True, text=True)
        if r.returncode: P("setup failed", r.stderr[-300:]); return
        r = subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], capture_output=True, text=True)
        if r.returncode:                              # a newer Debian than Playwright knows: take the system's own Chromium
            P("bundled browser not installed, trying the system one")
            subprocess.run("apt-get update -qq; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq chromium fonts-liberation", shell=True, capture_output=True, text=True)
            import shutil
            if not shutil.which("chromium"): P("setup failed", r.stderr[-300:]); return
        clean()
    todo = (os.environ.get("ACCEPT_ONLY") or "1,2,3,4,5,6").split(","); run = []
    while todo or run:
        while todo and len(run) < int(os.environ.get("ACCEPT_PARALLEL") or 3): run.append(subprocess.Popen([sys.executable, "-W", "ignore", os.path.abspath(__file__), "one", todo.pop(0)]))
        run = [p for p in run if p.poll() is None]; time.sleep(1)
    if not local: clean()
    P("done")
    if not local: time.sleep(75)          # the log service drops the last lines of a container that stops at once


if __name__ == "__main__":
    try: main()
    except Exception as e: P("ERROR", type(e).__name__, str(e)[:300]); traceback.print_exc()
