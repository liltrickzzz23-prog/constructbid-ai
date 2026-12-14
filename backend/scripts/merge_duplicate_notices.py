"""Fold existing duplicate rows for the same procurement into one row per company.

    python -m scripts.merge_duplicate_notices            # dry run: report only
    MERGE_APPLY=1 python -m scripts.merge_duplicate_notices
    MERGE_UNDO=1 python -m scripts.merge_duplicate_notices

Nothing is deleted. For each group (same solicitation number in the same top-level agency, or the same
notice id) the most recently posted row becomes primary. The others get superseded_by=<primary id> and are
hidden from lists. The primary row gets the full notice history in `versions`. If an older row has a user
decision (pursuing, submitted, won, lost, passed) or notes and the primary doesn't, they are carried over.
Undo clears superseded_by on every row it set and leaves the history in place.
"""
import os, collections
from app.database import SessionLocal, Opportunity, init_db
from app import ingest as ING
from app.main import o2d

RANK = {"new": 0, "passed": 1, "pursuing": 2, "submitted": 3, "lost": 4, "won": 5}

def main():
    init_db()
    apply = os.environ.get("MERGE_APPLY") == "1"; undo = os.environ.get("MERGE_UNDO") == "1"
    se = SessionLocal()
    try:
        if undo:
            n = 0
            for r in se.query(Opportunity).filter(Opportunity.superseded_by.isnot(None)).all():
                r.superseded_by = None; n += 1
            se.commit(); print(f"[MERGE] Undo: restored {n} rows"); return
        rows = se.query(Opportunity).filter(Opportunity.superseded_by.is_(None)).all()
        groups = collections.defaultdict(list)
        for r in rows:
            groups[(r.company_id, ING.group_key(o2d(r)))].append(r)
        dup = {k: v for k, v in groups.items() if len(v) > 1}
        stats = collections.Counter(); carried = 0
        for (cid, g), rs in dup.items():
            rs.sort(key=lambda r: (r.sam_posted_date or "", r.created_at or 0))
            primary = rs[-1]; others = rs[:-1]
            types = [r.sam_type for r in rs]
            stats["stage change" if len({ING.stage_key(t) for t in types}) > 1 else "same stage, newer version"] += 1
            hist = []
            for r in rs:
                hist.extend(r.versions or [ING.version_entry(o2d(r))])
            seen = set(); hist2 = []
            for h in sorted(hist, key=lambda h: h.get("sam_posted_date") or ""):
                if h.get("sam_notice_id") in seen: continue
                seen.add(h.get("sam_notice_id")); hist2.append(h)
            best = max(rs, key=lambda r: RANK.get(r.status or "new", 0))
            if apply:
                primary.versions = hist2
                if RANK.get(best.status or "new", 0) > RANK.get(primary.status or "new", 0):
                    primary.status = best.status; carried += 1
                notes = [r.notes for r in rs if (r.notes or "").strip()]
                if notes and not (primary.notes or "").strip(): primary.notes = "\n\n".join(dict.fromkeys(notes))
                if not primary.value and any(r.value for r in rs): primary.value = max(r.value or 0 for r in rs)
                for r in others: r.superseded_by = primary.id
        if apply: se.commit()
        print(f"[MERGE] {'Applied' if apply else 'Dry run'}: {len(dup)} procurements had duplicates, "
              f"{sum(len(v)-1 for v in dup.values())} rows {'hidden' if apply else 'would be hidden'} (not deleted). "
              f"Breakdown: {dict(stats)}. User decisions carried to primary: {carried}")
    finally:
        se.close()

if __name__ == "__main__":
    main()
