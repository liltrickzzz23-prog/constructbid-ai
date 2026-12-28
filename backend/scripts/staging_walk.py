"""Staging only: contractor walkthrough of the DEPLOYED staging site in a real browser (Chromium), run from the staging
container because the public staging address can't be reached from the development sandbox.

Runs in the staging pre-deploy when STAGING_WALK=1 and COPY_TARGET_IS_PREVIEW=1. The pre-deploy runs before the new
deployment goes live, so the site being tested is the one already live; the script prints both commits so the report
can say which build was walked (set the variable on a deployment whose commit is already live to walk that commit).

Four isolated fictional companies (ids co-walk-a..d, users walk-*@constructbid.invalid, alerts off, no email address),
recreated on every run. Their opportunities come from the ordinary matching of stored public notices (no SAM.gov
download, no AI call); the historical cases (70 ton AC rental, NIH MACC, DSCR Building 70 roof, mileage rules) are copied
from other staging companies' copies of the same public notices when matching doesn't bring them in because they closed.
Nothing is sent to anyone. No password, token or customer record is printed. Screenshots go to the log as small JPEGs.
Prints [SWALK] lines."""
import os, sys, re, json, time, uuid, base64, secrets, subprocess, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def P(*a): print("[SWALK]", *a, flush=True)

CASES = [("ac-rental", r"70\s*ton"), ("nih-macc", r"NIH.*(MACC|MULTIPLE.AWARD)|MACC.*NIH"),
         ("dscr-b70-roof", r"DSCR.*(B70|Building 70|BLDG 70)|Building 70 Roof")]

ACCOUNTS = {
    "a": dict(name="Atlantic Mechanical & Construction (walk test A)", naics=["236220", "238220", "238160"], regions=["VA", "MD", "DC"],
              services=["HVAC installation and replacement", "commercial renovation", "roof replacement"], bonding=2_000_000, certs=[], certs_confirmed=None),
    "b": dict(name="Blue Ridge Roofing Specialists (walk test B)", naics=["238160"], regions=["VA"],
              services=["low-slope roof replacement", "roof repair"], bonding=350_000, certs=["Small Business"], certs_confirmed=True),
    "c": dict(name="Chesapeake Federal Builders (walk test C)", naics=["236220", "238220", "238160", "236210"], regions=["VA", "MD", "DC", "PA", "DE"],
              services=["general construction", "design-build", "commercial renovation", "HVAC", "roofing"], bonding=15_000_000,
              certs=["Small Business", "HUBZone"], certs_confirmed=True),
    "d": dict(name="Dominion Start Construction (walk test D)", naics=["236220"], regions=[], services=[], bonding=0, certs=[], certs_confirmed=None),
}
PAST = [("Fort Example Barracks HVAC Replacement", "U.S. Army (fictional)", "Example, VA", 2_400_000, "Replaced 14 rooftop units and controls in occupied barracks."),
        ("Example Federal Center Roof Replacement", "GSA (fictional)", "Example, MD", 1_150_000, "120,000 SF modified bitumen roof replacement."),
        ("Example Clinic Renovation", "VA Medical Center (fictional)", "Example, DC", 3_800_000, "Interior renovation of a 22,000 SF clinic, phased.")]


def setup(M):
    from app.database import SessionLocal, Company, User, Opportunity, PastPerformance, CompanySync, CompanySetting
    from datetime import datetime, timedelta
    se = SessionLocal(); pw = {}
    try:
        q = se.query(Opportunity).filter(Opportunity.sam_posted_date >= "2026-12-22")
        from sqlalchemy import func as F_
        demo = q.filter(Opportunity.company_id == "co-demo-tidewater", Opportunity.sam_notice_id.is_(None), Opportunity.title.like("%(fictional)%")).count()   # made-up records, no notice behind them
        late = q.count() - demo
        from app.database import PublicNotice
        stored = se.query(PublicNotice).filter(PublicNotice.posted_date >= "2026-12-22").count()
        P("holdout guard: real records posted on or after 2026-12-22 in staging:", late, "| stored public notices:", stored, "| fictional demo records:", demo)
        late += stored
        if late: P("STOP: staging holds holdout-period notices"); return None
        for k in ACCOUNTS:   # earlier runs of this script only
            cid = f"co-walk-{k}"
            for T in (Opportunity, PastPerformance, User): se.query(T).filter(T.company_id == cid).delete()
            for T in (CompanySync, CompanySetting):
                r = se.get(T, cid)
                if r: se.delete(r)
            r = se.get(Company, cid)
            if r: se.delete(r)
        se.commit()
        for k, a in ACCOUNTS.items():
            cid, uid = f"co-walk-{k}", f"u-walk-{k}"
            se.add(Company(id=cid, name=a["name"], naics=a["naics"], regions=a["regions"], services=a["services"], bonding_capacity=a["bonding"],
                           certifications=a["certs"], certs_confirmed=a["certs_confirmed"], plan_status="trial", trial_ends_at=datetime.utcnow() + timedelta(days=14),
                           notify_email="", notify_enabled=False, digest_frequency="off"))
            p = secrets.token_urlsafe(18); pw[k] = p
            se.add(User(id=uid, email=f"walk-{k}@constructbid.invalid", password_hash=M.hp(p), name=f"Walk {k.upper()}", company_id=cid))
        for i, (n, cu, loc, v, sc) in enumerate(PAST):
            se.add(PastPerformance(id=f"pp-walk-c{i}", company_id="co-walk-c", project_name=n, customer=cu, location=loc, contract_value=v, scope=sc,
                                   start_date="2023-03-01", end_date="2024-06-30", outcome="Completed on schedule (fictional record)"))
        se.commit()
    finally: se.close()
    return pw


def match_and_copy(M):
    import asyncio
    from app import sync as SYNC
    from app.database import SessionLocal, Opportunity
    from sqlalchemy import inspect as I
    async def quiet(*a, **k): return None
    SYNC.alert = quiet
    se = SessionLocal()
    try: t = asyncio.run(M.run_matching(se, trigger="staging_walk", company_ids={f"co-walk-{k}" for k in ACCOUNTS}))
    finally: se.close()
    P("matching", json.dumps(t))
    se = SessionLocal()
    try:
        cols = [c.key for c in I(Opportunity).mapper.column_attrs]
        others = se.query(Opportunity).filter(~Opportunity.company_id.like("co-walk-%"), Opportunity.superseded_by.is_(None)).all()
        src = {}
        for o in others:
            for name, pat in CASES:
                if re.search(pat, o.title or "", re.I) and name not in src: src[name] = o
            if ("mileage" not in src or "mileage2" not in src) and o.sam_notice_id not in {v.sam_notice_id for v in src.values()}:
                from app import assess as A
                lim = A.distance_limits(o.description_text or "")
                if lim:
                    key = "mileage" if "mileage" not in src else ("mileage2" if lim[0]["miles"] != A.distance_limits(src["mileage"].description_text or "")[0]["miles"] else None)
                    if key: src[key] = o
        P("historical cases found in staging:", {k: (v.title[:60], v.sam_notice_id) for k, v in src.items()})
        # NIH MACC: which stored versions carry the bonding paragraph (the walk picked one without it on Dec 26)
        from app import assess as A
        for o in others:
            if re.search(CASES[1][1], o.title or "", re.I):
                t = o.description_text or ""; i = t.upper().find("BONDING")
                P("  nih version", o.sam_notice_id, o.sam_type, (o.sam_posted_date or "")[:10], "company", o.company_id[:10], "len", len(t), "| bonding parsed", json.dumps(A.bonding_requirements(t))[:400],
                  "| text:", re.sub(r"\s+", " ", t[i:i + 700]) if i >= 0 else "no 'bonding' in text")
        for k in ACCOUNTS:
            cid = f"co-walk-{k}"
            have = {o.sam_notice_id for o in se.query(Opportunity).filter(Opportunity.company_id == cid).all()}
            for name, o in src.items():
                if o.sam_notice_id in have: continue
                d = {c: getattr(o, c) for c in cols if c not in ("id", "company_id", "status", "notes", "outcome", "created_at", "updated_at")}
                se.add(Opportunity(id="opp-walk-" + uuid.uuid4().hex[:8], company_id=cid, status="new", **d))
        se.commit()
        return {k: v.sam_notice_id for k, v in src.items()}
    finally: se.close()


def api_checks(base, cookie, pw, cases):
    import httpx
    c = httpx.Client(base_url=base, timeout=60, cookies={"cb_preview": cookie})
    out = {}
    for k in ACCOUNTS:
        r = c.post("/api/login", json={"email": f"walk-{k}@constructbid.invalid", "password": pw[k]})
        if r.status_code != 200: P(k, "API sign-in failed", r.status_code); continue
        h = {"Authorization": "Bearer " + r.json()["token"]}; out[k] = h
        opps = c.get("/api/opportunities", headers=h).json()
        P(f"account {k}: {len(opps)} opportunities | rec keys", dict(collections.Counter(x["rec"]["key"] for x in opps)),
          "| buckets", dict(collections.Counter(x.get("bucket") for x in opps)))
        fo = [x["rec"].get("focus") or {} for x in opps]
        P(f"  {k} starting list {sum(1 for f in fo if f.get('pick'))} | good evidence {sum(1 for f in fo if f.get('tier') == 'start')} | less certain {sum(1 for f in fo if f.get('tier') == 'less_certain')} | labels",
          dict(collections.Counter((x.get("origin") or {}).get("kind") for x in opps)), "| calculated statements without a basis", sum(1 for x in opps for c_ in (x["rec"].get("assess") or {}).get("checks") or [] if (c_.get("src") or {}).get("k") == "calc" and not c_["src"].get("basis")))
        if k == "d":      # the same company after answering two setup questions
            c.put("/api/company", headers=h, json={"services": ["General construction"], "regions": ["VA"]}); o2 = c.get("/api/opportunities", headers=h).json(); f2 = [x["rec"].get("focus") or {} for x in o2]
            P("  d after answering what work and where: starting list", sum(1 for f in f2 if f.get("pick")), "| less certain", sum(1 for f in f2 if f.get("tier") == "less_certain"), "| rec keys", dict(collections.Counter(x["rec"]["key"] for x in o2)))
            c.put("/api/company", headers=h, json={"services": [], "regions": []})
        for name, nid in cases.items():
            x = next((o for o in opps if o.get("sam_notice_id") == nid), None)
            if not x: P(f"  {k} {name}: not in list"); continue
            a = x["rec"].get("assess") or {}
            P(f"  {k} {name}: rec={x['rec']['key']} | eligibility={a.get('eligibility')} | headline={(x['rec'].get('headline') or '')[:150]}")
            for ck in a.get("checks") or []:
                P(f"     check {ck.get('dim')}/{ck.get('status')}: {(ck.get('text') or '')[:200]}")
            # Rules the assignment names: a ZIP distance must not establish eligibility; a missing value must not become a financial determination.
            dist = [ck for ck in a.get("checks") or [] if ck.get("dim") == "location" and re.search(r"mile", ck.get("text") or "", re.I)]
            if dist: P(f"     RULE zip-not-eligibility: {'PASS' if all(ck.get('status') != 'ok' or re.search(r'confirm|check|estimate|straight', ck.get('text') or '', re.I) for ck in dist) else 'FAIL'}")
            fin = [ck for ck in a.get("checks") or [] if re.search(r"bond|value|financ", (ck.get("dim") or "") + " " + (ck.get("text") or ""), re.I)]
            if k == "d" and fin: P(f"     RULE missing-bonding-not-determination: {'PASS' if all(ck.get('status') != 'blocker' for ck in fin) else 'FAIL'}")
    return out


def shot(pg, name, full=False):
    if os.environ.get("WALK_SHOTS") != "1": return   # off by default: the log is the only way out of staging and images bloat it
    try:
        b = pg.screenshot(type="jpeg", quality=45, full_page=full, scale="css")
        s = base64.b64encode(b).decode(); n = (len(s) + 3499) // 3500
        for i in range(n): print(f"[SWALKIMG] {name} {i+1}/{n} {s[i*3500:(i+1)*3500]}", flush=True)
        P("screenshot", name, len(b), "bytes")
    except Exception as e: P("screenshot failed", name, type(e).__name__)


def browser(base, cookie, pw, cases):
    from playwright.sync_api import sync_playwright
    host = base.split("//", 1)[1].split("/")[0]
    probs = collections.defaultdict(list)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("WALK_CHROME") or None)
        for k, w, hgt, dark in (("a", 1280, 860, False), ("a", 390, 844, False), ("b", 375, 812, True), ("c", 1440, 900, False), ("d", 320, 640, False)):
            tag = f"{k}-{w}"
            ctx = b.new_context(viewport={"width": w, "height": hgt}, color_scheme="dark" if dark else "light")
            ctx.add_cookies([{"name": "cb_preview", "value": cookie, "domain": host, "path": "/", "secure": base.startswith("https"), "httpOnly": True}])
            pg = ctx.new_page()
            # No paid AI call and no government request from this walk: opening a panel normally starts an AI reading
            # (POST /analyze) and the award-history box asks USAspending.gov. Both are answered here instead; the award
            # answer is a fixed fictional list, used only to test that the panel keeps its place.
            pg.route("**/analyze*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"rec": None, "public": None, "company": None, "ai_unavailable": "walk"})))
            FIRMS = {"scope": {"size": "similar", "max_value": 4000000, "naics": "238160", "state": "VA", "since": "2023-12-25", "awards_read": 3, "complete": True}, "winners": [
                {"name": "EXAMPLE ROOFING CO (FICTIONAL)", "awards": 3, "total": 2100000, "largest": 900000, "latest": "2025-06-01", "agencies": ["Defense Logistics Agency"]}]}
            def _firms(r):
                r.fulfill(status=200, content_type="application/json", body=json.dumps(FIRMS))
            pg.route("**/past-winners*", _firms)
            pg.on("console", lambda m, t=tag: m.type == "error" and probs[t].append("console: " + m.text[:160]))
            pg.on("pageerror", lambda e, t=tag: probs[t].append("pageerror: " + str(e)[:160]))
            pg.on("response", lambda r, t=tag: r.status >= 500 and probs[t].append(f"{r.status} {r.url.split('?')[0][-90:]}"))
            pg.on("requestfailed", lambda r, t=tag: probs[t].append(f"failed {r.url.split('?')[0][:90]} {r.failure or ''}"[:200]))
            try:
                pg.goto(base + "/dashboard", wait_until="domcontentloaded", timeout=60000)
                pg.fill("input[name=email]", f"walk-{k}@constructbid.invalid"); pg.fill("#liPw", pw[k]); pg.click("#loginForm button.primary")
                pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=60000); pg.wait_for_timeout(1500)
                if dark: pg.evaluate("() => { try{ setTheme('dark') }catch(e){} }"); pg.wait_for_timeout(400)
                over = pg.evaluate("() => document.documentElement.scrollWidth - innerWidth")
                P(tag, "signed in | today view | horizontal overflow px", over); shot(pg, f"{tag}-today")
                pg.evaluate("() => go('opps',{tab:'all'})"); pg.wait_for_timeout(1200)
                ov = pg.evaluate("() => document.documentElement.scrollWidth - innerWidth")
                P(tag, "opportunities page overflow px", ov); shot(pg, f"{tag}-opps")
                if ov > 0:
                    P(tag, "widest unclipped elements:", json.dumps(pg.evaluate("""() => { const clip = e => { for (let a = e.parentElement; a; a = a.parentElement) { const o = getComputedStyle(a).overflowX; if (o !== 'visible') return true } return false };
                        return [...document.querySelectorAll('body *')].filter(e => { const r = e.getBoundingClientRect(); return r.right > innerWidth + 1 && r.width > 0 && !clip(e) })
                        .map(e => e.tagName + '.' + String(e.className && e.className.baseVal === undefined ? e.className : '').slice(0,40) + ' w' + Math.round(e.getBoundingClientRect().width) + ' r' + Math.round(e.getBoundingClientRect().right) + ' ' + (e.innerText||'').slice(0,60).replace(/\\s+/g,' ')).slice(0,15) }"""))[:2000])
                for name, nid in cases.items():
                    oid = pg.evaluate("nid => (S.opps.find(o => o.sam_notice_id === nid) || {}).id || null", nid)
                    if not oid: P(tag, name, "not in the list"); continue
                    pg.evaluate("id => setTimeout(() => openOpp(id), 0)", oid); pg.wait_for_timeout(2500)
                    txt = pg.evaluate("() => (document.querySelector('#panel') || document.body).innerText")
                    lines = [l.strip() for l in txt.splitlines() if re.search(r"mile|bond|eligib|set-aside|certif|rental|lease|award|nearby|confirm", l, re.I)]
                    P(tag, name, "panel lines:", " || ".join(dict.fromkeys(lines))[:1400])
                    if name in ("dscr-b70-roof", "mileage") and k == "a" and w == 1280:
                        shot(pg, f"{tag}-{name}")
                        # "Who has won this kind of work nearby": open it (the real click), scroll the panel, and check the
                        # panel keeps its scroll position and open sections when the answer arrives.
                        pg.evaluate("() => { const d=[...document.querySelectorAll('#panel details')].find(d => /Source fields/.test(d.textContent)); if(d) d.open=true }")
                        sm = pg.locator("#panel summary[data-firms]"); sm.scroll_into_view_if_needed(); sm.click()
                        sc = "() => { const ps=[...document.querySelectorAll('#panel, #panel *')].filter(e => e.scrollHeight > e.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(e).overflowY)); return ps.length ? ps[0].scrollTop : null }"
                        y0 = pg.evaluate(sc); pg.wait_for_timeout(3500); y1 = pg.evaluate(sc)
                        st = pg.evaluate("() => [[...document.querySelectorAll('#panel details')].filter(d => d.open).map(d => d.querySelector('summary').textContent.trim().slice(0,40)), (document.querySelector('#panel summary[data-firms]').parentElement.innerText||'').slice(0,240)]")
                        P(tag, "award history: panel scroll before", y0, "after", y1, "| kept" if y0 is not None and abs((y1 or 0) - y0) < 4 else "| MOVED", "| open sections", st[0], "| shows:", st[1].replace("\n", " | "))
                        shot(pg, f"{tag}-award-history")
                    if k == "a" and w == 390 and name == "dscr-b70-roof": shot(pg, f"{tag}-{name}")
                    pg.evaluate("() => { try{ closePanel() }catch(e){ history.back() } }"); pg.wait_for_timeout(500)
                if k == "c" and cases.get("dscr-b70-roof"):
                    # Pursue, start a proposal, answer nothing, look at readiness: must not say ready.
                    oid = pg.evaluate("nid => (S.opps.find(o => o.sam_notice_id === nid) || {}).id", cases["dscr-b70-roof"])
                    pg.evaluate("id => api('/api/opportunities/'+id, {method:'PUT', body: JSON.stringify({status:'pursuing'})})", oid); pg.wait_for_timeout(800)
                    r = pg.evaluate("id => api('/api/proposals', {method:'POST', body: JSON.stringify({opportunity_id:id})}).then(x => ({ok:true, id:x.id||x.proposal_id||null}), e => ({ok:false, e:String(e)}))", oid)
                    P(tag, "proposal start", json.dumps(r)[:200])
                    pg.evaluate("() => go('props')"); pg.wait_for_timeout(1500); shot(pg, f"{tag}-proposals")
                pg.evaluate("() => logout()"); pg.wait_for_timeout(800)
                P(tag, "logged out | sign-in form shown", pg.locator("#loginForm").count() == 1)
            except Exception as e:
                P(tag, "ERROR", type(e).__name__, str(e)[:300]); shot(pg, f"{tag}-error")
            P(tag, "problems", len(probs[tag]), json.dumps(probs[tag][:25])[:2500])
            ctx.close()
        b.close()


def founder(base, cookie, M):
    """The walkthrough company on the deployed site: every page, every proposal step, the real package and Word file."""
    import httpx, io, zipfile
    from app.database import SessionLocal, User
    se = SessionLocal(); u = se.get(User, "usr-demo-founder"); se.close()
    if not u: P("founder: demo company not built (set FOUNDER_DEMO=1)"); return
    tok = M.ct(u.id, u.company_id, 0); c = httpx.Client(base_url=base, timeout=90, cookies={"cb_preview": cookie}, headers={"Authorization": "Bearer " + tok})
    ps = c.get("/api/proposals").json(); L = c.get("/api/opportunities").json(); n = c.get("/api/notifications").json()
    P("founder API: opportunities", len(L), "| proposals", len(ps), "| notifications", len(n["items"]), "unread", n["unread"], "| kinds", dict(collections.Counter(x["kind"] for x in n["items"])), "| all explained", all((x.get("detail") or {}).get("next") for x in n["items"]))
    imp = [x for x in L if x["origin"]["kind"] in ("import", "manual")]
    P("founder labels: records not from SAM.gov", len(imp), "| any official label on them", any(k in ("sam", "text", "award") for x in imp for k in list(x["prov"].values()) + [(z.get("src") or {}).get("k") for z in (x["rec"].get("assess") or {}).get("checks") or []]))
    for p in ps:
        g = c.get("/api/proposals/" + p["id"]).json(); fin = g["readiness"]["ready"]
        z = c.get(f"/api/proposals/{p['id']}/package.zip" + ("?final=1" if fin else "")); names = zipfile.ZipFile(io.BytesIO(z.content)).namelist() if z.status_code == 200 else z.status_code
        d = c.get(f"/api/proposals/{p['id']}/export.docx"); ck = c.post(f"/api/proposals/{p['id']}/check-file", json={"file_data": base64.b64encode(d.content).decode(), "name": "x.docx"}).json()
        P("founder proposal", p["title"][:50], "| ready", fin, "| open", g["readiness"]["blocking"], "| stages", [x["done"] for x in g["pack"]["stages"]], "| zip", names, "| word check", [x["text"][:90] for x in ck.get("results", [])])
        if not fin: P("   final refused:", c.get(f"/api/proposals/{p['id']}/package.zip?final=1").status_code, c.get(f"/api/proposals/{p['id']}/export.docx?final=1").status_code)
    from playwright.sync_api import sync_playwright
    host = base.split("//", 1)[1].split("/")[0]
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("WALK_CHROME") or None)
        for w, h in ((1280, 860), (390, 844)):
            ctx = b.new_context(viewport={"width": w, "height": h}); ctx.add_cookies([{"name": "cb_preview", "value": cookie, "domain": host.split(":")[0], "path": "/", "secure": base.startswith("https"), "httpOnly": True}])
            pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:160])); pg.on("response", lambda r_: r_.status >= 500 and errs.append(f"{r_.status} {r_.url.split('?')[0][-60:]}"))
            pg.route("**/analyze*", lambda r_: r_.fulfill(status=200, content_type="application/json", body='{"rec":null,"public":null,"company":null,"ai_unavailable":"walk"}'))
            pg.add_init_script("localStorage.setItem('cb_token', %s)" % json.dumps(tok)); pg.goto(base + "/dashboard", wait_until="domcontentloaded"); pg.wait_for_function("() => typeof S !== 'undefined' && S.loaded", timeout=60000); ov = {}
            for v in ("today", "opps", "pipe", "cal", "props", "library", "field", "insights", "notif", "company", "settings", "onboarding"):
                pg.evaluate(f"() => go('{v}')"); pg.wait_for_timeout(1300); ov[v] = pg.evaluate("() => document.documentElement.scrollWidth - innerWidth"); shot(pg, f"founder-{v}-{w}")
            part = next(x["id"] for x in ps if "Building 70" in x["title"]); pg.evaluate("i => go('proposal/'+i)", part); pg.wait_for_selector("nav.steps .step", timeout=30000)
            for t in ("req", "work", "pack", "review", "export"):
                pg.click(f'nav.steps [data-ptab="{t}"]'); pg.wait_for_timeout(1000); ov["proposal-" + t] = pg.evaluate("() => document.documentElement.scrollWidth - innerWidth"); shot(pg, f"founder-proposal-{t}-{w}")
            P(f"founder browser {w}: sideways scroll", {k: v for k, v in ov.items() if v > 0} or "none", "| pages", len(ov), "| errors", errs or "none"); ctx.close()
        b.close()


def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or os.environ.get("STAGING_WALK") != "1": return
    if not os.environ.get("PREVIEW_PASSWORD"): P("no staging password; skipped"); return
    import httpx
    import app.main as M
    from app.database import init_db
    init_db()
    base = os.environ.get("WALK_BASE") or "https://" + (os.environ.get("RAILWAY_PUBLIC_DOMAIN") or "constructbid-preview-production.up.railway.app")
    cookie = M._hash_pw(os.environ["PREVIEW_PASSWORD"])
    try:
        st = httpx.get(base + "/api/status", cookies={"cb_preview": cookie}, timeout=30).json()
        P("live staging build", st.get("build"), "| this pre-deploy's build", (os.environ.get("RAILWAY_GIT_COMMIT_SHA") or "")[:7])
    except Exception as e: P("staging status failed", type(e).__name__); return
    pw = setup(M)
    if not pw: return
    cases = match_and_copy(M)
    api_checks(base, cookie, pw, cases)
    if os.environ.get("WALK_SKIP_INSTALL") != "1":
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.49.1"], capture_output=True, text=True)
        if r.returncode: P("pip failed", r.stderr[-300:]); return
        r = subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], capture_output=True, text=True)
        if r.returncode: P("chromium install failed", r.stderr[-300:]); return
    try: founder(base, cookie, M)
    except Exception as e: P("founder ERROR", type(e).__name__, str(e)[:300])
    browser(base, cookie, pw, cases)
    P("done")

if __name__ == "__main__":
    try: main()
    except Exception as e:
        import traceback; P("ERROR", type(e).__name__, str(e)[:300]); traceback.print_exc()
