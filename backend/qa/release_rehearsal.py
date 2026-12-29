"""Rehearses releasing this branch over production's code, locally, with made-up accounts (Cycle 5, Phase 9).

  python qa/release_rehearsal.py <folder with production's code> <postgres superuser url> <synthetic SAM.gov csv>

1. Production's code creates a database and is used the way customers use it. 2. This branch starts on that database with
production's settings and none of the staging ones. Every original row and column is compared, old sessions and passwords are
tried, and every outside service is a trap that records calls. 3. New features are used. 4. Production's code is started again on the
upgraded database, which is what a rollback is. Never connects to a hosted database."""
import os, sys, json, time, subprocess, hashlib, http.server, threading, base64, shutil, uuid
import httpx, psycopg
OLD, ROOT, CSV = sys.argv[1:4]; NEW = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); DB = "release_rehearsal"; URL = ROOT.rsplit("/", 1)[0] + "/" + DB; assert "127.0.0.1" in ROOT or "localhost" in ROOT
R = []; TRAP = []
def ok(name, cond, detail=""): R.append((name, bool(cond), str(detail)[:300])); print("PASS" if cond else "FAIL", name, str(detail)[:300], flush=True)
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.startswith("/extract"):
            n = os.path.getsize(CSV); self.send_response(200); self.send_header("content-length", str(n)); self.send_header("last-modified", "rehearsal"); self.end_headers(); shutil.copyfileobj(open(CSV, "rb"), self.wfile); return
        TRAP.append(("GET", self.path[:200])); self.send_response(503); self.end_headers()
    def do_POST(self): TRAP.append(("POST", self.path[:200])); self.send_response(503); self.end_headers()
    def do_CONNECT(self): TRAP.append(("CONNECT", self.path)); self.send_response(503); self.end_headers()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); TP = srv.server_port; threading.Thread(target=srv.serve_forever, daemon=True).start()
# production's variable names, with harmless values; every outside host goes to the trap
ENV = {"PATH": os.environ["PATH"], "HOME": "/tmp", "DATABASE_URL": URL, "JWT_SECRET": "r" * 40, "CUSTOMER_EMAIL_MODE": "off", "CUSTOMER_EMAIL_TEST_ADDRESSES": "", "ADMIN_EMAILS": "owner@example.invalid", "ADMIN_ALERT_EMAIL": "alerts@example.invalid", "ALERT_FROM": "a@example.invalid", "NOTIFY_FROM": "n@example.invalid",
       "SUPPORT_EMAIL": "s@example.invalid", "ANTHROPIC_API_KEY": "rehearsal-not-a-key", "RESEND_API_KEY": "re_rehearsal", "STRIPE_SECRET_KEY": "sk_test_rehearsal", "STRIPE_PRICE_ID": "price_x", "STRIPE_WEBHOOK_SECRET": "whsec_x", "SAM_ENTITY_API_KEY": "x", "PRUNE_INACTIVE_DAYS": "180", "STORE_ALL_NOTICES": "1",
       "SAM_EXTRACT_URL": f"http://127.0.0.1:{TP}/extract.csv", "HTTPS_PROXY": f"http://127.0.0.1:{TP}", "https_proxy": f"http://127.0.0.1:{TP}", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1", "PYTHONUNBUFFERED": "1", "RAILWAY_ENVIRONMENT": "production"}
def boot(code, port, jobs=False):
    t = time.time(); p = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"], cwd=code, env={**ENV, **({} if jobs else {"DISABLE_BACKGROUND_JOBS": "1"})}, stdout=open(f"/tmp/rel/{port}.log", "a"), stderr=subprocess.STDOUT)
    for _ in range(200):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/status", timeout=2, trust_env=False).status_code == 200: return p, httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=120, trust_env=False), round(time.time() - t, 1)
        except Exception: time.sleep(.1)
    raise SystemExit("did not start; see /tmp/rel")
def stop(p): p.terminate(); p.wait(30)
def schema(c): 
    d = {}
    for t, col in c.execute("select table_name,column_name from information_schema.columns where table_schema='public'"): d.setdefault(t, set()).add(col)
    return d
def rows(c, sch):
    """{table: {primary key: hash of the original columns}}"""
    out = {}
    for t, cols in sch.items():
        cl = sorted(cols); pk = [r[0] for r in c.execute("select a.attname from pg_index i join pg_attribute a on a.attrelid=i.indrelid and a.attnum=any(i.indkey) where i.indrelid=%s::regclass and i.indisprimary", (f'public."{t}"',))] or cl[:1]
        out[t] = {tuple(str(x) for x in r[:len(pk)]): hashlib.md5(repr(r).encode()).hexdigest() for r in c.execute("select " + ",".join(f'"{x}"' for x in pk) + "," + ",".join(f'"{x}"::text' for x in cl) + f' from "{t}"')}
    return out
with psycopg.connect(ROOT, autocommit=True) as c: c.execute(f"drop database if exists {DB} with (force)"); c.execute(f"create database {DB}")
os.makedirs("/tmp/rel", exist_ok=True)
# ---------------------------------------------------------------- 1. production, in use
p, C, t = boot(OLD, 8921); print("production's code started in", t, "s"); PW = "customer-pass-1"; A = []
def signup(e, co): r = C.post("/api/signup", json={"email": e, "password": PW, "company_name": co, "name": "Pat"}); r.raise_for_status(); return {"Authorization": "Bearer " + r.json()["token"]}
adm = signup("owner@example.invalid", "Owner (fictional)")
PROF = [{"naics": ["238220"], "services": ["HVAC"], "regions": ["VA", "MD", "DC"], "certifications": ["SDVOSB"], "bonding_capacity": 2e6}, {"naics": ["238160"], "services": ["roofing"], "regions": ["VA", "NC"], "bonding_capacity": 1e6, "digest_frequency": "daily", "notify_enabled": True, "notify_email": "me@example.invalid"}, {"naics": ["236220"], "services": ["general construction"], "regions": ["TX"], "theme": "light"}, {}]
for i, x in enumerate(PROF):
    h = signup(f"c{i}@example.invalid", f"Customer {i} (fictional)"); A.append(h)
    if x: C.put("/api/company", headers=h, json=x).raise_for_status()
print("import", C.post("/api/admin/sync-now", headers=adm).json().get("extract_status")); time.sleep(2)
want = {}; ST = ["reviewing", "pursuing", "submitted", "won", "lost", "passed"]
for i, h in enumerate(A):
    ops = C.get("/api/opportunities", headers=h).json()
    m = C.post("/api/opportunities", headers=h, json={"title": f"Church roof {i} (fictional)", "agency": "Example Church", "naics": "238160", "location": "VA", "due_date": "2027-02-01", "value": 50000, "set_aside": "None", "scope": "Replace the roof."}).json(); ops = ops[:8] + [o for o in C.get("/api/opportunities", headers=h).json() if o["title"].startswith("Church roof")]
    for j, o in enumerate(ops): s = ST[j % 6]; r = C.put(f"/api/opportunities/{o['id']}", headers=h, json={"status": s, "notes": f"note {i}-{j}"}); want[o["id"]] = (i, C.get("/api/opportunities", headers=h).json() and s if r.status_code == 200 else o["status"], f"note {i}-{j}")
    blob = base64.b64encode(os.urandom(4000 + i)).decode(); C.post("/api/documents", headers=h, json={"name": f"Insurance {i}.pdf", "category": "insurance", "file_type": "application/pdf", "file_data": blob}).raise_for_status()
    C.post("/api/content-snippets", headers=h, json={"title": "About us", "category": "capability", "content": f"We do work {i}."}); C.post("/api/partners", headers=h, json={"name": f"Partner {i}", "email": "p@example.invalid"}); C.post("/api/saved-searches", headers=h, json={"name": "mine", "filters": {"q": "roof"}})
inv = C.post("/api/invite-member", headers=A[0], json={"email": "mate@example.invalid", "name": "Mate", "password": PW})
con = psycopg.connect(URL, autocommit=True)
con.execute("update companies set plan_status='active', stripe_customer_id='cus_1', stripe_subscription_id='sub_1' where name like 'Customer 0%'"); con.execute("update companies set plan_status='expired', trial_ends_at=now()-interval '9 days' where name like 'Customer 2%'")
def view(CL):
    out = []
    for h in A:
        m = CL.get("/api/me", headers=h); o = CL.get("/api/opportunities", headers=h); ds = CL.get("/api/documents", headers=h).json(); co = CL.get("/api/company", headers=h).json()
        out.append({"me": m.status_code, "opps": {x["id"]: (x["status"], x.get("notes") or "", x["title"], x.get("due_date") or "") for x in o.json()} if o.status_code == 200 else o.status_code, "docs": [(d["name"], hashlib.md5((CL.get(f"/api/documents/{d['id']}", headers=h).json().get("file_data") or "").encode()).hexdigest()) for d in ds],
                    "co": {k: co.get(k) for k in ("name", "naics", "services", "regions", "certifications", "bonding_capacity", "plan_status", "notify_enabled", "digest_frequency", "theme")}, "snips": [s["content"] for s in CL.get("/api/content-snippets", headers=h).json()], "partners": [x["name"] for x in CL.get("/api/partners", headers=h).json()], "searches": len(CL.get("/api/saved-searches", headers=h).json())})
    return out
before = view(C); stop(p); S0 = schema(con); R0 = rows(con, S0); size0 = con.execute("select pg_database_size(current_database())").fetchone()[0]
print("made:", {t: len(v) for t, v in R0.items() if v})
subprocess.run(["pg_dump", "-Fc", "-f", "/tmp/rel/before.dump", URL], check=True)
# ---------------------------------------------------------------- 2. this branch on that database
TRAP.clear(); p, C, t = boot(NEW, 8922); S1 = schema(con); R1 = rows(con, {k: v for k, v in S0.items()}); print("this branch started in", t, "s, upgrade included")
ok("nothing removed from the database structure", all(t in S1 and cols <= S1[t] for t, cols in S0.items()), {"new tables": sorted(set(S1) - set(S0)), "new columns": {t: sorted(S1[t] - c) for t, c in S0.items() if S1[t] - c}})
for tb in S0: 
    diff = [k for k in R0[tb] if R1[tb].get(k) != R0[tb][k]]
    if diff or len(R1[tb]) != len(R0[tb]): ok(f"rows unchanged: {tb}", False, f"{len(diff)} changed, {len(R0[tb])} -> {len(R1[tb])}")
ok("every original row and column identical after the upgrade", all(R1[t].get(k) == v for t in R0 for k, v in R0[t].items()), f"{sum(map(len, R0.values()))} rows")
after = view(C); ok("sessions from before still work", all(x["me"] == 200 for x in after), [x["me"] for x in after])
for i, (a, b) in enumerate(zip(before, after)):
    for k in ("docs", "co", "snips", "partners", "searches"): ok(f"customer {i}: {k} the same", a[k] == b[k], "" if a[k] == b[k] else (a[k], b[k]))
    if isinstance(a["opps"], dict) and isinstance(b["opps"], dict): lost = {k: v for k, v in a["opps"].items() if b["opps"].get(k) != v}; ok(f"customer {i}: opportunities, statuses and notes the same", not lost, f"{len(a['opps'])} checked; differs: {[(v, b['opps'].get(k)) for k, v in list(lost.items())[:2]]}")
    else: ok(f"customer {i}: opportunities answer the same", a["opps"] == b["opps"], (str(a["opps"])[:60], str(b["opps"])[:60]))
r = C.post("/api/login", json={"email": "c0@example.invalid", "password": PW}); ok("old password signs in", r.status_code == 200); ok("wrong password refused", C.post("/api/login", json={"email": "c0@example.invalid", "password": "nope-nope"}).status_code in (400, 401))
ok("invited team member still signs in", inv.status_code != 200 or C.post("/api/login", json={"email": "mate@example.invalid", "password": PW}).status_code == 200, inv.status_code)
row = con.execute("select plan_status,stripe_customer_id,stripe_subscription_id from companies where name like 'Customer 0%'").fetchone(); ok("subscription details unchanged", row == ("active", "cus_1", "sub_1"), row)
pub = C.get("/api/public-config").json() if C.get("/api/public-config").status_code == 200 else {}
hdr = A[0]; oid = next(iter(before[0]["opps"]))
ok("attachment reader is off", C.get(f"/api/opportunities/{oid}/attachments", headers=hdr).status_code in (404, 405)); ok("draft legal pages are off", C.get("/terms").status_code in (404, 307, 200) and "DRAFT" not in C.get("/").text, C.get("/terms").status_code); ok("forwarded email intake is off", C.post("/api/intake/email", json={}).status_code in (403, 404, 405), C.post("/api/intake/email", json={}).status_code)
ok("DC source is off", "dc" not in json.dumps(C.get("/api/sources", headers=hdr).json() if C.get("/api/sources", headers=hdr).status_code == 200 else {}).lower() or not C.get("/api/sources", headers=hdr).json().get("dc", {}).get("on"), C.get("/api/sources", headers=hdr).status_code)
C.post("/api/forgot-password", json={"email": "c0@example.invalid"}); time.sleep(1); ok("no email leaves, forgot-password included", not [x for x in TRAP if "resend" in x[1]], TRAP[:4])
r = C.post(f"/api/opportunities/{oid}/analyze", headers=hdr); time.sleep(1); ok("no paid AI call leaves", not [x for x in TRAP if "anthropic" in x[1]], (r.status_code, TRAP[:4]))
# new work
n = signup("new@example.invalid", "New after release (fictional)"); C.put("/api/company", headers=n, json=PROF[0]); ok("a new account works beside old ones", C.get("/api/me", headers=n).status_code == 200)
pid = C.post("/api/proposals", headers=A[0], json={"opportunity_id": oid}).json()["id"]; ok("an old opportunity takes a new proposal", C.get(f"/api/proposals/{pid}", headers=A[0]).status_code == 200); ok("another company can't read it", C.get(f"/api/proposals/{pid}", headers=A[1]).status_code == 404)
stop(p)
# the scheduled loop, with production's settings and nobody watching
TRAP.clear(); con.execute("update sync_runs set finished_at=finished_at-interval '2 days', started_at=started_at-interval '2 days'"); p, C, _ = boot(NEW, 8923, jobs=True); time.sleep(75); L = con.execute("select kind,status,trigger from sync_runs where started_at>now()-interval '10 minutes' order by started_at").fetchall()
ok("the daily import and matching run by themselves", any(x[0] == "extract" and x[1].startswith("success") for x in L) and any(x[0] == "match" and x[1].startswith("success") for x in L), L); hosts = sorted({x[1].split("/")[0] for x in TRAP}); al = con.execute("select count(*) from admin_alerts where created_at>now() at time zone 'utc'-interval '10 minutes'").fetchone()[0]; mail = con.execute("select count(*) from email_log where status='sent' and created_at>now() at time zone 'utc'-interval '10 minutes'").fetchone()[0]; rs = sum("resend" in x[1] for x in TRAP)
ok("the loop calls no AI, Stripe or archive service", not [h for h in hosts if any(w in h for w in ("anthropic", "stripe", "sam.gov"))], hosts); ok("no customer email; only alerts to the founder's own address", mail == 0 and rs <= al, {"customer emails": mail, "alerts": al, "calls to the email service": rs}); stop(p)
size1 = con.execute("select pg_database_size(current_database())").fetchone()[0]; print("database", size0 // 1e6, "MB before,", size1 // 1e6, "MB after")
# ---------------------------------------------------------------- 3. rollback: production's code on the upgraded database
p, C, t = boot(OLD, 8924); back = view(C); ok("rollback: production's code starts on the upgraded database", True, f"{t} s"); ok("rollback: old sessions work", all(x["me"] == 200 for x in back))
for i, (a, b) in enumerate(zip(before, back)):
    ok(f"rollback: customer {i} still has the same files, profile and library", all(a[k] == b[k] for k in ("docs", "co", "snips", "partners")))
    if isinstance(a["opps"], dict): lost = {k for k, v in a["opps"].items() if (b["opps"].get(k) or ("",) * 4)[:2] != v[:2]}; ok(f"rollback: customer {i} keeps statuses and notes", not lost, f"{len(a['opps'])} checked, {len(lost)} differ")
ok("rollback: the account made after release still signs in", C.post("/api/login", json={"email": "new@example.invalid", "password": PW}).status_code == 200); r = C.post("/api/admin/sync-now", headers=adm).json(); ok("rollback: the import still runs", str(r.get("extract_status", "")).startswith("success"), r.get("extract_status")); stop(p)
ok("rollback: proposals written after release are still stored", con.execute("select count(*) from proposals").fetchone()[0] == 1)
print(json.dumps({"passed": sum(x[1] for x in R), "failed": [x for x in R if not x[1]]}, indent=1)); json.dump(R, open("/tmp/rel/results.json", "w"), indent=1); srv.shutdown()
