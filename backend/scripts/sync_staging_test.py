"""Staging only: download SAM.gov's real daily public extract, import it, run recovery matching for every
company, and print a per-company report. Refuses to run unless COPY_TARGET_IS_PREVIEW=1.
Sends no notifications (recovery never notifies, and background jobs are disabled in the preview)."""
import os, sys, asyncio, csv, tempfile, time
from collections import Counter
from datetime import datetime, date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
    print("[SYNCTEST] refusing: not the preview environment"); sys.exit(0)
if os.environ.get("SYNC_TEST", "1") != "1":
    print("[SYNCTEST] skipped (SYNC_TEST!=1)"); sys.exit(0)

from app.database import init_db, SessionLocal, Company, Opportunity, PublicNotice, SyncRun, OppEvent
from app import sync as SYNC, ingest as ING
import app.main as m

def inspect_file(path):
    """Report on the raw file: columns, encoding, description column contents."""
    with SYNC.open_text(path) as f:
        rd = csv.DictReader(f)
        cols = rd.fieldnames or []
        print(f"[SYNCTEST] encoding={f.encoding} columns={len(cols)}: {cols}")
        unmapped = [c for c in cols if not SYNC.COLS.get(SYNC._norm(c))]
        print(f"[SYNCTEST] unmapped columns: {unmapped}")
        n = 0; types = Counter(); desc_kinds = Counter(); lens = []; active = Counter(); sample = None
        for r in rd:
            n += 1; types[r.get("Type", "")] += 1; active[r.get("Active", "")] += 1
            d = (r.get("Description") or "").strip()
            k = "empty" if not d else ("url" if d.startswith("http") and len(d) < 300 else "text")
            desc_kinds[k] += 1
            if k == "text": lens.append(len(d))
            if k == "text" and sample is None and len(d) > 400: sample = (r.get("NoticeId"), d[:300])
    lens.sort()
    print(f"[SYNCTEST] rows={n} active={dict(active)} types={dict(types)}")
    print(f"[SYNCTEST] description column: {dict(desc_kinds)}; text length median={lens[len(lens)//2] if lens else 0} p90={lens[int(len(lens)*.9)] if lens else 0} max={lens[-1] if lens else 0}")
    if sample: print(f"[SYNCTEST] description sample {sample[0]}: {sample[1]!r}")

async def main():
    init_db()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
    t0 = time.time()
    ok, attempts, info = await SYNC.download_extract(tmp.name)
    print(f"[SYNCTEST] download ok={ok} attempts={attempts} info={info if ok else SYNC.redact(info)} in {time.time()-t0:.0f}s")
    if not ok: return
    inspect_file(tmp.name)
    se = SessionLocal()
    # Pre-outage picture: newest opportunity per company before this run
    before = {}
    for c in se.query(Company).all():
        newest = se.query(Opportunity.created_at).filter(Opportunity.company_id == c.id).order_by(Opportunity.created_at.desc()).first()
        before[c.id] = {"name": (c.name or "").strip(), "newest": newest[0] if newest else None,
                        "ids": {o.id for o in se.query(Opportunity.id).filter(Opportunity.company_id == c.id).all()},
                        "visible": se.query(Opportunity).filter(Opportunity.company_id == c.id, Opportunity.superseded_by.is_(None)).count()}
    run = SYNC.start_run(se, "extract", "staging-test")
    t1 = time.time()
    counts = SYNC.import_extract_file(se, tmp.name, naics_filter=SYNC.all_company_naics(se))
    counts["seconds"] = round(time.time() - t1, 1); counts["file_bytes"] = info.get("bytes")
    SYNC.finish_run(se, run, True, counts)
    print(f"[SYNCTEST] import: {counts}")
    os.unlink(tmp.name)

    t2 = time.time()
    totals = await m.run_matching(se, trigger="staging-recovery")
    print(f"[SYNCTEST] matching: {totals} in {time.time()-t2:.0f}s")
    today = date.today()
    for c in se.query(Company).all():
        b = before.get(c.id, {}); cd = m.c2d(c)
        new = [o for o in se.query(Opportunity).filter(Opportunity.company_id == c.id).all() if o.id not in b.get("ids", set())]
        vis = [o for o in new if not o.superseded_by]
        stages = Counter(ING.stage_key(o.sam_type) for o in vis)
        soon = sorted([o for o in vis if o.due_date and o.due_date <= (today + timedelta(days=14)).isoformat()], key=lambda o: o.due_date)
        scores = [m.score(m.o2d(o), cd)["score"] for o in vis]
        upd = se.query(OppEvent).filter(OppEvent.company_id == c.id, OppEvent.kind.in_(["stage_changed", "deadline_changed", "updated"]), OppEvent.created_at >= datetime.utcnow() - timedelta(hours=2)).count()
        print(f"[SYNCTEST] company {c.id[:8]} '{b.get('name')}' plan={c.plan_status} naics={cd.get('naics')} regions={cd.get('regions')} "
              f"last_new_before={b.get('newest')} visible_before={b.get('visible')} recovered={len(vis)} (rows {len(new)}) "
              f"updates_to_existing={upd} stages={dict(stages)} due_in_14d={len(soon)} score>=75={sum(1 for s in scores if s>=75)} "
              f"with_description={sum(1 for o in vis if o.description_status=='fetched')}")
        for o in soon[:5]:
            print(f"[SYNCTEST]    due {o.due_date} | {ING.stage_key(o.sam_type)} | {o.title[:70]} | {o.pop_state} | {o.sam_notice_id}")
    st = SYNC.health(se)
    print(f"[SYNCTEST] health: {st}")
    se.close()

asyncio.run(main())
