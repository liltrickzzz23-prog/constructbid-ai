"""Read-only: each outage-credit account's real timeline and best open opportunities, from PRODUCTION (read-only session)."""
import os, sys
from collections import Counter
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit(0)
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import app.main as m
from app.database import Company, Opportunity, User, SyncRun

def norm(u):
    for p in ("postgresql://", "postgres://"):
        if u.startswith(p): u = "postgresql+psycopg://" + u[len(p):]
    return u

eng = create_engine(norm(os.environ["SOURCE_DATABASE_URL"]), connect_args={"options": "-c default_transaction_read_only=on"})
se = sessionmaker(bind=eng)()
IDS = ["co-47174cf3", "co-5ee82118", "co-f462e76e", "co-e2654562"]
soon = (date.today() + timedelta(days=3)).isoformat()
# Platform-wide: when SAM.gov rows stopped arriving before the Dec 15 recovery
allsam = [o.created_at for o in se.query(Opportunity).filter(Opportunity.source == "sam.gov").all() if o.created_at]
pre = sorted(d for d in allsam if d < m.datetime(2026, 12, 15))
print(f"[TIMELINE] platform: sam.gov rows by month before Dec 15: {dict(sorted(Counter(d.strftime('%Y-%m') for d in pre).items()))}; last={pre[-1] if pre else None}", flush=True)
by_day = Counter(d.strftime('%Y-%m-%d') for d in pre if d >= m.datetime(2026, 6, 20))
print(f"[TIMELINE] platform: sam.gov rows per day Jun 20 onward: {dict(sorted(by_day.items()))}", flush=True)
for cid in IDS:
    c = se.get(Company, cid); cd = m.c2d(c)
    rows = se.query(Opportunity).filter(Opportunity.company_id == cid).all()
    sam = sorted(o.created_at for o in rows if o.source == "sam.gov" and o.created_at and o.created_at < m.datetime(2026, 12, 15))
    months = dict(sorted(Counter(d.strftime('%Y-%m') for d in sam).items()))
    opn = sorted(([m.o2d(o) | {"score": m.score(m.o2d(o), cd)["score"]} for o in rows if (o.due_date or "") >= soon]), key=lambda x: -x["score"])
    vis = [o for o in opn if m.GEO.visible(m.geo_scope(se, cd), m.GEO.geo_class(o.get("location"), cd))]
    print(f"[TIMELINE] {cid} {c.name!r}: signed_up={c.created_at:%Y-%m-%d} trial_ends={c.trial_ends_at:%Y-%m-%d} plan={c.plan_status} "
          f"first_match={sam[0] if sam else None} last_pre_outage_match={sam[-1] if sam else None} matches_by_month={months} "
          f"open_due_3plus_days={len(opn)} strong_75plus={sum(1 for o in opn if o['score'] >= 75)} geo_scope={m.geo_scope(se, cd)}", flush=True)
    for o in vis[:4]:
        print(f"[TIMELINE]    top: score={o['score']} due={o['due_date']} loc={o.get('location')} {o['title'][:90]!r} | {(o.get('agency') or '').split('.')[-1][:40]!r}", flush=True)
se.close()
