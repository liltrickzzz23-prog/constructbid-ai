"""Historical notices from SAM.gov's public archived-opportunities files (Data Services, refreshed weekly by GSA).

Used only for history: the market coverage check and future reporting. Archived rows are stored in public_notices
with source="archive" and active="No", and are never matched to companies, so they can't create opportunities,
notifications, AI work or emails. A notice already stored is never touched. Award notices are skipped.

One-time fill: the first run takes the last BACKFILL_DAYS days. After that, a weekly run takes the last REFRESH_DAYS
days (notices archived since). Each run downloads the current fiscal year's file, plus last year's when the window
reaches back past October 1.
"""
import os, tempfile, asyncio
from datetime import date, datetime, timedelta

BASE = "https://sam.gov/api/prod/fileextractservices/v1/api/download/Contract%20Opportunities/Archived%20Data"
BACKFILL_DAYS = int(os.environ.get("ARCHIVE_BACKFILL_DAYS", "120"))
REFRESH_DAYS = int(os.environ.get("ARCHIVE_REFRESH_DAYS", "45"))
EVERY_DAYS = 7

def fiscal_year(d): return d.year + 1 if d.month >= 10 else d.year

def files_for(start, end):
    return [f"FY{fy}_archived_opportunities.csv" for fy in range(fiscal_year(end), fiscal_year(start) - 1, -1)]

def _when(s):
    try: return datetime.fromisoformat((s or "")[:19].replace("T", " "))
    except ValueError: return None

def save(se, rows):
    """Insert, skipping any notice already stored (the daily import or another run may have added it)."""
    from app.database import PublicNotice
    if not rows: return
    if se.bind.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
        se.execute(insert(PublicNotice).values(rows).on_conflict_do_nothing(index_elements=["notice_id"]))
    else:
        for r in rows:
            if not se.get(PublicNotice, r["notice_id"]): se.add(PublicNotice(**r))
    se.commit()

def import_file(se, path, since, counts=None):
    """Add archived construction notices posted on or after `since` from one archived-opportunities CSV."""
    from app import sync as SYNC, ingest as ING
    from app.database import PublicNotice
    counts = counts if counts is not None else {}
    have = {nid for (nid,) in se.query(PublicNotice.notice_id).all()}
    frm = since.isoformat(); batch = []
    f, rd, mapping, missing = SYNC._mapped_rows(path)
    if missing: raise ValueError(f"archived file is missing columns: {missing}")
    with f:
        for raw in rd:
            r = {mapping[k]: v for k, v in raw.items() if k in mapping and mapping[k]}
            try: n = SYNC.row_to_notice(r)
            except Exception: counts["bad_rows"] = counts.get("bad_rows", 0) + 1; continue
            if not n: continue
            counts["rows"] = counts.get("rows", 0) + 1
            if (n.get("sam_posted_date") or "")[:10] < frm: continue
            if ING.stage_key(n.get("sam_type"), n.get("title")) == "award": counts["awards_skipped"] = counts.get("awards_skipped", 0) + 1; continue
            if not (SYNC.construction_scope(n.get("naics"), n.get("psc_code")) or SYNC.trade_titled(n)): continue
            nid = n["sam_notice_id"]
            if nid in have: counts["already_stored"] = counts.get("already_stored", 0) + 1; continue
            have.add(nid)
            desc = " ".join((n.pop("_description_full", None) or "").split())
            posted = _when(n.get("sam_posted_date")) or datetime.utcnow()
            d = {k: n.get(k) for k in SYNC.HISTORY_FIELDS} | {"hist_desc": desc[:1500], "sam_active": "No"}
            # timestamps are the posting date, so nothing that looks for recently seen or changed notices treats these as new
            batch.append(dict(notice_id=nid, group_key=ING.group_key(n), naics=n.get("naics"), posted_date=n.get("sam_posted_date"),
                              response_deadline=n.get("due_date"), active="No", data=d, description_text=None, content_hash="archive",
                              source="archive", first_seen_at=posted, last_seen_at=posted, last_changed_at=posted))
            counts["added"] = counts.get("added", 0) + 1
            if len(batch) >= 1000: save(se, batch); batch = []
    save(se, batch)
    return counts

async def download(name, path):
    import httpx
    async with httpx.AsyncClient(timeout=httpx.Timeout(60, read=600), follow_redirects=True) as c:
        async with c.stream("GET", f"{BASE}/{name}?privacy=Public") as r:
            if r.status_code != 200: return f"HTTP {r.status_code}"
            with open(path, "wb") as fh:
                async for chunk in r.aiter_bytes(1 << 20): fh.write(chunk)
    return os.path.getsize(path)

def due(se):
    """(run now?, days to take): first run = backfill; then weekly."""
    from app.database import SyncRun, PublicNotice
    if os.environ.get("ARCHIVE_IMPORT", "1") != "1": return False, 0
    last = se.query(SyncRun).filter(SyncRun.kind == "archive", SyncRun.status.in_(["success", "success_zero"])).order_by(SyncRun.started_at.desc()).first()
    if not last:
        has = se.query(PublicNotice.notice_id).filter(PublicNotice.source == "archive").first()
        return True, (REFRESH_DAYS if has else BACKFILL_DAYS)
    return datetime.utcnow() - last.started_at >= timedelta(days=EVERY_DAYS), REFRESH_DAYS

async def run(se, days=None, trigger="scheduled"):
    """Download and import. Records a SyncRun(kind='archive'). Never raises into the caller's loop."""
    import uuid
    from app.database import SyncRun
    from app import sync as SYNC
    days = days or REFRESH_DAYS
    today = date.today(); since = today - timedelta(days=days)
    sr = SyncRun(id=uuid.uuid4().hex, kind="archive", trigger=trigger, status="running", counts={"days": days}); se.add(sr); se.commit()
    counts = {"days": days}; t0 = datetime.utcnow()
    try:
        for name in files_for(since, today):
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
            try:
                got = await download(name, tmp.name)
                counts.setdefault("files", {})[name] = got
                if isinstance(got, int): import_file(se, tmp.name, since, counts)
            finally:
                try: os.unlink(tmp.name)
                except OSError: pass
        counts["seconds"] = round((datetime.utcnow() - t0).total_seconds(), 1)
        sr.status = "success" if counts.get("added") else "success_zero"; sr.counts = counts; sr.finished_at = datetime.utcnow(); se.commit()
    except Exception as e:
        se.rollback(); sr = se.get(SyncRun, sr.id)
        sr.status = "failed"; sr.error_kind = "other"; sr.error_detail = SYNC.redact(str(e))[:300]; sr.counts = counts; sr.finished_at = datetime.utcnow(); se.commit()
    return counts
