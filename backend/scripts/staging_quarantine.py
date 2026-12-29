"""Staging only (HOLDOUT_QUARANTINE=1). Takes benchmark-period notices out of the app's reach before development resumes.

Moves, never deletes for good: public notices dated Dec 22, 2026 or later, and the opportunities made from them, go to the
schema holdout_quarantine in the staging database, in one transaction. The fictional walkthrough records (no notice id) stay.
Every other row of every table is fingerprinted before and after; any difference rolls everything back.
Prints counts only. For the records the Dec 29 walkthrough opened, it prints a title only when the notice predates Dec 22."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CUT = "2026-12-22"
def P(*a): print("[QUAR]", *a, flush=True)
N = f"posted_date >= '{CUT}'"
O = f"sam_posted_date >= '{CUT}' AND sam_notice_id IS NOT NULL AND company_id <> 'co-demo-tidewater'"
SEEN = ("sam-dfb8793a", "opp-f42d008d")


def main():
    if os.environ.get("HOLDOUT_QUARANTINE") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    from sqlalchemy import text
    from app.database import engine
    if (os.environ.get("SOURCE_DATABASE_URL") or "x").split("@")[-1] == (os.environ.get("DATABASE_URL") or "").split("@")[-1]: P("refusing: this is the source database"); return
    with engine.begin() as c:
        q = lambda s: c.execute(text(s))
        tables = [r[0] for r in q("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")]
        def prints():
            out = {}
            for t in tables:
                w = f"NOT ({N})" if t == "public_notices" else f"({O}) IS NOT TRUE" if t == "opportunities" else "TRUE"
                w = f"({N}) IS NOT TRUE" if t == "public_notices" else w
                out[t] = tuple(q(f'SELECT count(*), coalesce(sum(hashtextextended(x::text, 0)::numeric), 0) FROM public."{t}" x WHERE {w}').fetchone())
            return out
        for oid in SEEN:
            r = q(f"SELECT company_id, source, sam_notice_id IS NOT NULL, left(sam_posted_date,10), title FROM opportunities WHERE id='{oid}'").fetchone()
            P("walkthrough opened", oid, (r[0], r[1], "has notice id" if r[2] else "no notice id", r[3], r[4] if (r[3] or "") < CUT or not r[2] else "title withheld, benchmark period") if r else "not found")
        for r in q("SELECT left(sam_posted_date,10), count(*), title FROM opportunities WHERE company_id='co-verify-a' AND (title ILIKE '%NIH%' OR title ILIKE '%DSCR%' OR title ILIKE '%Defense Supply Center Richmond%') AND sam_posted_date < '2026-12-22' GROUP BY 1,3 ORDER BY 1"): P("NIH or DSCR record in the demo company", tuple(r))
        P("demo company co-verify-a records:", q("SELECT count(*) FROM opportunities WHERE company_id='co-verify-a'").scalar(), "| dated Dec 22 or later:", q(f"SELECT count(*) FROM opportunities WHERE company_id='co-verify-a' AND sam_posted_date >= '{CUT}'").scalar(),
          "| newest:", q("SELECT max(left(sam_posted_date,10)) FROM opportunities WHERE company_id='co-verify-a'").scalar())
        P("edited demo record status:", tuple(q("SELECT status, outcome FROM opportunities WHERE id='demo-80a6e9ca19'").fetchone() or ()))
        P("staging imports since the Dec 24 freeze:", [tuple(map(str, r)) for r in q("SELECT kind, trigger, started_at, counts->>'new', counts->>'updated', counts->>'naics_filter' FROM sync_runs WHERE started_at >= '2026-12-25' ORDER BY started_at")])
        before = prints(); n0, o0 = q(f"SELECT count(*) FROM public_notices WHERE {N}").scalar(), q(f"SELECT count(*) FROM opportunities WHERE {O}").scalar()
        P("to move: notices", n0, "| opportunities", o0, "by company", [tuple(r) for r in q(f"SELECT company_id, count(*) FROM opportunities WHERE {O} GROUP BY 1")])
        for t in tables:
            cols = {r[0] for r in q(f"SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='{t}'")}
            for col, src in (("notice_id", f"SELECT notice_id FROM public_notices WHERE {N}"), ("opportunity_id", f"SELECT id FROM opportunities WHERE {O}")):
                if col in cols and t != "public_notices":
                    k = q(f'SELECT count(*) FROM public."{t}" WHERE {col} IN ({src})').scalar()
                    if k: P("linked rows left in place:", t, k)
        q("CREATE SCHEMA IF NOT EXISTS holdout_quarantine")
        for t, w in (("opportunities", O), ("public_notices", N)):
            q(f"CREATE TABLE IF NOT EXISTS holdout_quarantine.{t} (LIKE public.{t})")
            a = q(f"INSERT INTO holdout_quarantine.{t} SELECT * FROM public.{t} WHERE {w}").rowcount; b = q(f"DELETE FROM public.{t} WHERE {w}").rowcount
            if a != b: raise RuntimeError(f"{t}: copied {a}, removed {b}")
            P("moved", t, a)
        after = prints(); diff = [t for t in tables if before[t] != after[t]]
        if diff: raise RuntimeError(f"other rows changed: {diff}")
        P("left dated Dec 22 or later: notices", q(f"SELECT count(*) FROM public_notices WHERE {N}").scalar(), "| real opportunities", q(f"SELECT count(*) FROM opportunities WHERE {O}").scalar(),
          "| fictional walkthrough records kept", q(f"SELECT count(*) FROM opportunities WHERE company_id='co-demo-tidewater' AND sam_posted_date >= '{CUT}'").scalar())
        # Barrier: the staging database itself drops any public notice, or opportunity made from one, dated Dec 22 or later.
        # Lives only in this database; production and the app's code are untouched. Remove with: DROP FUNCTION holdout_block() CASCADE
        q(f"""CREATE OR REPLACE FUNCTION public.holdout_block() RETURNS trigger LANGUAGE plpgsql AS $f$ BEGIN
              IF TG_TABLE_NAME = 'public_notices' THEN IF NEW.posted_date >= '{CUT}' THEN RETURN NULL; END IF;
              ELSIF NEW.sam_notice_id IS NOT NULL AND NEW.sam_posted_date >= '{CUT}' THEN RETURN NULL; END IF; RETURN NEW; END $f$""")
        for t in ("public_notices", "opportunities"):
            q(f"DROP TRIGGER IF EXISTS holdout_block ON public.{t}"); q(f"CREATE TRIGGER holdout_block BEFORE INSERT ON public.{t} FOR EACH ROW EXECUTE FUNCTION public.holdout_block()")
        P("barrier in place on public_notices and opportunities")
        P("every other row unchanged in", len(tables), "tables,", sum(v[0] for v in after.values()), "rows")
    P("committed")
