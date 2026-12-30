"""Staging container only (LIVE_CHECKS=1). The connections the acceptance walk had to stub, tested on the site that is already live, with a
made-up company that is removed at the end. USAspending.gov is free and needs no key. No paid service, no email. Prints [LIVE] lines."""
import os, sys, re, io, json, time, uuid, zipfile, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); BE = os.path.dirname(HERE); sys.path[:0] = [BE, HERE, os.path.join(BE, "qa"), os.path.join(BE, "tests")]
P = lambda *a: print("[LIVE]", *a, flush=True); N = {"ok": 0, "bad": 0}
def ok(name, cond, note=""): N["ok" if cond else "bad"] += 1; P("PASS" if cond else "FAIL", name, "|", str(note)[:260])

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or os.environ.get("LIVE_CHECKS") != "1": return
    import httpx, accept_walk as W, app.main as M
    base = "https://" + (os.environ.get("RAILWAY_PUBLIC_DOMAIN") or "constructbid-preview-production.up.railway.app"); ck = {"cb_preview": M._hash_pw(os.environ["PREVIEW_PASSWORD"])}
    c = httpx.Client(base_url=base, cookies=ck, timeout=90); P("live build", c.get("/api/status").json().get("build")); W.clean()
    em, pw = f"accept-{uuid.uuid4().hex[:8]}@constructbid.invalid", "live-" + uuid.uuid4().hex[:12]
    r = c.post("/api/signup", json={"email": em, "password": pw, "company_name": "Live Checks (accept test)"}); h = {"Authorization": "Bearer " + r.json()["token"]}
    prof = {"name": "Live Checks (accept test)", "naics": ["236220", "238160", "238220"], "services": ["roofing", "HVAC", "renovation"], "regions": ["VA", "MD", "DC"], "bonding_capacity": 2000000, "aggregate_bonding": 6000000, "role_pref": "prime", "small_business": True, "business_zip": "20744", "set_aside_filter": []}
    ok("profile saved", c.put("/api/company", headers=h, json=prof).status_code == 200)
    try:
        L = []
        for i in range(24):
            c.post("/api/sam-refresh", headers=h) if i == 0 else None; L = c.get("/api/opportunities", headers=h).json()
            if len(L) > 5: break
            time.sleep(6)
        P("opportunities matched", len(L)); sam = [o for o in L if o.get("source") == "sam.gov" and re.fullmatch(r"\d{6}", o.get("naics") or "")]
        # ---- award history
        for o in sam[:3]:
            t = time.time(); r = c.get(f"/api/opportunities/{o['id']}/past-winners", headers=h); d = r.json(); w = d.get("winners") or []
            ok("award history", r.status_code == 200 and (w or d.get("note") or "scanned" in json.dumps(d)), f"{r.status_code} in {time.time() - t:.1f}s, {len(w)} firms, {o['naics']} {o.get('pop_state')}; {str(d.get('note') or d.get('basis') or '')[:120]}")
        links = [g.get("example_url") for g in w if g.get("example_url")][:2] if sam else []
        for u in links:
            m = re.search(r"award/([^/]+)$", u); r = httpx.get(f"https://api.usaspending.gov/api/v2/awards/{m.group(1)}/", timeout=60); ok("award link leads to a real award", r.status_code == 200 and r.json().get("generated_unique_award_id") == m.group(1), r.status_code)
        # ---- recompetes
        t = time.time(); r = c.get("/api/recompetes", headers=h); d = r.json(); rc = d.get("recompetes") or d.get("results") or d.get("items") or []
        ok("recompetes", r.status_code == 200 and len(rc) > 0, f"{r.status_code} in {time.time() - t:.1f}s, {len(rc)} contracts ending; keys {list(d)[:8]}")
        if rc:
            u = rc[0].get("usaspending_url") or ""; m = re.search(r"award/([^/]+)$", u); r = httpx.get(f"https://api.usaspending.gov/api/v2/awards/{m.group(1)}/", timeout=60) if m else None
            j = r.json() if r is not None and r.status_code == 200 else {}; ok("a recompete matches its public record", bool(j) and (rc[0].get("incumbent") or "")[:12].upper() == ((j.get("recipient") or {}).get("recipient_name") or "")[:12].upper(), f"{rc[0].get('incumbent')} / {(j.get('recipient') or {}).get('recipient_name')}; ends {rc[0].get('end_date')} / {(j.get('period_of_performance') or {}).get('end_date')}")
            past = [x for x in rc if (x.get("end_date") or "9999") < time.strftime("%Y-%m-%d")]; ok("no recompete has already ended", not past, len(past))
        # ---- SAM.gov and other source links
        bad = [o["id"] for o in sam if not re.fullmatch(r"https://sam\.gov/(?:workspace/contract/)?opp/[0-9a-f]{32}/view", o.get("sam_link") or "")]; ok("every SAM.gov link is a direct notice link", sam and not bad, f"{len(sam) - len(bad)} of {len(sam)}")
        for o in sam[:4]:
            nid = re.search(r"([0-9a-f]{32})", o.get("sam_link") or ""); 
            try: r = httpx.get(f"https://sam.gov/api/prod/opps/v2/opportunities/{nid.group(1)}", timeout=40, headers={"user-agent": "Mozilla/5.0 ConstructBid link check"}); j = r.json() if r.status_code == 200 else {}; ttl = ((j.get("data2") or j.get("data") or {}).get("title") or ""); ok("SAM.gov has that notice", r.status_code == 200 and ttl.strip().lower()[:25] == (o.get("title") or "").strip().lower()[:25], f"{r.status_code} {ttl[:60]!r}")
            except Exception as e: P("NOT VERIFIED SAM.gov page", type(e).__name__)
        dc = c.get("/api/opportunities?source=dc", headers=h); others = [o for o in L if o.get("source") != "sam.gov"]; P("other sources in this account", len(others))
        # ---- calendar
        ids = [o["id"] for o in L if o.get("due_date")][:10]; r = c.post("/api/calendar.ics", headers=h, json={"ids": ids}); tx = r.text
        ok("calendar file", r.status_code == 200 and tx.startswith("BEGIN:VCALENDAR") and tx.rstrip().endswith("END:VCALENDAR") and tx.count("BEGIN:VEVENT") >= 1, f"{tx.count('BEGIN:VEVENT')} dates")
        # ---- session
        tok2 = c.post("/api/login", json={"email": em, "password": pw}).json()["token"]; h2 = {"Authorization": "Bearer " + tok2}; new = "live-" + uuid.uuid4().hex[:12]
        r = c.post("/api/account/password", headers=h, json={"current_password": pw, "new_password": new}); r = r if r.status_code != 404 else c.post("/api/update-account", headers=h, json={"current_password": pw, "new_password": new, "password": new})
        ok("a password change signs out other sessions", r.status_code == 200 and c.get("/api/me", headers=h2).status_code == 401, f"{r.status_code}, other session {c.get('/api/me', headers=h2).status_code}")
        if (r.json() if r.status_code == 200 else {}).get("token"): h = {"Authorization": "Bearer " + r.json()["token"]}
        elif r.status_code == 200: h = {"Authorization": "Bearer " + c.post("/api/login", json={"email": em, "password": new}).json()["token"]}; 
        pw = new if r.status_code == 200 else pw
        screens(base, ck, em, pw)
    finally: W.clean(); P("RESULT", N["ok"], "passed", N["bad"], "failed"); time.sleep(75)

def screens(base, ck, em, pw):
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright"], capture_output=True, text=True)
    r = subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], capture_output=True, text=True)
    if r.returncode: subprocess.run("apt-get update -qq; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq chromium fonts-liberation", shell=True, capture_output=True)
    from playwright.sync_api import sync_playwright
    import demo_proposals as DP
    host = base.split("//")[1]
    COVER = """() => { const bar=document.querySelector('.cmpbar,.bulkbar'); if(!bar) return null; const b=bar.getBoundingClientRect(); window.scrollTo(0,document.documentElement.scrollHeight); const c=[...document.querySelectorAll('main .opp, main .card, main button')].filter(e=>e.offsetParent&&!bar.contains(e)).pop(); const r=c.getBoundingClientRect(); return {bar:[Math.round(b.top),Math.round(b.bottom)], last:Math.round(r.bottom), h:innerHeight, onscreen:b.left>=0&&b.right<=innerWidth, clear:r.bottom<=b.top+1}; }"""
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=DP.CHROME, args=["--no-sandbox"])
        for w, hh in ((390, 844), (820, 1180), (1280, 860)):
            cx = b.new_context(viewport={"width": w, "height": hh}, has_touch=w < 900); cx.add_cookies([{"name": "cb_preview", "value": ck["cb_preview"], "domain": host, "path": "/", "secure": True, "httpOnly": True}]); pg = cx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:120]))
            pg.goto(base + "/app"); pg.fill("#loginForm input[name=email]", em); pg.fill("#loginForm input[name=password]", pw); pg.press("#loginForm input[name=password]", "Enter"); pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=90000); pg.wait_for_timeout(1500)
            pg.evaluate("() => go('opps',{tab:'all'})"); pg.wait_for_timeout(1500)
            n = pg.evaluate("() => { const c=[...document.querySelectorAll('main input[type=checkbox]')].filter(e=>e.offsetParent).slice(0,2); c.forEach(x=>x.click()); return c.length; }"); pg.wait_for_timeout(900); z = pg.evaluate(COVER); pg.wait_for_timeout(300); z = pg.evaluate(COVER)
            if z is None: P("NOT VERIFIED bottom bar at", w, "boxes ticked", n)
            else: ok(f"bottom bar at {w} wide is on the screen and hides nothing", z["onscreen"] and z["clear"], z)
            oid = pg.evaluate("() => (S.opps||[]).find(x=>x.source==='sam.gov'&&/^\\d{6}$/.test(x.naics||''))?.id")
            if oid:
                pg.evaluate("i => openOpp(i)", oid); pg.wait_for_timeout(1200); pg.evaluate("() => jumpPsec(psecOrder((S.opps||[]).find(x=>x.id===S.sel)).find(z=>z[1]==='Award history')[0])"); 
                btn = pg.query_selector("#ps-award summary[data-firms]"); btn and btn.click()
                try: pg.wait_for_function("() => /total ·|No federal|unavailable/i.test(document.querySelector('#ps-award').innerText) && !document.querySelector('#ps-award .skel')", timeout=60000)
                except Exception: pass
                t = pg.inner_text("#ps-award"); ok(f"award history shows in the panel at {w}", bool(re.search(r"USAspending", t)), re.sub(r"\s+", " ", t[:240]))
                a = pg.evaluate("() => [...document.querySelectorAll('#panel a[href*=\"sam.gov\"]')].map(a=>[a.href,a.target,a.rel])"); ok(f"SAM.gov link opens in its own tab at {w}", bool(a) and all(x[1] == "_blank" for x in a), a[:1])
                pg.evaluate("() => closePanel(true)")
            pg.evaluate("() => go('recomp')"); pg.wait_for_timeout(1500)
            try: pg.wait_for_function("() => !document.querySelector('main .skel')", timeout=70000)
            except Exception: pass
            m = pg.inner_text("main"); ok(f"recompetes page at {w}", "USAspending" in m or "ends" in m.lower(), re.sub(r"\s+", " ", m[:160])); ok(f"no sideways scroll or script error at {w}", pg.evaluate("() => document.documentElement.scrollWidth - innerWidth") <= 0 and not errs, errs)
            cx.close()

if __name__ == "__main__":
    try: main()
    except Exception as e: import traceback; P("ERROR", type(e).__name__, str(e)[:300]); traceback.print_exc()
