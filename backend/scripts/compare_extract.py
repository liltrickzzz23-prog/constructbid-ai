"""Staging only. Read-only check of the public extract against data SAM.gov's API returned before the outage.

For every notice that exists both in public_notices (from today's extract, preview DB) and as an API-sourced
opportunity in the source DB (read with SELECT only), compare the fields both carry. Also reports each
company's plan and trial status, because matching skips companies whose trial has ended.
"""
import os, sys
from collections import Counter, defaultdict
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
    print("[COMPARE] refusing: not the preview environment"); sys.exit(0)

from sqlalchemy import create_engine, select, MetaData, Table
from app.database import SessionLocal, PublicNotice, Company
import app.main as m

src_url = os.environ.get("SOURCE_DATABASE_URL", "")
if src_url.startswith("postgres://"): src_url = src_url.replace("postgres://", "postgresql+psycopg://", 1)
elif src_url.startswith("postgresql://"): src_url = src_url.replace("postgresql://", "postgresql+psycopg://", 1)
src = create_engine(src_url, pool_pre_ping=True)
md = MetaData()
opps = Table("opportunities", md, autoload_with=src)
comps = Table("companies", md, autoload_with=src)

se = SessionLocal()
pub = {p.notice_id: p for p in se.query(PublicNotice).all()}
print(f"[COMPARE] public notices stored: {len(pub)}")

with src.connect() as c:
    rows = c.execute(select(opps.c.sam_notice_id, opps.c.title, opps.c.sam_sol_number, opps.c.sam_type, opps.c.due_date, opps.c.set_aside,
                            opps.c.location, opps.c.poc_email, opps.c.naics, opps.c.agency, opps.c.scope)
                     .where(opps.c.source == "sam.gov", opps.c.sam_notice_id.isnot(None))).all()
    crow = c.execute(select(comps.c.id, comps.c.name, comps.c.plan_status, comps.c.trial_ends_at, comps.c.naics, comps.c.created_at)).all()

def norm(s): return " ".join(str(s or "").split()).strip().lower()
fields = ("title", "sam_sol_number", "sam_type", "due_date", "set_aside", "location", "poc_email", "naics", "agency")
checked = {}; diffs = defaultdict(list); types = Counter()
for r in rows:
    p = pub.get(r.sam_notice_id)
    if not p or r.sam_notice_id in checked: continue
    d = p.data or {}; checked[r.sam_notice_id] = 1; types[d.get("sam_type")] += 1
    for f in fields:
        a, b = norm(getattr(r, f)), norm(d.get(f))
        if f == "agency": a, b = a.split(".")[0], b.split(".")[0]
        if f == "sam_type" and a and b and (a in b or b in a): continue
        if a != b: diffs[f].append((r.sam_notice_id, getattr(r, f), d.get(f)))
    if str(r.scope or "").startswith("http") and not p.description_text: diffs["description_missing"].append((r.sam_notice_id, "", ""))
print(f"[COMPARE] notices present in both: {len(checked)} by type {dict(types)}")
for f in fields + ("description_missing",):
    ds = diffs.get(f, [])
    print(f"[COMPARE] {f}: {len(checked)-len(ds) if f!='description_missing' else len(checked)-len(ds)} match, {len(ds)} differ")
    for nid, a, b in ds[:4]:
        print(f"[COMPARE]    {nid[:12]} api={str(a)[:70]!r} extract={str(b)[:70]!r}")

now = datetime.utcnow()
for r in crow:
    active = r.plan_status == "active" or (r.plan_status == "trial" and (r.trial_ends_at is None or now < r.trial_ends_at))
    n = c2 = None
    print(f"[COMPARE] company {r.id[:8]} '{(r.name or '').strip()}' plan={r.plan_status} trial_ends={r.trial_ends_at} created={r.created_at} naics={len(r.naics or [])} matched_by_sync={active and bool(r.naics)}")
se.close()
