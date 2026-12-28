"""D2 assessment (staging only, isolated): what would STORE_ALL_NOTICES=1 cost on Postgres?

Creates a scratch schema d2_probe in the STAGING database, imports today's public SAM.gov extract into it with the
production import code (app.sync.import_extract_file, naics_filter=None = what STORE_ALL does), measures time, CPU,
peak memory and table sizes, repeats the import (a typical next-day run), times a matching-style query, then drops
the schema. Production is not touched; staging's own tables are not touched. Prints [D2PROBE] lines.
Runs in the staging pre-deploy when D2_PROBE=1 and COPY_TARGET_IS_PREVIEW=1."""
import os, sys, time, json, asyncio, tempfile, resource
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, ".."))


def P(*a): print("[D2PROBE]", *a, flush=True)


def main():
    if os.environ.get("D2_PROBE") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    from app import database as D
    url = D.DATABASE_URL
    if not url.startswith("postgresql"): P("needs Postgres"); return
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from app import sync as SYNC
    from app.database import Base, PublicNotice
    root = create_engine(url)
    with root.begin() as c: c.execute(text("DROP SCHEMA IF EXISTS d2_probe CASCADE")); c.execute(text("CREATE SCHEMA d2_probe"))
    eng = create_engine(url, connect_args={"options": "-c search_path=d2_probe"})
    try:
        Base.metadata.create_all(eng, tables=[PublicNotice.__table__])
        S = sessionmaker(bind=eng)
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
        ok, attempts, info = asyncio.run(SYNC.download_extract(tmp.name))
        P("download", ok, json.dumps(info if isinstance(info, dict) else str(info))[:160])
        if not ok: return
        for label in ("first_import_all_industries", "next_day_same_file"):
            se = S(); t0 = time.time(); c0 = time.process_time(); r0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            counts = SYNC.import_extract_file(se, tmp.name, naics_filter=None, deactivate=True)
            se.close()
            P(label, "wall_s", round(time.time() - t0, 1), "cpu_s", round(time.process_time() - c0, 1), "peak_rss_mb", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
              "rss_before_mb", round(r0 / 1024), json.dumps({k: counts.get(k) for k in ("rows", "kept", "new", "updated", "unchanged", "with_description")}))
            with eng.connect() as c:
                P(label, "sizes", json.dumps({k: c.execute(text(f"SELECT {f}('d2_probe.public_notices')")).scalar() for k, f in
                  (("total", "pg_total_relation_size"), ("heap", "pg_relation_size"), ("indexes", "pg_indexes_size"))}))
        with eng.connect() as c:
            c.execute(text("ANALYZE d2_probe.public_notices"))
            P("rows", c.execute(text("SELECT count(*), sum(CASE WHEN description_text IS NULL THEN 0 ELSE 1 END) FROM d2_probe.public_notices")).fetchone())
            for q, nm in (("SELECT count(*) FROM d2_probe.public_notices WHERE naics LIKE '2382%' AND active='Yes'", "naics_prefix_query"),
                          ("SELECT notice_id, data, description_text FROM d2_probe.public_notices WHERE naics IN ('236220','238220','238160') AND active='Yes'", "customer_match_fetch"),
                          ("SELECT notice_id, content_hash FROM d2_probe.public_notices", "import_existing_scan")):
                t0 = time.time(); n = len(c.execute(text(q)).fetchall()); P(nm, "rows", n, "ms", round(1000 * (time.time() - t0)))
        os.unlink(tmp.name)
    finally:
        with root.begin() as c: c.execute(text("DROP SCHEMA IF EXISTS d2_probe CASCADE"))
        P("scratch schema dropped")


if __name__ == "__main__":
    try: main()
    except Exception as e: P("failed", type(e).__name__, str(e)[:300])
