"""Staging only. Read-only investigations for the release plan. Prints [INV] lines.
1. Deadline mismatches between stored opportunities and the source notice.
2. AI quotes that are not verbatim in their source.
3. Deadline formats and timezones in the SAM.gov file.
4. Resend: domains and recent email delivery status (recipients masked).
5. DNS records for constructbidai.com.
6. Production accounts (read-only): plan, trial, users (emails masked), activity.
7. Alert de-duplication (no email sent).
"""
import os, sys, asyncio, json, re, difflib
from collections import Counter
from datetime import datetime, date
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
    print("[INV] refusing: not the preview environment"); sys.exit(0)
if os.environ.get("INVESTIGATE", "1") != "1":
    print("[INV] skipped"); sys.exit(0)
import httpx
from app.database import SessionLocal, Opportunity, PublicNotice, Company, NoticeAnalysis, AdminAlert
from app import sync as SYNC, ingest as ING
import app.main as m

def out(*a): print("[INV]", *a, flush=True)
def mask(e):
    if not e or "@" not in e: return e
    u, d = e.split("@", 1); return (u[:2] + "***@" + d)
def norm(s): return " ".join(re.sub(r"[‘’]", "'", re.sub(r"[“”]", '"', str(s or ""))).lower().split())

async def main():
    se = SessionLocal(); today = date.today().isoformat()
    # 1. deadline mismatches
    n = 0
    for o in se.query(Opportunity).filter(Opportunity.source == "sam.gov", Opportunity.superseded_by.is_(None)).all():
        if o.due_date and o.due_date < today: continue
        pn = se.get(PublicNotice, o.sam_notice_id) if o.sam_notice_id else None
        if not pn or (pn.data or {}).get("due_date") == o.due_date: continue
        n += 1
        if n > 12: continue
        d = pn.data or {}
        out(f"deadline_mismatch company={o.company_id[:8]} opp={o.id} title={o.title[:60]!r}")
        out(f"   stored: due={o.due_date} raw={o.response_deadline_raw!r} type={o.sam_type!r} posted={o.sam_posted_date!r} notice={o.sam_notice_id} sol={o.sam_sol_number!r} last_changed={o.last_changed_at}")
        out(f"   source: due={d.get('due_date')} raw={d.get('response_deadline_raw')!r} type={d.get('sam_type')!r} posted={d.get('sam_posted_date')!r} active={pn.active} changed={pn.last_changed_at}")
        for v in (o.versions or [])[-4:]:
            out(f"   version: {json.dumps({k: v.get(k) for k in ('sam_notice_id','sam_type','due_date','response_deadline_raw','sam_posted_date','source')}, default=str)}")
        sibs = se.query(PublicNotice).filter(PublicNotice.group_key == pn.group_key).all()
        for s in sibs: out(f"   same procurement in file: {s.notice_id[:12]} posted={(s.data or {}).get('sam_posted_date')} due={(s.data or {}).get('due_date')} type={(s.data or {}).get('sam_type')}")
    out(f"deadline_mismatches_total={n}")

    # 2. AI quotes not verbatim
    bad = 0; total = 0
    for na in se.query(NoticeAnalysis).all():
        o = se.query(Opportunity).filter(Opportunity.sam_notice_id == na.notice_id).first()
        src = norm(o.description_text if o else "")
        for r in (na.data or {}).get("requirements") or []:
            q = r.get("quote")
            if not q: continue
            total += 1
            if norm(q) in src: continue
            bad += 1
            words = norm(q).split(); best = ""
            sm = difflib.SequenceMatcher(None, src, norm(q), autojunk=False); mt = sm.find_longest_match(0, len(src), 0, len(norm(q)))
            start = max(0, mt.a - 40); best = src[start:start + len(norm(q)) + 80]
            out(f"quote_not_verbatim notice={na.notice_id[:12]} source={r.get('source')!r} category={r.get('category')!r}")
            out(f"   quote:   {q[:300]!r}")
            out(f"   nearest: {best[:300]!r}")
    out(f"quotes_checked={total} not_verbatim={bad}")

    # 3. deadline formats
    fmts = Counter(); tz = Counter(); notime = 0; samples = []
    for pn in se.query(PublicNotice).limit(20000).all():
        raw = (pn.data or {}).get("response_deadline_raw") or ""
        if not raw: fmts["empty"] += 1; continue
        f = re.sub(r"\d", "9", raw); fmts[f] += 1
        mo = re.search(r"([+-]\d\d:?\d\d|Z)$", raw); tz[mo.group(1) if mo else "none"] += 1
        if "T" not in raw: notime += 1
        if len(samples) < 3 and raw not in samples: samples.append(raw)
    out("deadline_formats", dict(fmts.most_common(6))); out("deadline_timezones", dict(tz.most_common(8))); out("no_time", notime, "samples", samples)

    # 4. Resend
    key = os.environ.get("ALERT_RESEND_API_KEY") or os.environ.get("RESEND_API_KEY")
    if key:
        async with httpx.AsyncClient(timeout=30) as c:
            h = {"Authorization": f"Bearer {key}"}
            r = await c.get("https://api.resend.com/domains", headers=h)
            out("resend_domains", r.status_code, SYNC.redact(r.text[:600]))
            emails = []; after = None
            for _ in range(10):
                url = "https://api.resend.com/emails?limit=100" + (f"&after={after}" if after else "")
                r = await c.get(url, headers=h)
                if r.status_code != 200: out("resend_emails_status", r.status_code, SYNC.redact(r.text[:300])); break
                j = r.json(); batch = j.get("data") or []; emails += batch
                if not j.get("has_more") or not batch: break
                after = batch[-1].get("id")
            if emails:
                ev = Counter(e.get("last_event") for e in emails); fr = Counter(e.get("from") for e in emails)
                to_dom = Counter((e.get("to") or [""])[0].split("@")[-1] for e in emails)
                subj = Counter(re.sub(r"\d+", "#", (e.get("subject") or ""))[:50] for e in emails)
                dates = sorted(e.get("created_at", "") for e in emails)
                out(f"resend_emails count={len(emails)} first={dates[0][:19]} last={dates[-1][:19]}")
                out("resend_last_event", dict(ev)); out("resend_from", dict(fr)); out("resend_to_domains", dict(to_dom.most_common(12)))
                out("resend_subjects", dict(subj.most_common(12)))
                for e in emails[:40]:
                    out(f"   {e.get('created_at','')[:16]} to={mask((e.get('to') or [''])[0])} event={e.get('last_event')} subject={(e.get('subject') or '')[:60]!r}")
    # 5. DNS
    async with httpx.AsyncClient(timeout=20) as c:
        for name, t in (("constructbidai.com", "NS"), ("constructbidai.com", "MX"), ("constructbidai.com", "TXT"), ("_dmarc.constructbidai.com", "TXT"),
                        ("resend._domainkey.constructbidai.com", "TXT"), ("send.constructbidai.com", "MX"), ("constructbidai.com", "A")):
            try:
                r = await c.get("https://dns.google/resolve", params={"name": name, "type": t})
                out(f"dns {t} {name}:", [a.get("data") for a in (r.json().get("Answer") or [])])
            except Exception as e: out("dns err", name, t, str(e)[:80])

    # 6. Production accounts (read-only)
    from sqlalchemy import create_engine, MetaData, Table, select, func
    url = os.environ.get("SOURCE_DATABASE_URL", "")
    url = url.replace("postgres://", "postgresql+psycopg://", 1) if url.startswith("postgres://") else url.replace("postgresql://", "postgresql+psycopg://", 1)
    eng = create_engine(url); md = MetaData()
    comps = Table("companies", md, autoload_with=eng); users = Table("users", md, autoload_with=eng); opps = Table("opportunities", md, autoload_with=eng)
    ucols = [c.name for c in users.columns]
    with eng.connect() as cn:
        for c in cn.execute(select(comps)).mappings().all():
            us = cn.execute(select(users).where(users.c.company_id == c["id"])).mappings().all()
            nopp = cn.execute(select(func.count()).select_from(opps).where(opps.c.company_id == c["id"])).scalar()
            touched = cn.execute(select(func.count()).select_from(opps).where(opps.c.company_id == c["id"], opps.c.status.notin_(["new", "", None]))).scalar()
            last_login = max([u.get("last_login") for u in us if u.get("last_login")] or [None]) if "last_login" in ucols else "n/a"
            out(f"account {c['id']} name={(c.get('name') or '').strip()!r} plan={c.get('plan_status')} trial_ends={c.get('trial_ends_at')} stripe_customer={'yes' if c.get('stripe_customer_id') else 'no'} "
                f"stripe_sub={'yes' if c.get('stripe_subscription_id') else 'no'} naics={len(c.get('naics') or [])} services={len(c.get('services') or [])} opps={nopp} worked_on={touched} "
                f"users={[mask(u.get('email')) for u in us]} user_created={[str(u.get('created_at'))[:10] for u in us]} last_login={last_login}")
        out("user_columns", ucols)

    # 7. alert de-duplication, without email
    os.environ.pop("ADMIN_ALERT_EMAIL", None)
    se.query(AdminAlert).filter(AdminAlert.kind == "dedupe_probe").delete(); se.commit()
    a1 = await SYNC.alert(se, "dedupe_probe", "probe 1"); a2 = await SYNC.alert(se, "dedupe_probe", "probe 2")
    out(f"dedupe_probe first_recorded={a1} second_recorded={a2} rows={se.query(AdminAlert).filter(AdminAlert.kind == 'dedupe_probe').count()}")
    alerts = se.query(AdminAlert).filter(AdminAlert.kind == "extract_failed").order_by(AdminAlert.created_at).all()
    out("extract_failed_alerts_now", [(str(a.created_at)[:19], a.delivered) for a in alerts])
    se.close()

asyncio.run(main())
