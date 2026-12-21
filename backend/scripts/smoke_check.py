"""Staging only: a throwaway company (no real customer account is touched) exercises every signed-in GET page of the
app against the staging copy, plus the recompetes state filter against the real USAspending API. Prints [SMOKE] lines."""
import os, sys, uuid, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import datetime, timedelta

def P(*a): print("[SMOKE]", *a, flush=True)

PAGES = ["/api/status", "/api/me", "/api/onboarding", "/api/company", "/api/links/mine", "/api/opportunities", "/api/analytics",
         "/api/settings/geo", "/api/data-status", "/api/health/sync", "/api/settings/email", "/api/today", "/api/checklists",
         "/api/ai-usage", "/api/projects", "/api/auto-refresh-status", "/api/team", "/api/partners", "/api/documents",
         "/api/content-snippets", "/api/saved-searches", "/api/coverage/options"]

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": P("not staging; skipped"); return
    from fastapi.testclient import TestClient
    import app.main as M
    from app.database import SessionLocal, Company, User, init_db
    init_db()
    async def no_match(*a, **k): return None
    M.match_one_company = no_match            # no AI spend from this check
    hdr = {}
    pw = os.environ.get("PREVIEW_PASSWORD", "")
    se = SessionLocal()
    cid = "co-smoke-" + uuid.uuid4().hex[:6]; uid = "u-smoke-" + uuid.uuid4().hex[:6]
    se.add(Company(id=cid, name="Smoke Test Roofing", plan_status="trial", trial_ends_at=datetime.utcnow() + timedelta(days=14),
                   naics=["238160", "236220"], regions=["VA"], services=["roof replacement", "commercial roofing"], bonding_capacity=2_000_000))
    se.add(User(id=uid, email=f"smoke-{uid}@example.test", password_hash="!", name="Smoke", company_id=cid)); se.commit(); se.close()
    c = TestClient(M.app)
    h = {"Authorization": "Bearer " + M.ct(uid, cid)}
    if pw: c.cookies.set("cb_preview", M._hash_pw(pw))
    bad = []
    for p in PAGES:
        t = time.time(); r = c.get(p, headers=h); ms = int((time.time() - t) * 1000)
        if r.status_code >= 400 or ms > 5000: bad.append((p, r.status_code, ms))
    P("pages checked", len(PAGES), "problems", bad)
    for where in ("area", "all"):
        r = c.get(f"/api/recompetes?refresh=true&where={where}", headers=h)
        d = r.json() if r.status_code == 200 else {}
        rows = d.get("recompetes") or []
        states = sorted({x.get("state") or "?" for x in rows})
        P("recompetes", where, r.status_code, "found", d.get("total_found"), "shown", len(rows), "states", states[:12],
          "error" if d.get("error") else "", (d.get("retrieval") or {}).get("scanned"), (d.get("note") or "")[:120], (d.get("filters") or {}).get("states"))
    key = os.environ.get("PREVIEW_LINK_SECRET", "")
    if len(key) >= 32:
        import hmac, hashlib, re as _re
        exp = int(time.time()) + 600
        t = f"{exp}." + hmac.new(key.encode(), f"preview.{exp}".encode(), hashlib.sha256).hexdigest()
        fresh = TestClient(M.app, base_url="https://" + (os.environ.get("RAILWAY_PUBLIC_DOMAIN") or "testserver"))
        locked = fresh.get("/dashboard").status_code
        r = fresh.get("/preview/start?t=" + t)
        m = _re.search(r'const demo="([^"]+)"', r.text)
        opened = fresh.get("/dashboard").status_code
        demo_ok = None
        if m:
            d = fresh.get("/api/opportunities", headers={"Authorization": "Bearer " + m.group(1)})
            demo_ok = (d.status_code, len(d.json()) if d.status_code == 200 and isinstance(d.json(), list) else None)
        bad = TestClient(M.app).get("/preview/start?t=" + t[:-2] + "00").status_code
        P("preview link self-test: locked before", locked, "| link", r.status_code, "| staging after", opened, "| demo account", demo_ok, "| tampered link", bad)
    if os.environ.get("DNS_CHECK") == "1":
        try:
            import dns.resolver
            r = dns.resolver.Resolver(); r.nameservers = ["8.8.8.8", "1.1.1.1"]
            for name, t in (("constructbidai.com", "NS"), ("constructbidai.com", "MX"), ("constructbidai.com", "TXT"), ("_dmarc.constructbidai.com", "TXT"),
                            ("mail.constructbidai.com", "NS"), ("mail.constructbidai.com", "MX"), ("www.constructbidai.com", "CNAME")):
                try: got = [x.to_text()[:120] for x in r.resolve(name, t)]
                except Exception as e: got = [type(e).__name__]
                P("DNS", t, name, got)
        except Exception as e: P("DNS failed", type(e).__name__)
    P("done")

if __name__ == "__main__":
    try: main()
    except Exception as e: P("ERROR", type(e).__name__, str(e)[:300])
