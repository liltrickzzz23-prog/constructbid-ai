"""Staging only. Final release checks, in one pre-deploy run (FINAL_PASS=1 and COPY_TARGET_IS_PREVIEW=1).

1. HEALTH    read-only on production (SOURCE_DATABASE_URL): sync and match runs, alerts, email log, data freshness,
             account and billing fingerprints. Counts, dates and digests only; no customer content is printed.
2. SECURITY  production over HTTPS, signed in only as the internal verification account (verify-a). Checks the UEI
             lookup and company endpoints never return the SAM.gov key.
3. MIGRATION on this preview database, a fresh copy of production: fingerprint the copy, run the redesign's schema
             upgrade, fingerprint again, then read every customer's data through the redesigned API in-process and
             compare it with the database. Also exercises sign-up, onboarding, password change and reset, billing
             endpoints and email links on throwaway staging accounts. Customer email mode is forced off. No Stripe calls
             succeed here (no Stripe keys on staging), so no money can move.
Never fails the deploy."""
import os, sys, json, hashlib, uuid, re
from datetime import datetime, date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def P(sec, *a): print(f"[FINAL {sec}]", *a, flush=True)
def dig(rows): return hashlib.sha256(repr(rows).encode()).hexdigest()[:16]
def norm(u):
    for p in ("postgresql+psycopg://", "postgres://"):
        if u.startswith(p): u = "postgresql://" + u[len(p):]
    return u
X = "NOT LIKE 'co-verify-%%'"

FP = {   # same queries as the integrity snapshot, plus settings that a migration must keep
  "users": f"SELECT id, email, password_hash, company_id, coalesce(name,'') FROM users WHERE company_id {X} ORDER BY id",
  "companies_billing": f"SELECT id, name, coalesce(plan_status,''), coalesce(stripe_customer_id,''), coalesce(stripe_subscription_id,''), coalesce(trial_ends_at::text,'') FROM companies WHERE id {X} ORDER BY id",
  "companies_profile": f"SELECT id, naics::text, services::text, regions::text, certifications::text, coalesce(bonding_capacity,0)::text FROM companies WHERE id {X} ORDER BY id",
  "companies_notify": f"SELECT id, coalesce(notify_enabled::text,''), coalesce(notify_min_score::text,''), coalesce(notify_email,''), coalesce(digest_frequency,''), coalesce(theme,'') FROM companies WHERE id {X} ORDER BY id",
  "company_access": "SELECT * FROM company_access ORDER BY 1",
  "company_settings": "SELECT * FROM company_settings ORDER BY 1",
  "opp_work": f"SELECT id, coalesce(status,''), coalesce(notes,''), coalesce(outcome_value,0) FROM opportunities WHERE company_id {X} AND (coalesce(status,'new')<>'new' OR coalesce(notes,'')<>'' OR coalesce(outcome_value,0)<>0) ORDER BY id",
  "projects": "SELECT * FROM projects ORDER BY 1", "documents": "SELECT id, company_id, name FROM documents ORDER BY 1",
  "saved_searches": "SELECT * FROM saved_searches ORDER BY 1",
}

def fingerprint(c, tag):
    out = {}
    for k, q in FP.items():
        try: rows = c.execute(q).fetchall(); out[k] = (len(rows), dig(rows))
        except Exception as e: c.rollback(); out[k] = ("unavailable", type(e).__name__)
    P("MIGRATION" if tag != "prod" else "HEALTH", tag, json.dumps(out))
    return out

def health():
    import psycopg
    with psycopg.connect(norm(os.environ["SOURCE_DATABASE_URL"])) as c:
        c.read_only = True
        since = "2026-12-15"
        for r in c.execute(f"SELECT kind, trigger, status, started_at, finished_at, counts::text, coalesce(error_kind,''), attempts FROM sync_runs WHERE started_at >= '{since}' ORDER BY started_at").fetchall():
            cnt = {}
            try:
                cj = json.loads(r[5] or "{}"); cnt = {k: v for k, v in cj.items() if isinstance(v, (int, float, str)) and len(str(v)) < 40}
            except Exception: pass
            P("HEALTH", "run", r[0], r[1], r[2], str(r[3])[:16], "->", str(r[4])[:16] if r[4] else "unfinished", r[6], f"attempts={r[7]}", json.dumps(cnt)[:400])
        for r in c.execute(f"SELECT kind, created_at, delivered, left(message, 160) FROM admin_alerts WHERE created_at >= '{since}' ORDER BY created_at").fetchall():
            P("HEALTH", "alert", r[0], str(r[1])[:16], r[2], re.sub(r"[\w.+-]+@[\w.-]+", "<email>", r[3] or ""))
        P("HEALTH", "admin alerts total", c.execute("SELECT count(*), max(created_at) FROM admin_alerts").fetchone())
        for r in c.execute(f"SELECT kind, status, count(*) FROM email_log WHERE created_at >= '{since}' GROUP BY 1,2 ORDER BY 1,2").fetchall(): P("HEALTH", "email_log", r)
        P("HEALTH", "email mode values in log since Dec 15", c.execute(f"SELECT mode, count(*) FROM email_log WHERE created_at >= '{since}' GROUP BY 1").fetchall())
        today = date.today().isoformat()
        P("HEALTH", "public notices total / active / newest posted / newest seen",
          c.execute("SELECT count(*), count(*) FILTER (WHERE active <> 'No'), max(posted_date) FROM public_notices").fetchone())
        for r in c.execute("SELECT left(posted_date,10) d, count(*) FROM public_notices WHERE posted_date >= '2026-12-12' GROUP BY 1 ORDER BY 1").fetchall(): P("HEALTH", "notices posted", r)
        for r in c.execute(f"SELECT created_at::date, count(*) FROM opportunities WHERE company_id {X} AND created_at >= '2026-12-12' GROUP BY 1 ORDER BY 1").fetchall(): P("HEALTH", "customer opportunities added", r)
        P("HEALTH", "customer opportunities with a future deadline / past / none",
          c.execute(f"SELECT count(*) FILTER (WHERE due_date >= '{today}'), count(*) FILTER (WHERE due_date < '{today}' AND due_date <> ''), count(*) FILTER (WHERE coalesce(due_date,'')='') FROM opportunities WHERE company_id {X}").fetchone())
        for r in c.execute(f"SELECT company_id, max(created_at)::text, count(*) FROM opportunities WHERE company_id {X} GROUP BY 1 ORDER BY 1").fetchall():
            P("HEALTH", "company newest match", hashlib.sha256(r[0].encode()).hexdigest()[:8], r[1][:16], r[2])
        try:
            for r in c.execute("SELECT company_id, coalesce(last_attempt_at::text,''), coalesce(last_success_at::text,''), coalesce(left(last_error,80),''), coalesce(paused_since::text,'') FROM company_sync ORDER BY 1").fetchall():
                P("HEALTH", "company_sync", hashlib.sha256(r[0].encode()).hexdigest()[:8] if not r[0].startswith("co-verify") else r[0], "attempt", r[1][:16], "success", r[2][:16], "error", r[3], "paused", r[4][:10])
        except Exception as e: c.rollback(); P("HEALTH", "company_sync unavailable", type(e).__name__)
        tot_u = c.execute("SELECT count(*) FROM users").fetchone()[0]; tot_c = c.execute("SELECT count(*) FROM companies").fetchone()[0]
        ver = c.execute("SELECT id, name, (SELECT count(*) FROM users u WHERE u.company_id=companies.id) FROM companies WHERE id LIKE 'co-verify-%%' ORDER BY 1").fetchall()
        P("HEALTH", f"accounts: users {tot_u}, companies {tot_c}; internal verification companies: {ver}")
        P("HEALTH", "users created since Dec 15 (customer / internal)", c.execute(f"SELECT count(*) FILTER (WHERE company_id {X}), count(*) FILTER (WHERE company_id LIKE 'co-verify-%%') FROM users WHERE created_at >= '{since}'").fetchone() if "created_at" in [x[0] for x in c.execute("SELECT column_name FROM information_schema.columns WHERE table_name='users'").fetchall()] else "users table has no created_at")
        P("HEALTH", "companies created or updated since Dec 15 (customer)", c.execute(f"SELECT count(*) FILTER (WHERE created_at >= '{since}'), count(*) FILTER (WHERE updated_at >= '{since}') FROM companies WHERE id {X}").fetchone())
        P("HEALTH", "plan status counts (customer)", c.execute(f"SELECT coalesce(plan_status,''), count(*) FROM companies WHERE id {X} GROUP BY 1 ORDER BY 1").fetchall())
        fingerprint(c, "prod")

def security():
    import httpx
    base = "https://constructbidai.com"; pw = os.environ.get("PROD_VERIFY_PASSWORD", ""); key = os.environ.get("PROD_SAM_KEY", "")
    if len(pw) < 12: P("SECURITY", "no verification password available; skipped"); return
    with httpx.Client(timeout=30) as h:
        r = h.post(base + "/api/login", json={"email": "verify-a@constructbid.invalid", "password": pw})
        P("SECURITY", "login as internal verification account A:", r.status_code)
        if r.status_code != 200: return
        H = {"Authorization": "Bearer " + r.json()["token"]}
        bodies = []
        for uei in ("ABCDEFGHJKLM", "ZZZZZZZZZZZZ", "1"):
            x = h.post(base + "/api/lookup-uei", json={"uei": uei}, headers=H); bodies.append(x.text)
            P("SECURITY", f"lookup-uei {uei[:4]}…: HTTP {x.status_code}", x.text[:160])
        co = h.get(base + "/api/company", headers=H); bodies.append(co.text)
        keys = sorted(co.json().keys()) if co.status_code == 200 else []
        P("SECURITY", "company endpoint fields about keys or billing:", [k for k in keys if "key" in k or "stripe" in k])
        allb = "\n".join(bodies).lower()
        P("SECURITY", "responses contain 'api_key':", "api_key=" in allb or '"sam_api_key"' in allb,
          "| contain the platform key:", bool(key) and key.lower() in allb, "| key available to compare:", bool(key))
        P("SECURITY", "probe finished at", datetime.utcnow().isoformat()[:19])
    # Billing configuration in production, read through staging reference variables. Only presence and the key's mode
    # prefix are printed, never a value.
    wh = os.environ.get("PROD_STRIPE_WH", ""); sk = os.environ.get("PROD_STRIPE_SK", ""); pr = os.environ.get("PROD_STRIPE_PRICE", "")
    P("SECURITY", "production Stripe: webhook signing secret set:", bool(wh) and not wh.startswith("${{"), "| secret key mode:",
      "live" if sk.startswith(("sk_live", "rk_live")) else "test" if sk.startswith(("sk_test", "rk_test")) else "none" if not sk or sk.startswith("${{") else "other",
      "| price configured:", bool(pr) and not pr.startswith("${{"))

def migration():
    os.environ["CUSTOMER_EMAIL_MODE"] = "off"; os.environ["DISABLE_BACKGROUND_JOBS"] = "1"
    for k in ("ADMIN_ALERT_EMAIL", "ALERT_RESEND_API_KEY", "RESEND_API_KEY"): os.environ[k] = ""     # no email of any kind from this run
    os.environ["RESET_INLINE"] = "1"                 # the reset email attempt is logged before the check reads it (keys are blank: nothing can be sent)
    import psycopg
    from app.database import engine
    with psycopg.connect(norm(engine.url.render_as_string(hide_password=False).replace("+psycopg", ""))) as c:
        before = fingerprint(c, "copy before upgrade")
    from app.database import init_db, SessionLocal, User, Company, Opportunity, Project, Document, SavedSearch, CompanyAccess, EmailLog
    init_db()
    with psycopg.connect(norm(engine.url.render_as_string(hide_password=False).replace("+psycopg", ""))) as c:
        after = fingerprint(c, "copy after upgrade")
        cols = [r[0] for r in c.execute("SELECT column_name FROM information_schema.columns WHERE table_name='companies'").fetchall()]
        P("MIGRATION", "schema: companies.certs_confirmed added:", "certs_confirmed" in cols, "| users.session_version:", "session_version" in [r[0] for r in c.execute("SELECT column_name FROM information_schema.columns WHERE table_name='users'").fetchall()], "| coverage_leads:", bool(c.execute("SELECT to_regclass('public.coverage_leads')").fetchone()[0]), "| password_resets table:",
          bool(c.execute("SELECT to_regclass('public.password_resets')").fetchone()[0]))
    P("MIGRATION", "data identical after upgrade:", before == after, [k for k in before if before[k] != after[k]])
    from fastapi.testclient import TestClient
    import app.main as m
    from app import links as LINKS
    import base64 as _b
    _pw = os.environ.get("PREVIEW_PASSWORD", "")
    client = TestClient(m.app, headers={"x-preview-auth": _b.b64encode(("check:" + _pw).encode()).decode()} if _pw else {})   # the staging gate; value never printed
    se = SessionLocal(); problems = []; n_users = 0; n_opp = 0; n_link = 0
    try:
        users = se.query(User).filter(~User.company_id.like("co-verify-%")).all()
        for u in users:
            co = se.get(Company, u.company_id)
            if not co: problems.append("user without company"); continue
            n_users += 1; H = {"Authorization": "Bearer " + m.ct(u.id, u.company_id)}
            me = client.get("/api/me", headers=H)
            if me.status_code != 200: problems.append(f"/api/me {me.status_code}"); continue
            pi = m.plan_info(co); got = me.json()["company"]
            if got.get("plan_status") != pi.get("plan_status") or got.get("trial_days_left") != pi.get("trial_days_left"): problems.append("plan mismatch")
            cj = client.get("/api/company", headers=H).json()
            for f in ("naics", "services", "regions", "certifications", "notify_enabled", "notify_min_score", "notify_email", "digest_frequency"):
                if f in cj and (cj.get(f) or None) != (getattr(co, f, None) or None): problems.append(f"company field {f}")
            if any(k in cj for k in ("sam_api_key", "stripe_customer_id", "stripe_subscription_id")): problems.append("secret field in /api/company")
            ol = client.get("/api/opportunities", headers=H)
            if ol.status_code != 200: problems.append(f"/api/opportunities {ol.status_code}"); continue
            api = {o["id"]: o for o in ol.json()}
            db = se.query(Opportunity).filter(Opportunity.company_id == co.id).all()
            n_opp += len(db)
            for o in db:
                a = api.get(o.id)
                if a is None: problems.append("opportunity missing from list"); continue
                if (a.get("status") or "new") != (o.status or "new") or (a.get("notes") or "") != (o.notes or ""): problems.append("status or notes differ")
                if not a.get("rec"): problems.append("no recommendation")
            pr = client.get("/api/projects", headers=H); dc = client.get("/api/documents", headers=H); ss = client.get("/api/saved-searches", headers=H)
            if pr.status_code != 200 or len(pr.json()) != se.query(Project).filter(Project.company_id == co.id).count(): problems.append("projects differ")
            if dc.status_code != 200 or len(dc.json()) != se.query(Document).filter(Document.company_id == co.id).count(): problems.append("documents differ")
            if ss.status_code != 200 or len(ss.json()) != se.query(SavedSearch).filter(SavedSearch.company_id == co.id).count(): problems.append("saved searches differ")
            es = client.get("/api/settings/email", headers=H)
            if es.status_code != 200: problems.append(f"/api/settings/email {es.status_code}")
            if db:   # an email link in the production format opens the right opportunity
                o = db[0]; url = LINKS.opp_link(co.id, {"id": o.id, "sam_notice_id": o.sam_notice_id, "due_date": o.due_date})
                q = dict(x.split("=", 1) for x in url.split("?", 1)[1].split("&"))
                from urllib.parse import unquote
                rr = client.get("/api/links/resolve", params={k: unquote(v) for k, v in q.items()}, headers=H).json(); n_link += 1
                if rr.get("id") != o.id: problems.append(f"email link resolved to {rr.get('status')}")
            sl = LINKS.settings_link(co.id); q = dict(x.split("=", 1) for x in sl.split("?", 1)[1].split("&"))
            if client.get("/api/links/resolve", params=q, headers=H).json().get("view") != "settings": problems.append("settings link")
        P("MIGRATION", f"customer accounts read through the redesigned API: {n_users}; opportunities compared: {n_opp}; email links opened: {n_link}")
        P("MIGRATION", "problems:", json.dumps(sorted(set(problems))), "| count:", len(problems))
        acc = se.query(CompanyAccess).all()
        P("MIGRATION", "complimentary grants honored:", all(m.plan_info(se.get(Company, a.company_id))["plan_status"] == "complimentary" for a in acc if a.complimentary and (a.expires_at is None or a.expires_at > datetime.utcnow()) and se.get(Company, a.company_id)), f"({len(acc)} grants)")
        # pages
        for path in ("/", "/dashboard", "/app", "/classic", "/dashboard?opp=x&c=y&s=z", "/email/unsubscribe?c=x&k=digest&s=bad"):
            r = client.get(path, follow_redirects=False); P("MIGRATION", f"GET {path}: {r.status_code}", "redesign" if "ConstructBid AI" in r.text and "app_ui" not in r.text and "bulkBar" in r.text else ("classic" if "dashboard" in r.text.lower() else ""))
        # flows on throwaway staging accounts
        email = f"final-{uuid.uuid4().hex[:6]}@staging.invalid"
        s1 = client.post("/api/signup", json={"email": email, "password": "Stagingpass1", "name": "Final", "company_name": "Final Pass Test"})
        tok = s1.json().get("token"); H = {"Authorization": "Bearer " + tok}
        up = client.put("/api/company", json={"naics": ["238220"], "services": ["HVAC"], "regions": ["VA"], "certifications": [], "bonding_capacity": 1000000, "certs_confirmed": False}, headers=H)
        ob = client.get("/api/onboarding", headers=H)
        pw = client.post("/api/account/password", json={"current_password": "Stagingpass1", "new_password": "Stagingpass2"}, headers=H)
        old_after = client.get("/api/me", headers=H).status_code           # the pre-change sign-in must stop working
        H = {"Authorization": "Bearer " + (pw.json().get("token") or "")} if pw.status_code == 200 else H
        P("MIGRATION", f"after password change: old sign-in {old_after} (expect 401), this device {client.get('/api/me', headers=H).status_code} (expect 200)")
        lg = client.post("/api/login", json={"email": email, "password": "Stagingpass2"})
        fg = client.post("/api/password/forgot", json={"email": email})
        logged = se.query(EmailLog).filter(EmailLog.kind == "password_reset").order_by(EmailLog.created_at.desc()).first()
        co_ = client.post("/api/create-checkout", headers=H); bp = client.post("/api/billing-portal", headers=H)
        P("MIGRATION", f"signup {s1.status_code}, profile save {up.status_code}, onboarding {ob.status_code}, password change {pw.status_code}, login with new password {lg.status_code}, "
          f"forgot {fg.status_code} (email {logged.status if logged else 'not logged'}), checkout {co_.status_code} {co_.text[:80]}, billing portal {bp.status_code} {bp.text[:80]}")
        sent = se.query(EmailLog).filter(EmailLog.status == "sent", EmailLog.created_at >= datetime.utcnow() - timedelta(hours=1)).count()
        P("MIGRATION", "emails actually sent during this run:", sent)
    finally:
        se.close()

if __name__ == "__main__":
    if os.environ.get("FINAL_PASS") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
        print("[FINAL] skipped"); sys.exit(0)
    for name, fn in (("HEALTH", health), ("SECURITY", security), ("MIGRATION", migration)):
        try: fn()
        except Exception as e: P(name, f"failed: {type(e).__name__}: {str(e)[:300]}")
