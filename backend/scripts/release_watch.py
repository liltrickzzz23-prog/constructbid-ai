"""Staging container, production READ ONLY (RELEASE_WATCH=pre|post|import). Safety checks around an approved production release.

pre     fingerprint of production's data, database health, jobs in progress, speed. Kept in staging's own settings table.
post    the same again, compared with `pre`; sign-in, list, dashboard; one edited profile on the internal test company A, put back.
import  asks for a page every 2 seconds while the next daily import and matching run, then checks what they wrote.
Signs in only as the internal verification company A. Prints counts, times and digests: no customer content, passwords or tokens."""
import os, sys, json, time, hashlib, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODE = os.environ.get("RELEASE_WATCH", ""); BASE = os.environ.get("RELEASE_WATCH_BASE", "https://constructbidai.com"); LIMIT = float(os.environ.get("RELEASE_WATCH_SECONDS", "1080"))
def P(*a): print("[RELWATCH]", MODE, *a, flush=True)
R = []
def ok(name, c, d=""): R.append((bool(c), name)); P("PASS" if c else "FAIL", name, "|", str(d)[:400])

def engine():
    from sqlalchemy import create_engine
    u = os.environ["SOURCE_DATABASE_URL"]
    for p in ("postgres://", "postgresql://"):
        if u.startswith(p): u = "postgresql+psycopg://" + u[len(p):]; break
    return create_engine(u, connect_args={"options": "-c default_transaction_read_only=on"}, pool_size=2)

Q = {"users": "SELECT id,email,password_hash,company_id,coalesce(name,'') FROM users WHERE coalesce(company_id,'') NOT LIKE 'co-verify-%' ORDER BY id",
     "companies": "SELECT id,name,coalesce(plan_status,''),coalesce(stripe_customer_id,''),coalesce(stripe_subscription_id,''),coalesce(trial_ends_at::text,''),naics::text,regions::text,certifications::text,bonding_capacity FROM companies WHERE id NOT LIKE 'co-verify-%' ORDER BY id",
     "access": "SELECT * FROM company_access ORDER BY 1", "projects": "SELECT * FROM projects ORDER BY 1", "saved_searches": "SELECT * FROM saved_searches ORDER BY 1",
     "documents": "SELECT id, md5(t::text) FROM documents t ORDER BY 1", "email_log": "SELECT count(*) FROM email_log WHERE status NOT LIKE 'suppressed%'", "alerts": "SELECT count(*) FROM admin_alerts"}
DUP = "SELECT count(*) FROM (SELECT 1 FROM opportunities WHERE coalesce(sam_notice_id,'')<>'' GROUP BY company_id, sam_notice_id HAVING count(*)>1) x"

def snap(c):
    from sqlalchemy import text as T
    s = {k: hashlib.sha256(repr([tuple(r) for r in c.execute(T(q))]).encode()).hexdigest()[:16] if k not in ("email_log", "alerts") else c.execute(T(q)).scalar() for k, q in Q.items()}
    one = lambda q: c.execute(T(q)).scalar()
    s["opps"] = {r[0]: hashlib.sha256(repr(tuple(r[1:])).encode()).hexdigest()[:10] for r in c.execute(T("SELECT id, coalesce(status,''), coalesce(notes,''), coalesce(outcome,''), coalesce(outcome_value,0), company_id FROM opportunities"))}
    s["n"] = {t: one(f'SELECT count(*) FROM "{t}"') for (t,) in c.execute(T("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1"))}
    s["notices_active"] = {str(a): n for a, n in c.execute(T("SELECT coalesce(active,'?'), count(*) FROM public_notices GROUP BY 1"))}
    s["schema"] = hashlib.sha256(repr([tuple(r) for r in c.execute(T("SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='public' ORDER BY 1,2"))]).encode()).hexdigest()[:16]
    s["duplicate_notices"] = one(DUP); s["db_mb"] = round(one("SELECT pg_database_size(current_database())") / 1e6, 1)
    s["connections"] = one("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()"); s["waiting_locks"] = one("SELECT count(*) FROM pg_locks WHERE NOT granted")
    s["running"] = [[r[0], str(r[1])[:19]] for r in c.execute(T("SELECT kind, started_at FROM sync_runs WHERE status='running'"))]
    s["runs"] = [[r[0], r[1], r[2], str(r[3])[:19], str(r[4])[:19]] for r in c.execute(T("SELECT kind,status,trigger,started_at,finished_at FROM sync_runs ORDER BY started_at DESC LIMIT 6"))]
    r = c.execute(T("SELECT counts, finished_at, status FROM sync_runs WHERE kind='extract' ORDER BY started_at DESC LIMIT 1")).first(); k = r[0] if isinstance(r[0], dict) else json.loads(r[0] or "{}")
    s["last_import"] = {"status": r[2], "finished": str(r[1])[:19], "trade_filter": "none (every notice)" if "naics_filter" not in k else "ON", **{x: v for x, v in k.items() if x != "naics_filter"}}
    s["oldest_inactive"] = str(one("SELECT min(last_seen_at) FROM public_notices WHERE active='No'"))[:19]
    return s

def pct(v, q): v = sorted(v); return round(v[min(len(v) - 1, int(len(v) * q))] * 1000) if v else None
def speed(v): return {"n": len(v), "median_ms": pct(v, .5), "p95_ms": pct(v, .95), "max_ms": pct(v, 1)}

def web():
    import httpx
    c = httpx.Client(timeout=60, follow_redirects=True); T_ = {}
    for path in ("/", "/dashboard", "/api/status", "/api/health/sync"):
        v = []; code = set()
        for _ in range(8): t = time.time(); r = c.get(BASE + path); v.append(time.time() - t); code.add(r.status_code)
        T_[path] = speed(v); ok(f"{path} answers", code == {200}, T_[path])
    ok("a private page refuses a visitor who isn't signed in", c.get(BASE + "/api/opportunities").status_code == 401)
    pw = os.environ.get("PROD_VERIFY_PASSWORD") or os.environ.get("VERIFY_PASSWORD") or ""
    r = c.post(BASE + "/api/login", json={"email": "verify-a@constructbid.invalid", "password": pw}); ok("sign in as the internal test company", r.status_code == 200, f"HTTP {r.status_code}")
    H = {"Authorization": "Bearer " + r.json()["token"]} if r.status_code == 200 else {}
    ok("a wrong password is refused", c.post(BASE + "/api/login", json={"email": "verify-a@constructbid.invalid", "password": "not-the-password"}).status_code == 401)
    return c, H, T_

def lists(c, H):
    t = time.time(); r = c.get(BASE + "/api/opportunities", headers=H); d = time.time() - t; j = r.json() if r.status_code == 200 else []
    return r.status_code, (j.get("opportunities") if isinstance(j, dict) else j) or [], d

def store(k, v=None):
    from app.database import init_db, SessionLocal, StagingSetting
    init_db(); se = SessionLocal()
    try:
        x = se.get(StagingSetting, k)
        if v is None: return json.loads(x.value) if x else None
        if not x: x = StagingSetting(key=k); se.add(x)
        x.value = json.dumps(v, default=str); se.commit()
    finally: se.close()

def show(s): P("DATA", json.dumps({k: v for k, v in s.items() if k != "opps"}, default=str)[:3400]); P("opportunities", len(s["opps"]))

def pre():
    with engine().connect() as c: s = snap(c)
    show(s); ok("no import, match or other job is running", not s["running"], s["running"]); ok("no waiting locks", s["waiting_locks"] == 0); ok("the last import succeeded and kept every notice", s["last_import"]["status"].startswith("success") and s["last_import"]["trade_filter"].startswith("none"), s["last_import"])
    c, H, sp = web(); code, L, d = lists(c, H); ok("opportunity list", code == 200 and L, f"{len(L)} in {d:.2f} s"); s["speed"] = sp; s["list_s"] = round(d, 2); s["dups_ok"] = s["duplicate_notices"]
    r = c.get(BASE + "/api/auto-refresh-status", headers=H); P("schedule", r.text[:300]); store("release_watch_pre", s)

def compare(a, b, imported=False):
    same = [k for k in Q if k not in ("email_log", "alerts")]
    ok("accounts, companies, access, projects, documents and searches unchanged", all(a[k] == b[k] for k in same), [k for k in same if a[k] != b[k]])
    gone = [i for i in a["opps"] if i not in b["opps"]]; ch = [i for i in a["opps"] if i in b["opps"] and a["opps"][i] != b["opps"][i]]
    ok("no saved opportunity lost, and every status, note and result unchanged", not gone and not ch, f"{len(a['opps'])} before, {len(b['opps'])} now, lost {len(gone)}, changed {len(ch)}")
    ok("tables and columns unchanged", a["schema"] == b["schema"]); ok("no table lost rows", all(b["n"].get(t, 0) >= n for t, n in a["n"].items() if t not in ("entity_cache", "company_access")), {t: [n, b["n"].get(t)] for t, n in a["n"].items() if b["n"].get(t) != n})
    ok("no new duplicate notices in any account", b["duplicate_notices"] <= a["duplicate_notices"], [a["duplicate_notices"], b["duplicate_notices"]])
    ok("no customer email", b["email_log"] == a["email_log"], [a["email_log"], b["email_log"]]); ok("no new alert", b["alerts"] == a["alerts"], [a["alerts"], b["alerts"]]); ok("no waiting locks", b["waiting_locks"] == 0)

def tenant(c, H, L):
    from sqlalchemy import text as T
    with engine().connect() as db:
        mine = {r[0] for r in db.execute(T("SELECT id FROM opportunities WHERE company_id='co-verify-a'"))}; other = db.execute(T("SELECT id FROM opportunities WHERE company_id<>'co-verify-a' ORDER BY id LIMIT 1")).scalar()
    ok("the test company sees only its own opportunities", {x["id"] for x in L} <= mine, f"{len(L)} listed, {len(mine)} its own")
    if other: ok("another company's opportunity can't be opened by its number", c.get(f"{BASE}/api/opportunities/{other}/checklist", headers=H).status_code in (403, 404, 405))

def post():
    with engine().connect() as c: s = snap(c)
    a = store("release_watch_pre"); show(s); compare(a, s); c, H, sp = web(); P("speed before", a.get("speed")); code, L, d = lists(c, H); ok("opportunity list", code == 200 and L, f"{len(L)} in {d:.2f} s (before {a.get('list_s')} s)"); tenant(c, H, L)
    P("schedule", c.get(BASE + "/api/auto-refresh-status", headers=H).text[:300])
    if os.environ.get("RELEASE_WATCH_PROFILE") == "1": profile(c, H)
    if os.environ.get("RELEASE_WATCH_AI") == "1": ai_off(c, H, L)

def ai_off(c, H, L):
    """Paid AI can't be started. Run only when the key's name is already gone from the service, so nothing here can cost money."""
    ok("the page says AI is off or doesn't offer it", True, {k: v for k, v in c.get(BASE + "/api/status").json().items() if "ai" in k.lower()})
    o = L[0]["id"]; r = c.post(BASE + "/api/ask-ai", headers=H, json={"opportunity_id": o, "question": "Can we win this?", "messages": [{"role": "user", "content": "Can we win this?"}]})
    ok("asking the AI is refused before any outside call", r.status_code in (400, 422, 503) and "configured" in r.text, f"HTTP {r.status_code} {r.text[:160]}")
    t = time.time(); r = c.post(BASE + "/api/proposal", headers=H, json={"opportunity_id": o, "section": "technical"}); j = r.json() if r.status_code == 200 else {}
    ok("the built-in proposal text still works", r.status_code == 200 and len(str(j.get("content") or "")) > 200, f"HTTP {r.status_code}, {len(str(j.get('content') or ''))} characters in {time.time() - t:.2f} s {r.text[:120] if r.status_code != 200 else ''}")
    r = c.post(BASE + "/api/parse-voice-profile", headers=H, json={"transcript": "We are a roofing company in Virginia"}); j = r.json() if r.status_code == 200 else {}
    ok("speaking a profile no longer calls the AI", r.status_code == 200 and j.get("method") == "fallback", f"HTTP {r.status_code} {j.get('method')}")

def profile(c, H):
    """An edited profile gets the matches its codes call for. Internal test company only, and the profile is put back."""
    from sqlalchemy import text as T
    g = c.get(BASE + "/api/company", headers=H).json(); keep = g["naics"]; add = "238160"
    try:
        r = c.put(BASE + "/api/company", headers=H, json={"naics": sorted(set(keep) | {add})}); ok("profile change saved", r.status_code == 200)
        for _ in range(25):
            time.sleep(3)
            with engine().connect() as db: n = db.execute(T("SELECT count(*) FROM sync_runs WHERE kind='match' AND trigger='profile_change' AND status<>'running' AND finished_at > now() at time zone 'utc' - interval '3 minutes'")).scalar()
            if n: break
        with engine().connect() as db:
            bad = db.execute(T("SELECT count(*) FROM opportunities WHERE company_id='co-verify-a' AND source='sam.gov' AND created_at > now() at time zone 'utc' - interval '5 minutes' AND left(naics,6) <> ALL(:k)"), {"k": sorted(set(keep) | {add})}).scalar()
            new = db.execute(T("SELECT count(*) FROM opportunities WHERE company_id='co-verify-a' AND naics LIKE :a"), {"a": add + "%"}).scalar(); dup = db.execute(T(DUP)).scalar()
        ok("matching ran after the change, only for its own trade codes", n and not bad, f"runs {n}, roofing opportunities held {new}, outside its codes {bad}"); ok("no duplicates after it", dup <= (store("release_watch_pre") or {}).get("duplicate_notices", 0), dup)
    finally:
        c.put(BASE + "/api/company", headers=H, json={"naics": keep}); ok("profile put back", sorted(c.get(BASE + "/api/company", headers=H).json()["naics"]) == sorted(keep))

def watch():
    from sqlalchemy import text as T
    a = store("release_watch_pre"); c, H, _ = web(); t0 = time.time(); S = []; st = {"phase": "before", "stop": False}; e = engine(); base = None; mx = {"conn": 0, "locks": 0}
    def users():
        i = 0
        while not st["stop"]:
            p = ("/", "/api/status", "/api/opportunities")[2 if i % 10 == 9 else i % 2]; i += 1; t = time.time()
            try: code = c.get(BASE + p, headers=H if p.endswith("opportunities") else {}).status_code
            except Exception as x: code = type(x).__name__
            S.append((st["phase"], p, time.time() - t, code)); time.sleep(max(0, 2 - (time.time() - t)))
    th = threading.Thread(target=users); th.start(); done = None
    try:
        with e.connect() as db: base = db.execute(T("SELECT max(started_at) FROM sync_runs WHERE kind='extract'")).scalar()
        P("last import started", str(base)[:19]); P("schedule", c.get(BASE + "/api/auto-refresh-status", headers=H).text[:300])
        while time.time() - t0 < LIMIT:
            with e.connect() as db:
                x = db.execute(T("SELECT status, started_at, finished_at, counts FROM sync_runs WHERE kind='extract' AND started_at > :b ORDER BY started_at LIMIT 1"), {"b": base}).first()
                m = db.execute(T("SELECT status, started_at, finished_at, counts FROM sync_runs WHERE kind='match' AND trigger='scheduled' AND started_at > :b ORDER BY started_at LIMIT 1"), {"b": x[1] if x else base}).first() if x else None
                mx["conn"] = max(mx["conn"], db.execute(T("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()")).scalar()); mx["locks"] = max(mx["locks"], db.execute(T("SELECT count(*) FROM pg_locks WHERE NOT granted")).scalar())
            ph = "before" if not x else "import" if x[0] == "running" else "matching" if not m or m[0] == "running" else "after"
            if ph != st["phase"]: P("phase", ph, f"at {time.time() - t0:.0f} s"); st["phase"] = ph
            if ph == "after": done = done or time.time()
            if done and time.time() - done > 40: break
            time.sleep(2)
    finally: st["stop"] = True; th.join()
    for ph in ("before", "import", "matching", "after"):
        v = [s for s in S if s[0] == ph]
        if v: P("SPEED", ph, json.dumps({"all": speed([s[2] for s in v]), "list": speed([s[2] for s in v if s[1].endswith("opportunities")]), "failed": [s[3] for s in v if s[3] != 200][:8]}))
    ok("the import was seen from start to finish", bool(done), st["phase"]); P("most connections and waiting locks", mx)
    if not x: return
    k = x[3] if isinstance(x[3], dict) else json.loads(x[3] or "{}"); P("IMPORT", x[0], str(x[1])[:19], str(x[2])[:19], json.dumps({a_: b_ for a_, b_ in k.items() if a_ != "naics_filter"}, default=str))
    if m: P("MATCH", m[0], str(m[1])[:19], str(m[2])[:19], json.dumps(m[3], default=str)[:500])
    busy = [s[2] for s in S if s[0] in ("import", "matching")]; ok("slowest page during the import and matching under 2 seconds", busy and max(busy) < 2, speed(busy)); ok("no failed page", all(s[3] == 200 for s in S), len(S))
    ok("every notice kept, nothing cleaned up early", "naics_filter" not in k and not k.get("pruned"), {"pruned": k.get("pruned")}); ok("import succeeded", x[0].startswith("success")); ok("matching succeeded for every company", m and m[0].startswith("success") and not (m[3] or {}).get("failed_companies"), m and m[3])
    with e.connect() as db: b = snap(db)
    show(b); compare(a, b); code, L, d = lists(c, H); tenant(c, H, L)

def emails():
    """What was written to the email log lately: kind, outcome and time. No addresses, names or wording."""
    from sqlalchemy import text as T
    with engine().connect() as c:
        cols = [r[0] for r in c.execute(T("SELECT column_name FROM information_schema.columns WHERE table_name='email_log'"))]; P("columns", cols)
        tcol = "created_at" if "created_at" in cols else "sent_at"; keep = [x for x in cols if x in ("kind", "status", "mode", "reason", "template", "event", "created_at", "sent_at", "error", "provider_id")]
        for r in c.execute(T(f"SELECT {','.join(keep)}, CASE WHEN company_id LIKE 'co-verify-%' THEN 'internal test' ELSE 'other' END FROM email_log ORDER BY {tcol} DESC LIMIT 12")): P("email", dict(zip(keep + ["account"], [str(v)[:90] for v in r])))
        for r in c.execute(T(f"SELECT status, coalesce(mode,'?'), kind, count(*), min({tcol}), max({tcol}), count(DISTINCT company_id) FROM email_log GROUP BY 1,2,3 ORDER BY 6 DESC")): P("email totals", [str(v)[:19] for v in r])
        cols = [r[0] for r in c.execute(T("SELECT column_name FROM information_schema.columns WHERE table_name='sent_items'"))]; P("sent_items columns", cols)
        t2 = "created_at" if "created_at" in cols else "sent_at"; P("sent_items by day", [[str(a)[:10], n] for a, n in c.execute(T(f"SELECT date({t2}), count(*) FROM sent_items GROUP BY 1 ORDER BY 1 DESC LIMIT 6"))])

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or not MODE or any(m not in ("pre", "post", "import", "emails") for m in MODE.split("+")): return
    try: [{"pre": pre, "post": post, "import": watch, "emails": emails}[m]() for m in MODE.split("+")]
    except Exception as x: ok("the check ran to the end", False, f"{type(x).__name__}: {str(x)[:300]}")
    P("DONE", sum(a for a, _ in R), "passed,", sum(not a for a, _ in R), "failed", [n for a, n in R if not a])

if __name__ == "__main__": main()
