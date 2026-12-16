"""Post-release check of production, run from the staging container (which has a browser) against the live site.

Signs in to the isolated internal verification companies only (never a customer account), asks production for the exact
email links of a few of company A's opportunities, opens them in Chromium on desktop and iPhone size and checks the right
opportunity opens; checks signed-out sign-in, the wrong-account message (company B), settings, both domains, HTTPS and
redirects, certificates and the sync health endpoint. Results go to the log; screenshots go to the approved test address.
No passwords, tokens or links are printed."""
import os, sys, re, json, time, ssl, socket, base64, subprocess, html as H
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit(0)
from datetime import datetime

def out(*a): print("[PRODCHECK]", *a, flush=True)
PW = os.environ.get("VERIFY_PASSWORD", "")
if len(PW) < 24: out("no verification password available; skipping"); sys.exit(0)
if os.environ.get("LINKCHECK_SKIP_INSTALL") != "1":
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright==1.49.1"], capture_output=True, text=True)
    if r.returncode: out("pip failed"); sys.exit(0)
    r = subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], capture_output=True, text=True)
    if r.returncode: out("chromium install failed"); sys.exit(0)
import httpx
BASE = os.environ.get("PRODCHECK_BASE", "https://constructbidai.com")
A, B = "verify-a@constructbid.invalid", "verify-b@constructbid.invalid"
results, shots = [], []
def check(name, ok, detail=""):
    results.append((name, bool(ok))); out(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))

# --- domains, HTTPS, redirects, certificates, health
for host in ("constructbidai.com", "www.constructbidai.com"):
    try:
        r = httpx.get(f"http://{host}/", follow_redirects=False, timeout=20)
        check(f"http-redirects-to-https {host}", r.status_code in (301, 302, 307, 308) and r.headers.get("location", "").startswith(f"https://{host}"), f"{r.status_code}")
        for path in ("/", "/dashboard", "/api/health/sync"):
            r = httpx.get(f"https://{host}{path}", timeout=30); check(f"https {host}{path}", r.status_code == 200, str(r.status_code))
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=15) as sk, ctx.wrap_socket(sk, server_hostname=host) as t:
            exp = datetime.strptime(t.getpeercert()["notAfter"], "%b %d %H:%M:%S %Y %Z"); days = (exp - datetime.utcnow()).days
        check(f"certificate {host}", days > 21, f"valid, expires {exp:%Y-%m-%d} ({days} days)")
    except Exception as e: check(f"domain {host}", False, type(e).__name__)
try:
    h = httpx.get(BASE + "/api/health/sync", timeout=30).json()
    check("sam-sync-health", h.get("ok") is True, json.dumps({k: h.get(k) for k in list(h)[:6]})[:300])
except Exception as e: check("sam-sync-health", False, type(e).__name__)

# --- authentication and links
api = httpx.Client(base_url=BASE, timeout=30)
def token(email):
    r = api.post("/api/login", json={"email": email, "password": PW}); return r.json().get("token") if r.status_code == 200 else None
ta, tb = token(A), token(B)
check("api-sign-in verification A and B", ta and tb)
if not (ta and tb): out(f"RESULT {sum(o for _, o in results)}/{len(results)} passed"); sys.exit(0)
check("wrong-password-rejected", api.post("/api/login", json={"email": A, "password": PW + "x"}).status_code in (400, 401))
opps = api.get("/api/opportunities", headers={"Authorization": "Bearer " + ta}).json()
today = datetime.utcnow().date().isoformat()
pick = [o for o in opps if (o.get("due_date") or "") >= today][:3]
closed = next((o for o in opps if o.get("due_date") and o["due_date"] < today), None)
cases = [(f"card-{i+1}", o) for i, o in enumerate(pick)] + ([("closed-opportunity", closed)] if closed else [])
links = {n: api.get("/api/links/mine", params={"opp": o["id"]}, headers={"Authorization": "Bearer " + ta}).json() for n, o in cases}
check("verification A has opportunities to test", len(pick) >= 1, f"{len(opps)} opportunities, {len(pick)} open used")
check("links for another company's opportunity are refused",
      api.get("/api/links/mine", params={"opp": pick[0]["id"]}, headers={"Authorization": "Bearer " + tb}).status_code == 404 if pick else False)
from playwright.sync_api import sync_playwright
def vis(pg, sel):
    try: return pg.locator(sel).first.is_visible()
    except Exception: return False
def state(pg):
    return {"detail": vis(pg, "#page-detail"), "title": (pg.locator("#breadcrumb-title").first.text_content() or "").strip() if vis(pg, "#page-detail") else "",
            "settings": vis(pg, "#page-profile"), "login": vis(pg, "#page-auth"),
            "banner": (pg.locator("#link-notice").first.text_content() or "").strip()[:160] if vis(pg, "#link-notice") else ""}
def login(pg, email):
    pg.fill("#login-email", email); pg.fill("#login-password", PW); pg.click("#login-btn"); pg.wait_for_timeout(3500)
def snap(pg, name):
    p = f"/tmp/prod-{name}.png"; pg.screenshot(path=p); shots.append((name, p))
def same(t, o): return bool(t) and (o.get("title") or "").startswith(t[:30])
with sync_playwright() as p:
    b = p.chromium.launch()
    for mobile in (False, True):
        tag = "-iphone" if mobile else "-desktop"
        mk = lambda: b.new_context(**(p.devices["iPhone 13"] if mobile else {"viewport": {"width": 1366, "height": 900}}))
        ctx = mk(); pg = ctx.new_page(); pg.goto(BASE + "/dashboard"); pg.wait_for_timeout(2000); login(pg, A)
        check("browser-sign-in" + tag, not vis(pg, "#page-auth"))
        for n, o in cases:
            pg.goto(links[n]["url"]); pg.wait_for_timeout(4000); s = state(pg)
            ok = s["detail"] and same(s["title"], o) and (n != "closed-opportunity" or "closed on" in s["banner"])
            check(n + tag, ok, f"opened {s['title'][:60]!r}"); snap(pg, n + tag)
        pg.goto(links[cases[0][0]]["settings_url"]); pg.wait_for_timeout(3500)
        check("settings-button" + tag, state(pg)["settings"]); snap(pg, "settings" + tag); ctx.close()
        n, o = cases[0]
        ctx = mk(); pg = ctx.new_page(); pg.goto(links[n]["url"].replace("https://constructbidai.com", "https://www.constructbidai.com")); pg.wait_for_timeout(3000)
        s0 = state(pg); snap(pg, "signed-out-prompt" + tag); login(pg, A); s = state(pg)
        check("signed-out-then-sign-in (www)" + tag, s0["login"] and s["detail"] and same(s["title"], o), f"opened {s['title'][:60]!r}")
        snap(pg, "signed-out-after-sign-in" + tag); ctx.close()
        ctx = mk(); pg = ctx.new_page(); pg.goto(BASE + "/dashboard"); pg.wait_for_timeout(2000); login(pg, B)
        pg.goto(links[n]["url"]); pg.wait_for_timeout(4000); s = state(pg); body = pg.locator("body").inner_text()
        leak = any((c.get("title") or "")[:25] in body for _, c in cases)
        check("wrong-account" + tag, not s["detail"] and "different ConstructBid account" in s["banner"] and not leak, f"other company's titles visible: {leak}")
        snap(pg, "wrong-account" + tag); ctx.close()
    b.close()
n_ok = sum(o for _, o in results); out(f"RESULT {n_ok}/{len(results)} passed")
to = next((a for a in sorted(x.strip() for x in os.environ.get("CUSTOMER_EMAIL_TEST_ADDRESSES", "").split(",")) if a and a != "support@constructbidai.com"), None)
if to and os.environ.get("RESEND_API_KEY") and shots:
    rows = "".join(f"<li>{'PASS' if ok else 'FAIL'}: {H.escape(n)}</li>" for n, ok in results)
    att = [{"filename": f"{n}.png", "content": base64.b64encode(open(pth, "rb").read()).decode()} for n, pth in shots]
    r = httpx.post("https://api.resend.com/emails", headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"]}, timeout=60, json={
        "from": os.environ.get("NOTIFY_FROM", "ConstructBid AI <notifications@mail.constructbidai.com>"), "to": [to],
        "subject": f"[Production check] {n_ok} of {len(results)} checks passed",
        "html": "<p>Live production checks using the internal verification companies only. Screenshots attached.</p><ul>" + rows + "</ul>", "attachments": att})
    out("screenshots emailed to the test address:", r.status_code)
