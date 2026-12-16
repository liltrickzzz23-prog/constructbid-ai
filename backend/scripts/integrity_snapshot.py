"""Staging, read-only on production: a fingerprint of customer data to compare before and after a release.
Prints counts and SHA-256 digests only (no customer content). The internal verification companies are excluded."""
import os, sys, hashlib
import psycopg
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit(0)

def norm(u):
    for p in ("postgresql+psycopg://", "postgres://"):
        if u.startswith(p): u = "postgresql://" + u[len(p):]
    return u

def out(*a): print("[INTEGRITY]", *a, flush=True)
X = "NOT LIKE 'co-verify-%%'"
Q = {
  "users (accounts, logins, roles)": f"SELECT id, email, password_hash, company_id, coalesce(name,'') FROM users WHERE company_id {X} ORDER BY id",
  "companies (billing and access)": f"SELECT id, name, coalesce(plan_status,''), coalesce(stripe_customer_id,''), coalesce(stripe_subscription_id,''), coalesce(trial_ends_at::text,'') FROM companies WHERE id {X} ORDER BY id",
  "company_access (complimentary grants)": "SELECT * FROM company_access ORDER BY 1",
  "customer work on opportunities (status, notes, values)": f"SELECT id, coalesce(status,''), coalesce(notes,''), coalesce(outcome_value,0) FROM opportunities WHERE company_id {X} AND (coalesce(status,'new')<>'new' OR coalesce(notes,'')<>'' OR coalesce(outcome_value,0)<>0) ORDER BY id",
  "projects": "SELECT * FROM projects ORDER BY 1", "documents": "SELECT id FROM documents ORDER BY 1", "saved_searches": "SELECT * FROM saved_searches ORDER BY 1",
}
with psycopg.connect(norm(os.environ["SOURCE_DATABASE_URL"])) as c:
    c.read_only = True
    for name, sql in Q.items():
        try:
            rows = c.execute(sql).fetchall()
            out(f"{name}: {len(rows)} rows, digest {hashlib.sha256(repr(rows).encode()).hexdigest()[:16]}")
        except Exception as e:
            c.rollback(); out(f"{name}: unavailable ({type(e).__name__})")
    n = c.execute(f"SELECT count(*) FROM opportunities WHERE company_id {X}").fetchone()[0]
    out(f"customer opportunity rows: {n} (can grow with the 6-hour sync)")
    t = [r[0] for r in c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")]
    out("tables:", ", ".join(t))
