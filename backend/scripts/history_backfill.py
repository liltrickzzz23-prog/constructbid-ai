"""Staging only: fill in the last ~120 days of construction notices that were archived before ConstructBid began
storing notices centrally (Dec 15), from SAM.gov's public archived-opportunities files (Data Services, refreshed weekly).

Runs in the preview pre-deploy when HIST_BACKFILL=1 and COPY_TARGET_IS_PREVIEW=1. Adds rows to public_notices only
(source="archive", active="No"); never changes an existing row; never touches company data. Never fails the deploy.
Prints [HISTBF] lines.
"""
import os, sys, json, asyncio, tempfile, collections
from datetime import date, datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: print("[HISTBF]", *a, flush=True)
BASE = "https://sam.gov/api/prod/fileextractservices/v1/api"
DAYS = int(os.environ.get("HIST_BACKFILL_DAYS", "120"))

async def list_files():
    import httpx
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as c:
        for dom in ("Contract%20Opportunities/Archived%20Data", "Contract%20Opportunities"):
            try:
                r = await c.get(f"{BASE}/listfiles?domain={dom}&privacy=Public")
                P("list", dom, r.status_code, r.text[:600].replace("\n", " "))
            except Exception as e: P("list failed", dom, type(e).__name__)

async def fetch(name, path):
    import httpx
    url = f"{BASE}/download/Contract%20Opportunities/Archived%20Data/{name}?privacy=Public"
    async with httpx.AsyncClient(timeout=httpx.Timeout(60, read=600), follow_redirects=True) as c:
        async with c.stream("GET", url) as r:
            if r.status_code != 200: return f"HTTP {r.status_code}"
            with open(path, "wb") as f:
                async for chunk in r.aiter_bytes(1 << 20): f.write(chunk)
    return os.path.getsize(path)

def save(se, rows):
    """Insert, skipping any notice already stored (another run, or the daily import, may have added it meanwhile)."""
    from app.database import PublicNotice
    if se.bind.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
        se.execute(insert(PublicNotice).values(rows).on_conflict_do_nothing(index_elements=["notice_id"]))
    else:
        for r in rows:
            if not se.get(PublicNotice, r["notice_id"]): se.add(PublicNotice(**r))
    se.commit()

def main():
    if os.environ.get("HIST_BACKFILL") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    from app import sync as SYNC, ingest as ING
    from app.database import SessionLocal, PublicNotice
    asyncio.run(list_files())
    frm = (date.today() - timedelta(days=DAYS)).isoformat()
    names = [n.strip() for n in os.environ.get("HIST_BACKFILL_FILES", "FY2027_archived_opportunities.csv,FY2026_archived_opportunities.csv").split(",") if n.strip()]
    se = SessionLocal(); added = collections.Counter(); weeks = collections.Counter()
    try:
        have = {nid for (nid,) in se.query(PublicNotice.notice_id).all()}
        now = datetime.utcnow()
        for name in names:
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
            try: got = asyncio.run(fetch(name, tmp.name))
            except Exception as e: got = f"{type(e).__name__}"
            P("download", name, got)
            if not isinstance(got, int): os.unlink(tmp.name); continue
            f, rd, mapping, missing = SYNC._mapped_rows(tmp.name)
            P("columns", len(rd.fieldnames or []), "missing", missing, "unmapped", [h for h, v in mapping.items() if not v][:12])
            batch = []
            with f:
                for raw in rd:
                    r = {mapping[k]: v for k, v in raw.items() if k in mapping and mapping[k]}
                    try: n = SYNC.row_to_notice(r)
                    except Exception: added["bad_row"] += 1; continue
                    if not n: added["bad_row"] += 1; continue
                    added["rows"] += 1
                    if (n.get("sam_posted_date") or "")[:10] < frm: continue
                    if ING.stage_key(n.get("sam_type"), n.get("title")) == "award": continue
                    if not (SYNC.construction_scope(n.get("naics"), n.get("psc_code")) or SYNC.trade_titled(n)): continue
                    nid = n["sam_notice_id"]
                    if nid in have: added["already_stored"] += 1; continue
                    have.add(nid)
                    desc = " ".join((n.pop("_description_full", None) or "").split())
                    d = {k: n.get(k) for k in SYNC.HISTORY_FIELDS} | {"hist_desc": desc[:1500], "sam_active": "No"}
                    batch.append(dict(notice_id=nid, group_key=ING.group_key(n), naics=n.get("naics"), posted_date=n.get("sam_posted_date"),
                                      response_deadline=n.get("due_date"), active="No", data=d, description_text=None, content_hash="archive",
                                      source="archive", first_seen_at=now, last_seen_at=now, last_changed_at=now))
                    added["added"] += 1; added["with_text"] += bool(desc)
                    weeks[(date.fromisoformat(n["sam_posted_date"][:10]) - timedelta(days=date.fromisoformat(n["sam_posted_date"][:10]).weekday())).isoformat()] += 1
                    if len(batch) >= 1000: save(se, batch); batch = []
            if batch: save(se, batch)
            os.unlink(tmp.name)
        P("result", dict(added))
        for w in sorted(weeks): P("week", w, weeks[w])
    except Exception as e:
        se.rollback(); P("failed", type(e).__name__, str(e)[:300])
    finally: se.close()

if __name__ == "__main__":
    try: main()
    except Exception as e: P("failed", type(e).__name__, str(e)[:300])
