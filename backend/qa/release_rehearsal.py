"""Release rehearsal: the real server of each release, one after another, on ONE real PostgreSQL database that keeps its data, the way
production will go through them. Every protection is on together and nothing is switched off for the test. Fictional accounts only; nothing leaves this machine.
Steps: 1 live now (c2bd618), 2 package A (17067fb), 3 combined (ee6b185), 4 hardening (d21a240) with a NEW sign-in secret, 5 rollback to combined keeping the new secret."""
import base64, csv, hashlib, hmac, io, json, os, secrets, subprocess, sys, threading, time, http.server
import httpx, psycopg, jwt as J
PY, PG, PORT = sys.executable, 54339, 8791; B = f"http://127.0.0.1:{PORT}"; W = {"live": "/home/claude/hotfix", "A": "/home/claude/hf-ids", "comb": "/home/claude/hf-comb", "hard": "/home/claude/hard"}
SHA = {"live": "c2bd618", "A": "17067fb", "comb": "ee6b185", "hard": "d21a240"}
OLD, NEW, WH, RS = secrets.token_hex(10), secrets.token_urlsafe(64), "whsec_" + secrets.token_hex(12), "whsec_" + base64.b64encode(secrets.token_bytes(24)).decode()
R, step = [], [""]; CHROME = "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome"
def ok(n, c, d=""): R.append((step[0], n, bool(c))); print(("PASS" if c else "FAIL"), step[0], "|", n, "|" if d != "" else "", str(d)[:200], flush=True)
sys.path.insert(0, W["live"] + "/backend/tests")
def sam_file(n=300, drop=0):
    os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_rr.db")
    import test_sync as T; b = io.StringIO(); w = csv.DictWriter(b, fieldnames=T.EXTRACT_HEADER); w.writeheader(); ncs = ["236220", "238160", "238220", "237310", "541330"]
    for i in range(drop, n): w.writerow(T._row(f"{i:032x}", f"FIC-{i:05d}", f"Fictional building repair {W3[i % 20]} {W3[(i // 20) % 20]} wing {i}", naics=ncs[i % 5]))
    return b.getvalue().encode()
W3 = 'oak pine elm ash birch cedar maple fir spruce holly laurel hazel willow aspen alder beech poplar walnut cherry olive'.split()
FILE = {"b": b""}
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.send_header("content-length", str(len(FILE["b"]))); s.send_header("last-modified", time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime())); s.end_headers(); s.wfile.write(FILE["b"])
    do_HEAD = do_GET
    def log_message(s, *a): pass
def server(rel, secret):
    env = {"PATH": os.environ["PATH"], "HOME": "/tmp", "DATABASE_URL": f"postgresql://postgres@127.0.0.1:{PG}/rehearsal", "JWT_SECRET": secret, "CUSTOMER_EMAIL_MODE": "off", "STORE_ALL_NOTICES": "1", "PRUNE_INACTIVE_DAYS": "180",
           "SAM_EXTRACT_URL": "http://127.0.0.1:8792/extract.csv", "EXTRACT_MIN_ROWS": "100", "STRIPE_SECRET_KEY": "sk_test_fictional", "STRIPE_PRICE_ID": "price_fictional", "STRIPE_WEBHOOK_SECRET": WH, "RESEND_WEBHOOK_SECRET": RS, "ADMIN_EMAILS": "owner@fictional-one.example", "DISABLE_SCHEDULER": "1", "CERT_MONITOR": "0", "PYTHONDONTWRITEBYTECODE": "1"}
    lg = open(f"/tmp/rr_{rel}.log", "w"); p = subprocess.Popen([PY, "-m", "uvicorn", "app.main:app", "--port", str(PORT), "--log-level", "warning"], cwd=W[rel] + "/backend", env=env, stdout=lg, stderr=lg)
    for _ in range(80):
        try:
            if httpx.get(B + "/api/status").status_code == 200: break
        except Exception: time.sleep(.25)
    return p
def stop(p): p.terminate(); p.wait(20)
def sql(q, *a):
    with psycopg.connect(f"postgresql://postgres@127.0.0.1:{PG}/rehearsal", autocommit=True) as c: r = c.execute(q, a); return r.fetchall() if r.description else None
A = lambda t, ip="10.1.0.1": {"Authorization": "Bearer " + t, "x-real-ip": ip}
def login(e, p, ip="10.1.0.1", c=httpx): return c.post(B + "/api/login", json={"email": e, "password": p}, headers={"x-real-ip": ip})
def stripe(ev):
    b = json.dumps(ev); t = int(time.time()); s = hmac.new(WH.encode(), f"{t}.{b}".encode(), hashlib.sha256).hexdigest(); return b, {"stripe-signature": f"t={t},v1={s}"}
def resend(ev):
    b = json.dumps(ev); i, t = "msg_" + secrets.token_hex(6), str(int(time.time())); s = base64.b64encode(hmac.new(base64.b64decode(RS[6:]), f"{i}.{t}.{b}".encode(), hashlib.sha256).digest()).decode(); return b, {"svix-id": i, "svix-timestamp": t, "svix-signature": "v1," + s}
def prints(): return {t: (sql(f"SELECT count(*), coalesce(md5(string_agg(md5(x::text), '' ORDER BY x::text)),'') FROM {t} x")[0]) for t in ("users", "companies", "documents", "projects", "saved_searches")}
S = {}
def common(tag, rel):
    """What must work after every release."""
    t = S["tok"]; ok("old password signs in", (r := login("owner@fictional-one.example", "sixsix")).status_code == 200); t = S["tok"] = r.json()["token"]; ok("wrong password refused", login("owner@fictional-one.example", "nope-nope-no", "10.9.9.9").status_code == 401)
    L = httpx.get(B + "/api/opportunities", headers=A(t)).json(); L = L if isinstance(L, list) else L.get("opportunities", []); ids = {o["id"] for o in L}; ok("every opportunity saved before is still there", S["ids"] <= ids, f"{len(ids)} now, {len(S['ids'])} before"); S["ids"] = ids
    o = next(o for o in L if o["id"] == S["opp"]); ok("its status and note are unchanged", (o["status"], o["notes"]) == ("pursuing", "call the CO"), (o["status"], o["notes"]))
    u = httpx.get(B + "/api/links/mine", params={"opp": S["opp"]}, headers=A(t)).json()["url"]; q = dict(httpx.URL(u).params); ok("a link to a saved opportunity opens it", httpx.get(B + "/api/links/resolve", params=q, headers=A(t)).json().get("status") in ("ok", "closed"))
    t2 = login("owner@fictional-two.example", "longer-pass-two", "10.2.0.1").json()["token"]; ok("another company can't see or change it", httpx.put(B + f"/api/opportunities/{S['opp']}", json={"notes": "x"}, headers=A(t2)).status_code == 404 and not ({o["id"] for o in httpx.get(B + "/api/opportunities", headers=A(t2)).json()} & ids))
    d = httpx.get(B + f"/api/documents/{S['doc']}", headers=A(t)); ok("a document uploaded earlier opens, byte for byte", d.status_code == 200 and hashlib.sha256(d.json()["file_data"].encode()).hexdigest() == S["dsum"]); ok("another company can't open it", httpx.get(B + f"/api/documents/{S['doc']}", headers=A(t2)).status_code == 404)
    FILE["b"] = sam_file(S["n"] + 25, S["drop"]); S["n"] += 25; n0 = sql("SELECT count(*) FROM public_notices")[0][0]; r = httpx.post(B + "/api/admin/sync-now", headers=A(t), timeout=120); c = sql("SELECT status, counts FROM sync_runs WHERE kind='extract' ORDER BY started_at DESC LIMIT 1")[0]; c1 = c[1] if isinstance(c[1], dict) else json.loads(c[1])
    ok("a SAM.gov import runs, adds the new notices, keeps every row", r.status_code == 200 and c[0] == "success" and sql("SELECT count(*) FROM public_notices")[0][0] == n0 + 25 and not c1.get("pruned"), {k: c1.get(k) for k in ("rows", "new", "deactivated", "pruned")})
    m = sql("SELECT status, counts FROM sync_runs WHERE kind='match' ORDER BY started_at DESC LIMIT 1")[0]; ok("matching finishes for every company", m[0].startswith("success"), m[1]); ok("no duplicate opportunities", sql("SELECT count(*) FROM (SELECT 1 FROM opportunities WHERE sam_notice_id<>'' GROUP BY company_id, sam_notice_id HAVING count(*)>1) x")[0][0] == 0)
    S["ids"] = {o["id"] for o in httpx.get(B + "/api/opportunities", headers=A(t)).json()}
    b, h = stripe({"id": "evt_" + secrets.token_hex(5), "object": "event", "type": "invoice.paid", "data": {"object": {"id": "in_x", "object": "invoice"}}}); ok("a signed Stripe message is accepted and an unsigned one refused", httpx.post(B + "/api/stripe-webhook", content=b, headers=h).status_code == 200 and httpx.post(B + "/api/stripe-webhook", content=b).status_code == 400)
    b, h = resend({"type": "email.delivered", "data": {"email_id": "none"}}); ok("a signed email-service message is accepted", httpx.post(B + "/api/webhooks/resend", content=b, headers=h).status_code == 200)
    r = httpx.post(B + "/api/ask-ai", headers=A(t), json={"opportunity_id": S["opp"], "question": "x", "messages": [{"role": "user", "content": "x"}]}); ok("paid AI is off", r.status_code == 400 and "configured" in r.text); ok("no customer email went out", sql("SELECT count(*) FROM email_log WHERE status NOT LIKE 'suppressed%%'")[0][0] == 0)
    for p in ("/", "/dashboard", "/api/status", "/api/health/sync"): ok("page " + p, httpx.get(B + p).status_code == 200)
def main():
    PB = "/usr/lib/postgresql/16/bin/"; D = "/tmp/rr_pg"; subprocess.run(f"rm -rf {D}; mkdir {D}; chown postgres {D}; cd /tmp; su postgres -c '{PB}initdb -D {D} -A trust >/dev/null && {PB}pg_ctl -D {D} -o \"-p {PG} -c listen_addresses=127.0.0.1 -k /tmp\" -l {D}/log -w start >/dev/null && {PB}createdb -h 127.0.0.1 -p {PG} rehearsal'", shell=True, check=True)
    hs = http.server.ThreadingHTTPServer(("127.0.0.1", 8792), H); threading.Thread(target=hs.serve_forever, daemon=True).start(); p = None
    try:
        for d, want in W.items(): ok("the exact commit is under test: " + SHA[d], subprocess.run(["git", "-C", want, "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True).stdout.strip() == SHA[d] and not subprocess.run(["git", "-C", want, "status", "--short", "-uno"], capture_output=True, text=True).stdout.strip())
        step[0] = "1 live now"; p = server("live", OLD)
        for e, pw, n, ip in (("owner@fictional-one.example", "sixsix", "Fictional One Builders", "10.1.0.1"), ("owner@fictional-two.example", "longer-pass-two", "Fictional Two Roofing", "10.2.0.1")):
            r = httpx.post(B + "/api/signup", json={"email": e, "password": pw, "company_name": n, "name": "Owner"}, headers={"x-real-ip": ip}); assert r.status_code == 200, r.text; t = r.json()["token"]
            assert httpx.put(B + "/api/company", headers=A(t), json={"naics": ["236220", "238160"] if "one" in e else ["238220"], "regions": ["VA"], "services": ["building repair"], "certifications": ["SDVOSB"]}).status_code == 200
        t = S["tok"] = login("owner@fictional-one.example", "sixsix").json()["token"]; S["n"], S["drop"], S["ids"] = 300, 0, set(); FILE["b"] = sam_file(); r = httpx.post(B + "/api/admin/sync-now", headers=A(t), timeout=120)
        L = httpx.get(B + "/api/opportunities", headers=A(t)).json(); ok("matching gave the company opportunities", len(L) > 20, len(L)); S["ids"] = {o["id"] for o in L}; S["opp"] = L[0]["id"]; httpx.put(B + f"/api/opportunities/{S['opp']}", json={"status": "pursuing", "notes": "call the CO"}, headers=A(t))
        f = "data:application/pdf;base64," + base64.b64encode(b"%PDF-1.4 fictional " + secrets.token_bytes(3_000_000)).decode(); S["dsum"] = hashlib.sha256(f.encode()).hexdigest(); S["doc"] = httpx.post(B + "/api/documents", json={"name": "Insurance.pdf", "file_data": f, "file_type": "application/pdf"}, headers=A(t), timeout=60).json()["id"]
        r = httpx.post(B + "/api/invite-member", json={"email": "old-member@fictional-one.example", "password": "member-six"}, headers=A(t)); S["mem"] = r.json()["id"]; S["memtok"] = login("old-member@fictional-one.example", "member-six").json()["token"]; S["oldlink"] = dict(httpx.URL(httpx.get(B + "/api/links/mine", params={"opp": S["opp"]}, headers=A(t)).json()["url"]).params)
        common("live", "live"); base = prints(); stop(p)
        for s, rel in (("2 package A", "A"), ("3 combined hotfix", "comb")):
            step[0] = s; p = server(rel, OLD); ok("a session from before the release still works", httpx.get(B + "/api/me", headers=A(S["memtok"])).status_code == 200); common(s, rel); now = prints(); ok("accounts, companies, documents and searches are byte for byte the same", now == base, {k: now[k][0] for k in now})
            new = [i for i in S["ids"] if len(i) > 14]; ok("new opportunity numbers are 16 characters, old ones untouched", new and any(len(i) == 12 for i in S["ids"]), f"{len(new)} new style, {len(S['ids']) - len(new)} old style")
            if rel == "comb":
                codes = [login("owner@fictional-one.example", "bad-guess", "66.0.0.1").status_code for _ in range(10)]; ok("guessing is stopped after 8 wrong passwords", codes == [401] * 8 + [429] * 2, codes); ok("the owner still gets in from their own connection", login("owner@fictional-one.example", "sixsix").status_code == 200)
            stop(p)
        step[0] = "4 hardening + new secret"; p = server("hard", NEW)
        ok("every session from before is ended", [httpx.get(B + "/api/me", headers=A(x)).status_code for x in (S["tok"], S["memtok"])] == [401, 401]); forged = J.encode({"user_id": S["mem"], "company_id": "x", "exp": 4102444800}, OLD, algorithm="HS256"); ok("the old secret can no longer make a working session", httpx.get(B + "/api/me", headers=A(forged)).status_code == 401)
        common("hard", "hard"); t = S["tok"]; ok("an email link signed with the old secret is refused, not opened for someone else", httpx.get(B + "/api/links/resolve", params=S["oldlink"], headers=A(t)).json().get("status") == "invalid", "signed links in emails already delivered stop working"); ok("accounts, companies, documents and searches are byte for byte the same", prints() == base)
        ok("people with short old passwords still sign in", login("old-member@fictional-one.example", "member-six").status_code == 200)
        m = login("old-member@fictional-one.example", "member-six").json()["token"]; ok("the member is in", httpx.get(B + "/api/opportunities", headers=A(m)).status_code == 200); httpx.post(B + "/api/remove-member", json={"member_id": S["mem"]}, headers=A(t)); ok("a removed member is out at the very next click, on every page", {httpx.get(B + x, headers=A(m)).status_code for x in ("/api/me", "/api/opportunities", "/api/documents", "/api/company")} == {401}); ok("and can't sign in again", login("old-member@fictional-one.example", "member-six").status_code == 401)
        a, b_ = (login("owner@fictional-two.example", "longer-pass-two", ip).json()["token"] for ip in ("10.2.0.1", "10.2.0.2")); ok("a weak new password is refused", httpx.post(B + "/api/update-account", json={"password": "password123"}, headers=A(a)).status_code == 400); n = httpx.post(B + "/api/update-account", json={"password": "river-anchor-maple"}, headers=A(a)).json()["token"]
        ok("changing the password keeps this browser and ends the others", [httpx.get(B + "/api/me", headers=A(x)).status_code for x in (n, a, b_)] == [200, 401, 401]); ok("the new password signs in and the old one doesn't", [login("owner@fictional-two.example", x, "10.2.0.3").status_code for x in ("river-anchor-maple", "longer-pass-two")] == [200, 401]); httpx.post(B + "/api/update-account", json={"password": "longer-pass-two"}, headers=A(n))
        su = lambda ip, i: httpx.post(B + "/api/signup", json={"email": f"p{i}-{ip[-1]}@fictional-three.example", "password": "three-plain-words", "company_name": "Fictional Three", "name": "N"}, headers={"x-real-ip": ip}).status_code
        got = [su("10.3.0.1", i) for i in range(6)]; ok("five real sign-ups from one office go through, the sixth in an hour waits", got == [200] * 5 + [429], got); ok("another office isn't affected", su("10.3.0.2", 9) == 200)
        t = S["tok"] = login("owner@fictional-one.example", "sixsix").json()["token"]; pdf = lambda mb: "data:application/pdf;base64," + base64.b64encode(b"%PDF-1.4" + secrets.token_bytes(int(mb * 1e6))).decode()
        r = httpx.post(B + "/api/documents", json={"name": "Plans.pdf", "file_data": pdf(11), "file_type": "application/pdf"}, headers=A(t), timeout=60); ok("an 11 MB file uploads", r.status_code == 200, r.status_code)
        try: cd = httpx.post(B + "/api/documents", json={"name": "Huge.pdf", "file_data": pdf(20)}, headers=A(t), timeout=60).status_code
        except httpx.TransportError as x: cd = type(x).__name__
        ok("a 20 MB file is refused", cd == 413 or "Write" in str(cd) or "Remote" in str(cd) or "Read" in str(cd), cd); ok("the site is still up after it", httpx.get(B + "/api/status").status_code == 200)
        ok("an oversized ordinary request is refused", httpx.post(B + "/api/content-snippets", json={"title": "x" * (3 << 20)}, headers=A(t)).status_code == 413); codes = [login("owner@fictional-two.example", "bad-guess", "66.0.0.2").status_code for _ in range(9)]; ok("password guessing limit works with everything else on", codes == [401] * 8 + [429], codes)
        ok("the address list is closed", {httpx.get(B + x).status_code for x in ("/docs", "/redoc", "/openapi.json")} == {404}); h = httpx.get(B + "/dashboard").headers; ok("other sites can't frame the app", h.get("x-frame-options") == "DENY" and "frame-ancestors" in h.get("content-security-policy", "")); ok("no protection is switched off", not [k for k in os.environ if k.startswith("HARDEN_")]); c = httpx.Client(); r = login("owner@fictional-one.example", "sixsix", c=c); ok("the remembered-browser cookie is HttpOnly", "httponly" in r.headers.get("set-cookie", "").lower())
        try: browser(t)
        except Exception as x: ok("browser walk", False, f"{type(x).__name__} {x}")
        stop(p); S["tok"] = login if False else t
        step[0] = "5 rollback, new secret kept"; p = server("comb", NEW); ok("sessions made by the hardening release still work after a rollback", httpx.get(B + "/api/me", headers=A(t)).status_code == 200); common("back", "comb"); ok("a session made with the old secret is still refused", httpx.get(B + "/api/me", headers=A(forged)).status_code == 401); stop(p)
        for rel in ("live", "A", "comb", "hard"): x = [l for l in open(f"/tmp/rr_{rel}.log") if "Traceback" in l or "Error" in l]; step[0] = "logs"; ok("no errors in the server log: " + rel, not x, x[:2])
    finally:
        if p and p.poll() is None: p.kill()
        subprocess.run(f"cd /tmp; su postgres -c '{PB}pg_ctl -D {D} -m immediate stop' >/dev/null", shell=True)
    print("DONE", sum(c for *_, c in R), "passed", sum(not c for *_, c in R), "failed"); json.dump(R, open("/tmp/rr.json", "w"))
def browser(t):
    from playwright.sync_api import sync_playwright as P
    with P() as pw:
        b = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]); pg = b.new_page(); er = []; pg.on("pageerror", lambda e: er.append(str(e))); pg.goto(B + "/dashboard"); pg.wait_for_timeout(600); pg.evaluate("t=>localStorage.setItem('cb_token',t)", "x")
        pg.goto(B + "/dashboard"); pg.wait_for_timeout(1200); ok("an ended session shows the sign-in page", pg.locator("input[type=password]").first.is_visible())
        pg.locator("input[type=email]").first.fill("owner@fictional-one.example"); pg.locator("input[type=password]").first.fill("sixsix"); pg.keyboard.press("Enter"); pg.wait_for_timeout(2500); tx = pg.inner_text("body"); ok("signing in through the real page opens the dashboard", "Fictional" in tx and not pg.locator("input[type=password]").first.is_visible(), er[:2]); pg.screenshot(path="/tmp/rr_dash.png"); ok("no page errors", not er, er[:2]); b.close()
main()
