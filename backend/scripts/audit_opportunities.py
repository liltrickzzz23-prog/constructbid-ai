"""Staging audit of SAM.gov ingestion: missing fields, duplicates, and a live comparison against SAM.gov.

    COPY_TARGET_IS_PREVIEW=1 AUDIT_SAM_KEY=<key> python -m scripts.audit_opportunities

Read-only against the database. Makes at most AUDIT_MAX_CALLS (default 12) SAM.gov API calls.
Prints a report to stdout (Railway logs). Never prints API keys.
"""
import os, sys, json, re, collections
import httpx
from app.database import SessionLocal, Opportunity, Company

SEARCH = "https://api.sam.gov/prod/opportunities/v2/search"
P = lambda *a: print("[AUDIT]", *a, flush=True)

def pct(n, d): return f"{n} ({(100*n/d if d else 0):.0f}%)"

def db_report(se):
    opps = [o for o in se.query(Opportunity).all() if not getattr(o, "superseded_by", None)]
    P("Counting visible rows only (rows merged into a newer notice are excluded)")
    sam = [o for o in opps if (o.source or "") == "sam.gov"]
    P(f"Total opportunities: {len(opps)}  from SAM.gov: {len(sam)}  manual/other: {len(opps)-len(sam)}")
    by_type = collections.Counter((o.sam_type or "(blank)") for o in sam)
    P("By notice type:", dict(by_type.most_common()))
    def missing(field_fn, label):
        tot = collections.Counter(); miss = collections.Counter()
        for o in sam:
            t = o.sam_type or "(blank)"; tot[t] += 1
            if field_fn(o): miss[t] += 1
        P(f"Missing {label}: {pct(sum(miss.values()), len(sam))}  by type: " +
          ", ".join(f"{t} {miss[t]}/{tot[t]}" for t in tot if miss[t]))
    missing(lambda o: not (o.due_date or "").strip(), "deadline")
    missing(lambda o: not (o.value or 0), "value")
    missing(lambda o: not (o.location or "").strip(), "location (state)")
    missing(lambda o: (o.scope or "").strip().lower().startswith("http") or not (o.scope or "").strip(), "description text (stored as link or empty)")
    missing(lambda o: not (o.poc_email or "").strip(), "contact email")
    missing(lambda o: not (o.sam_sol_number or "").strip(), "solicitation number")

    # Duplicates
    by_nid = collections.defaultdict(list); by_sol = collections.defaultdict(list); by_title = collections.defaultdict(list)
    for o in opps:
        if o.sam_notice_id: by_nid[(o.company_id, o.sam_notice_id)].append(o)
        if (o.sam_sol_number or "").strip(): by_sol[(o.company_id, o.sam_sol_number.strip().upper())].append(o)
        by_title[(o.company_id, re.sub(r"\W+", " ", (o.title or "").lower()).strip(), (o.agency or "").lower())].append(o)
    d_nid = {k: v for k, v in by_nid.items() if len(v) > 1}
    d_sol = {k: v for k, v in by_sol.items() if len(v) > 1}
    d_title = {k: v for k, v in by_title.items() if len(v) > 1}
    P(f"Duplicate groups, same notice ID within a company: {len(d_nid)} groups, {sum(len(v)-1 for v in d_nid.values())} extra rows")
    P(f"Groups sharing a solicitation number within a company: {len(d_sol)} groups, {sum(len(v) for v in d_sol.values())} rows")
    P(f"Groups with identical title and agency within a company: {len(d_title)} groups, {sum(len(v)-1 for v in d_title.values())} extra rows")
    kinds = collections.Counter()
    for v in d_sol.values():
        types = tuple(sorted(set(o.sam_type or "?" for o in v)))
        same_nid = len(set(o.sam_notice_id for o in v)) == 1
        kinds[("same notice ID" if same_nid else "different notice IDs") + " | types " + "/".join(types)] += 1
    for k, n in kinds.most_common(12): P(f"   {n:>4}  {k}")
    # The reported example
    for o in opps:
        if "635-21-139" in (o.title or "") or "parking garage 1" in (o.title or "").lower():
            P(f"Example: company={o.company_id} id={o.id} notice={o.sam_notice_id} sol={o.sam_sol_number} type={o.sam_type} "
              f"posted={o.sam_posted_date} due={o.due_date!r} status={o.status} created={o.created_at}")
    # Freshness: when did each company last receive a SAM.gov opportunity?
    last = {}
    for o in sam:
        if o.created_at and (o.company_id not in last or o.created_at > last[o.company_id]): last[o.company_id] = o.created_at
    names = {c.id: c.name for c in se.query(Company).all()}
    keys = {c.id: bool(c.sam_api_key) for c in se.query(Company).all()}
    for cid, dt in sorted(last.items(), key=lambda x: x[1], reverse=True):
        P(f"Freshness: {names.get(cid, cid)!r} last new SAM.gov opportunity {dt:%Y-%m-%d}  key saved: {keys.get(cid)}")
    stale = sum(1 for o in sam if not (o.due_date or "").strip() and (o.sam_posted_date or "")[:10] < "2026-10-01")
    P(f"Opportunities with no deadline posted before Oct 1 that still show as open: {stale}")
    return sam, d_sol

def live_sample(sam):
    key = os.environ.get("AUDIT_SAM_KEY", "")
    cid = os.environ.get("AUDIT_KEY_COMPANY_ID")
    if cid:
        se = SessionLocal()
        try:
            co = se.query(Company).filter(Company.id == cid).first()
            if co and co.sam_api_key: key = co.sam_api_key; P(f"Using the SAM.gov key saved on company {cid}")
        finally:
            se.close()
    if not key:
        P("No AUDIT_SAM_KEY set, skipping live comparison."); return
    max_calls = int(os.environ.get("AUDIT_MAX_CALLS", "12")); calls = 0
    picks, seen_types = [], set()
    for o in sorted(sam, key=lambda o: (o.created_at or 0), reverse=True):
        if not o.sam_notice_id: continue
        want = ("635-21-139" in (o.title or "") or "573-21-106" in (o.title or "") or (o.sam_type not in seen_types))
        if want and o.sam_notice_id not in {p.sam_notice_id for p in picks}:
            picks.append(o); seen_types.add(o.sam_type)
        if len(picks) >= 6: break
    with httpx.Client(timeout=30) as c:
        for o in picks:
            if calls >= max_calls: break
            posted = (o.sam_posted_date or "")[:10]
            from datetime import datetime, timedelta
            try: pd = datetime.strptime(posted, "%Y-%m-%d")
            except Exception: pd = datetime.utcnow()
            params = {"api_key": key, "noticeid": o.sam_notice_id, "limit": 1,
                      "postedFrom": (pd - timedelta(days=3)).strftime("%m/%d/%Y"), "postedTo": (pd + timedelta(days=3)).strftime("%m/%d/%Y")}
            r = c.get(SEARCH, params=params); calls += 1
            if r.status_code == 429: P("SAM.gov rate limit reached. Stopping live comparison."); return
            if r.status_code != 200: P(f"Notice {o.sam_notice_id}: HTTP {r.status_code}"); continue
            data = (r.json().get("opportunitiesData") or [])
            if not data: P(f"Notice {o.sam_notice_id}: not returned by search"); continue
            s = data[0]
            pop = s.get("placeOfPerformance") or {}
            city = ((pop.get("city") or {}).get("name") if isinstance(pop.get("city"), dict) else None)
            state = ((pop.get("state") or {}).get("code") if isinstance(pop.get("state"), dict) else None)
            links = s.get("resourceLinks") or []
            P(f"LIVE {s.get('type')} | {(s.get('title') or '')[:60]}")
            P(f"   ours: due={o.due_date!r} value={o.value} state={o.location!r} desc={'link' if (o.scope or '').startswith('http') else 'text'}")
            P(f"   SAM : responseDeadLine={s.get('responseDeadLine')!r} archiveDate={s.get('archiveDate')!r} award={json.dumps(s.get('award'))[:80]} "
              f"city={city!r} state={state!r} zip={pop.get('zip')!r} resourceLinks={len(links)} active={s.get('active')!r} "
              f"baseType={s.get('baseType')!r} psc={s.get('classificationCode')!r}")
            pocs = s.get("pointOfContact") or []
            P(f"   contacts: {len(pocs)} " + "; ".join(f"{(p or {}).get('type')}:{'email' if (p or {}).get('email') else 'no email'}" for p in pocs))
            P(f"   placeOfPerformance keys: {sorted(pop.keys())}  officeAddress: {json.dumps(s.get('officeAddress'))[:120]}")
            if links: P(f"   first attachment link host: {re.sub(r'^(https?://[^/]+).*', r'\\1', links[0])}")
            desc = s.get("description") or ""
            if desc.startswith("http") and calls < max_calls:
                d = c.get(desc, params={"api_key": key}); calls += 1
                if d.status_code == 200:
                    body = d.json().get("description", "") if d.headers.get("content-type", "").startswith("application/json") else d.text
                    txt = re.sub(r"<[^>]+>", " ", body or ""); txt = re.sub(r"\s+", " ", txt).strip()
                    mag = re.search(r"magnitude[^.]{0,120}", txt, re.I)
                    P(f"   description retrievable: {len(txt)} chars; magnitude mention: {mag.group(0)[:120] if mag else 'none'}")
                else:
                    P(f"   description fetch: HTTP {d.status_code}")
    P(f"Live calls used: {calls}")

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
        sys.exit("[AUDIT] Preview only.")
    se = SessionLocal()
    try:
        sam, _ = db_report(se)
    finally:
        se.close()
    live_sample(sam)

if __name__ == "__main__":
    main()
