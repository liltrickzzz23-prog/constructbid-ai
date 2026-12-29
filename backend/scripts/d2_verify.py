"""Staging only, read only on production, counts only (D2_VERIFY=1). Checks the full-collection setting (D2, Dec 29).

- production: the latest imports, what the first full import added, matching and email activity since D2, sizes
- the 145 benchmark-window construction notices that were missing on Dec 28 (posted Dec 22 to 27, in SAM.gov's active
  file, not stored): how many arrived since. Notices that moved to the archive come from collection_audit.py.
- staging: the holdout guard split by where a record came from, and the preview email's delivery status
Never prints a notice id, title, agency or any company data. Lines start with [D2V]."""
import os, sys, json, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..")); sys.path.insert(0, HERE)
SINCE = os.environ.get("D2_SINCE", "2026-12-29 05:55:57")      # production restart with STORE_ALL_NOTICES=1 (UTC)
def P(*a): print("[D2V]", *a, flush=True)


def production():
    from sqlalchemy import create_engine, text
    from coverage_audit import is_construction
    from app import sync as SYNC, ingest as ING
    u = os.environ.get("SOURCE_DATABASE_URL") or ""
    for p in ("postgres://", "postgresql://"):
        if u.startswith(p): u = "postgresql+psycopg://" + u[len(p):]; break
    with create_engine(u, connect_args={"options": "-c default_transaction_read_only=on"}).connect() as c:
        J = lambda v: v if isinstance(v, dict) else json.loads(v or "{}")
        P("read_only", c.execute(text("SHOW transaction_read_only")).scalar(), "| now", str(c.execute(text("SELECT now()")).scalar())[:19])
        for r in c.execute(text("SELECT status, started_at, finished_at, counts, error_kind, attempts FROM sync_runs WHERE kind='extract' ORDER BY started_at DESC LIMIT 4")):
            k = J(r[3]); f = k.pop("naics_filter", None)
            P("import", r[0], str(r[1])[:19], str(r[2])[:19] if r[2] else None, "| trade filter", "none (every notice)" if f is None else f"{len(f)} codes", "|", json.dumps(k, default=str), r[4] or "", r[5])
        for r in c.execute(text("SELECT kind, status, count(*), max(started_at) FROM sync_runs WHERE started_at >= :s GROUP BY 1,2 ORDER BY 1,2"), {"s": SINCE}): P("runs since D2", r[0], r[1], r[2], str(r[3])[:19])
        P("stored", json.dumps({str(r[0]): r[1] for r in c.execute(text("SELECT coalesce(active,'?'), count(*) FROM public_notices GROUP BY 1"))}))
        P("bytes db", c.execute(text("SELECT pg_database_size(current_database())")).scalar(), "notices table", c.execute(text("SELECT pg_total_relation_size('public_notices')")).scalar())
        w = collections.Counter(); day = collections.defaultdict(collections.Counter)
        for posted, first, act, d in c.execute(text("SELECT posted_date, first_seen_at >= :s, active, data FROM public_notices WHERE posted_date >= '2026-12-22'"), {"s": SINCE}):
            d = J(d); dy = (posted or "")[:10]
            if not is_construction(d) or ING.stage_key(d.get("sam_type"), d.get("title")) == "award": continue
            day[dy]["construction_stored"] += 1; day[dy]["arrived_since_D2"] += bool(first); day[dy]["inactive"] += act == "No"
            if dy <= "2026-12-27": w["stored"] += 1; w["arrived_since_D2"] += bool(first); w["stored_before_D2"] += not first
        P("window Dec 22 to 27 (Dec 28 baseline: 177 stored, 145 missing)", json.dumps(dict(w)))
        for x in sorted(day): P("window day", x, json.dumps(dict(day[x])))
        P("alerts since D2", [tuple(r) for r in c.execute(text("SELECT kind, count(*) FROM admin_alerts WHERE created_at >= :s GROUP BY 1"), {"s": SINCE})])
        P("customer emails since D2 by status", [tuple(r) for r in c.execute(text("SELECT status, count(*) FROM email_log WHERE created_at >= :s GROUP BY 1"), {"s": SINCE})])
        codes = {r[0]: [str(x) for x in (r[1] if isinstance(r[1], list) else json.loads(r[1] or "[]"))] for r in c.execute(text("SELECT id, naics FROM companies"))}
        new = outside = 0
        for cid, na in c.execute(text("SELECT company_id, naics FROM opportunities WHERE created_at >= :s AND source='sam.gov'"), {"s": SINCE}):
            new += 1; outside += not SYNC._naics_match(na or "", codes.get(cid, []))
        P("opportunities added since D2", new, "| outside that company's trade codes", outside)
        for r in c.execute(text("SELECT last_success_at, last_counts, last_error IS NOT NULL FROM company_sync ORDER BY last_success_at DESC NULLS LAST LIMIT 20")): P("company match", str(r[0])[:19], json.dumps(J(r[1])), "error" if r[2] else "")


def staging():
    from app.database import SessionLocal, Opportunity, PublicNotice
    from sqlalchemy import text
    se = SessionLocal()
    try:
        c = collections.Counter()
        for cid, nid, title, src, oid, posted in se.query(Opportunity.company_id, Opportunity.sam_notice_id, Opportunity.title, Opportunity.source, Opportunity.id, Opportunity.sam_posted_date).filter(Opportunity.sam_posted_date >= "2026-12-22"):
            c[("walkthrough company" if cid == "co-demo-tidewater" else cid if cid.startswith(("co-walk-", "co-verify-")) else "other company",
               "has a notice id" if nid else "no notice id", "says fictional" if "(fictional)" in (title or "") else "real title", src or "", oid.split("-")[0], (posted or "")[:10])] += 1
        P("staging records dated Dec 22 or later:", sum(c.values()))
        for k, n in sorted(c.items()): P("  ", n, "|", " | ".join(k))
        P("staging stored public notices dated Dec 22 or later:", se.query(PublicNotice).filter(PublicNotice.posted_date >= "2026-12-22").count())
        cols = {r[0] for r in se.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name='email_log'"))}
        pick = [x for x in ("status", "created_at", "delivered_at", "updated_at", "detail") if x in cols]
        for r in se.execute(text(f"SELECT {', '.join(pick)} FROM email_log WHERE kind='preview_link' ORDER BY created_at DESC LIMIT 3")): P("preview email", dict(zip(pick, map(str, r))))
        P("staging emails in the last 24 hours by kind and status", [tuple(r) for r in se.execute(text("SELECT kind, status, count(*) FROM email_log WHERE created_at >= now() - interval '24 hours' GROUP BY 1,2"))])
    finally: se.close()


def main():
    if os.environ.get("D2_VERIFY") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    for f in (production, staging):
        try: f()
        except Exception as e: P(f.__name__, "failed", type(e).__name__, str(e)[:300])


if __name__ == "__main__": main()
