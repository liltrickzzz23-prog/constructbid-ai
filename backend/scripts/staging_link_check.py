"""Staging only. Real-browser check of the email links against staging's own data, with screenshots.

Starts a private copy of the app on 127.0.0.1 inside this staging container (the public password gate isn't involved),
installs Chromium, signs in with the staging-only review logins, opens the exact links the email templates produce for the
review account, and checks the opportunity that opens is the one the link names. Results go to the log; the screenshots go
by email to the approved test address only."""
import os, sys, re, json, time, base64, subprocess, html as H
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit(0)
from datetime import date

def out(*a): print("[LINKCHECK]", *a, flush=True)

subprocess.run([sys.executable, "scripts/staging_review_accounts.py"], check=False)
if os.environ.get("LINKCHECK_SKIP_INSTALL") != "1":
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.49.1"], capture_output=True, text=True)
    if r.returncode: out("pip failed:", r.stderr[-300:]); sys.exit(0)
    r = subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], capture_output=True, text=True)
    if r.returncode: out("chromium install failed:", (r.stderr or r.stdout)[-400:]); sys.exit(0)
    out("chromium installed")

PORT = 8099; BASE = f"http://127.0.0.1:{PORT}"
env = dict(os.environ); env.update(DISABLE_BACKGROUND_JOBS="1", PORT=str(PORT))   # the password gate stays on; the browser signs in to it
srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)], env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    import httpx
    for _ in range(60):
        try:
            if httpx.get(BASE + "/dashboard", timeout=2, auth=("check", os.environ.get("PREVIEW_PASSWORD", ""))).status_code == 200: break
        except Exception: pass
        time.sleep(1)
    from app.database import SessionLocal, User, Company, Opportunity
    import app.main as m
    from app import email_templates as TPL, fit as FIT, links as LINKS
    se = SessionLocal()
    rev = se.query(User).filter(User.email == "review-patriot@constructbid.test").first()
    if not rev: out("review login missing"); sys.exit(0)
    comp = se.get(Company, rev.company_id); cd = m.c2d(comp); today = date.today().isoformat()
    allo = [m.o2d(o) for o in se.query(Opportunity).filter(Opportunity.company_id == comp.id).all()]
    open_ = [o for o in allo if (o.get("due_date") or "") >= today]
    for o in open_: o.update(m.score(o, cd))
    ranked = FIT.email_order(open_, cd)[:3]
    _, html, _ = TPL.notification(cd, ranked)                      # the alert exactly as the templates build it
    pub = LINKS.base_url()
    hrefs = []
    for h in re.findall(r'href="([^"]+)"', html):
        h = H.unescape(h)
        if "opp=" in h and h not in hrefs: hrefs.append(h)
    title = {o["id"]: (o["title"] or "").strip() for o in allo}   # the dashboard shows the title as SAM.gov gives it
    closed = next((o for o in allo if o.get("due_date") and o["due_date"] < today), None)
    cases = [(f"alert-card-{i+1}", h, re.search(r"opp=([^&]+)", h).group(1)) for i, h in enumerate(hrefs)]
    if closed: cases.append(("closed-opportunity", LINKS.opp_link(comp.id, closed), closed["id"]))
    settings = LINKS.settings_link(comp.id)
    se.close()
    PW = os.environ["REVIEW_PASSWORD"]
    from playwright.sync_api import sync_playwright
    shots, results = [], []
    def local(u): return u.replace(pub, BASE)
    def login(pg, email):
        pg.fill("#login-email", email); pg.fill("#login-password", PW); pg.click("#login-btn"); pg.wait_for_timeout(3000)
    def vis(pg, sel):
        try: return pg.locator(sel).first.is_visible()
        except Exception: return False
    def state(pg):
        return {"detail": vis(pg, "#page-detail"), "title": (pg.locator("#breadcrumb-title").first.text_content() or "").strip() if vis(pg, "#page-detail") else "",
                "settings": vis(pg, "#page-profile"), "login": vis(pg, "#page-auth"),
                "banner": (pg.locator("#link-notice").first.text_content() or "").strip()[:160] if vis(pg, "#link-notice") else ""}
    def snap(pg, name):
        p = f"/tmp/{name}.png"; pg.screenshot(path=p); shots.append((name, p))
    def check(name, ok, detail):
        results.append((name, ok)); out(("PASS " if ok else "FAIL ") + name + " | " + detail)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for mobile in (False, True):
            tag = "-iphone" if mobile else "-desktop"
            gate = {"http_credentials": {"username": "check", "password": os.environ.get("PREVIEW_PASSWORD", "")}}
            mk = lambda: b.new_context(**(p.devices["iPhone 13"] if mobile else {"viewport": {"width": 1366, "height": 900}}), **gate)
            # signed in, clicking each card
            ctx = mk(); pg = ctx.new_page(); pg.goto(BASE + "/dashboard"); pg.wait_for_timeout(1500); login(pg, "review-patriot@constructbid.test")
            for name, link, oid in cases:
                pg.goto(local(link)); pg.wait_for_timeout(3500); s = state(pg); want = title.get(oid, "")
                ok = bool(s["detail"] and s["title"] and want and want.startswith(s["title"][:30]))
                if name == "closed-opportunity": ok = ok and "closed on" in s["banner"]
                check(name + tag, ok, f"opened: {s['title'][:60]!r}; expected: {want!r}; note: {s['banner'][:80]!r}")
                snap(pg, name + tag)
            pg.goto(local(settings)); pg.wait_for_timeout(3000); s = state(pg)
            check("settings-button" + tag, s["settings"], "Company settings page shown" if s["settings"] else str(s)); snap(pg, "settings-button" + tag)
            ctx.close()
            # signed out: link survives sign-in
            name, link, oid = cases[0]
            ctx = mk(); pg = ctx.new_page(); pg.goto(local(link)); pg.wait_for_timeout(2500); s0 = state(pg)
            snap(pg, "signed-out-sign-in-prompt" + tag)
            login(pg, "review-patriot@constructbid.test"); s = state(pg); want = title.get(oid, "")
            check("signed-out-then-sign-in" + tag, s0["login"] and s["detail"] and bool(s["title"]) and want.startswith(s["title"][:30]), f"after sign-in opened: {s['title'][:60]!r}")
            snap(pg, "signed-out-after-sign-in" + tag); ctx.close()
            # wrong account
            ctx = mk(); pg = ctx.new_page(); pg.goto(BASE + "/dashboard"); pg.wait_for_timeout(1500); login(pg, "review-other@constructbid.test")
            pg.goto(local(link)); pg.wait_for_timeout(3500); s = state(pg); body = pg.locator("body").inner_text()
            leak = any(title[o][:25] in body for _, _, o in cases if title.get(o))
            check("wrong-account" + tag, (not s["detail"]) and "different ConstructBid account" in s["banner"] and not leak,
                  f"message: {s['banner'][:90]!r}; other company's titles visible: {leak}")
            snap(pg, "wrong-account-message" + tag)
            btn = pg.locator("#link-notice button", has_text="Sign in with a different account")
            if btn.count():
                btn.first.click(); pg.wait_for_timeout(2000); login(pg, "review-patriot@constructbid.test"); s = state(pg)
                check("wrong-account-switch" + tag, s["detail"] and bool(s["title"]) and title.get(oid, "").startswith(s["title"][:30]), f"after switching opened: {s['title'][:60]!r}")
                snap(pg, "wrong-account-after-switch" + tag)
            ctx.close()
        b.close()
    n_ok = sum(ok for _, ok in results); out(f"RESULT {n_ok}/{len(results)} passed")
    to = next((a for a in sorted(m.EMAIL.test_addresses()) if a != "support@constructbidai.com"), None)
    if to and os.environ.get("RESEND_API_KEY"):
        rows = "".join(f"<li>{'PASS' if ok else 'FAIL'}: {H.escape(n)}</li>" for n, ok in results)
        att = [{"filename": f"{n}.png", "content": base64.b64encode(open(pth, "rb").read()).decode()} for n, pth in shots]
        r = httpx.post("https://api.resend.com/emails", headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"]}, timeout=60, json={
            "from": os.environ.get("NOTIFY_FROM", "ConstructBid AI <notifications@mail.constructbidai.com>"), "to": [to],
            "subject": f"[Staging check] Email links: {n_ok} of {len(results)} checks passed",
            "html": f"<p>Real Chromium on staging data (desktop and iPhone size), opening the exact links the alert email produces for {H.escape(comp.name)}. "
                    f"Screenshots attached.</p><ul>{rows}</ul>", "attachments": att})
        out("screenshots emailed to test address:", r.status_code)
finally:
    srv.terminate()
