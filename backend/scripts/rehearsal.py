"""Staging only: release rehearsal of the exact prod-sync-recovery code on a fresh copy of production data.

Prints [REH] lines. Changes only the preview database. Customer notifications and digests are captured, never sent.
Two admin alert emails are sent on purpose (subject starts with [STAGING]): one failure, one recovery.
"""
import os, sys, asyncio, json, re, resource, time
from collections import Counter, defaultdict
from datetime import datetime, date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
    print("[REH] refusing: not the preview environment"); sys.exit(0)
if os.environ.get("REHEARSAL", "1") != "1":
    print("[REH] skipped"); sys.exit(0)

if os.environ.get("REHEARSAL_EMAIL", "1") != "1": os.environ.pop("ADMIN_ALERT_EMAIL", None)   # rerun without emailing
from sqlalchemy import text
from app.database import init_db, SessionLocal, engine, Company, Opportunity, PublicNotice, SyncRun, AdminAlert, CompanySync, CompanyAccess
from app import sync as SYNC, geo as GEO, access as ACCESS
import app.main as m

def out(*a): print("[REH]", *a, flush=True)
def rss(): return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
CANDIDATES = {"co-47174cf3": "SandsEnterprise LLC", "co-5ee82118": "TRINITY EQUIPMENT INC", "co-f462e76e": "KMC SOLUTIONS, LLC", "co-e2654562": "AMS Networks"}

def snapshot(se):
    rows = {o.id: (o.status, o.notes, o.outcome, o.outcome_value, o.value, o.due_date, o.source, o.company_id, o.sam_notice_id, o.sam_sol_number, o.scope, o.title, o.agency) for o in se.query(Opportunity).all()}
    comps = {c.id: (c.plan_status, str(c.trial_ends_at), c.stripe_customer_id, c.stripe_subscription_id) for c in se.query(Company).all()}
    return rows, comps

def flagged_inactive(se, opps):
    info = m.notice_info(se, [o.sam_notice_id for o in opps if o.source == "sam.gov"]); cov = SYNC.covered_naics(se); n = 0; live_looking = 0
    for o in opps:
        if o.source != "sam.gov": continue
        ni = info.get(o.sam_notice_id)
        inactive = (not ni["active"]) if ni else bool(o.sam_notice_id and (cov is None or (cov and SYNC._naics_match(o.naics or "", cov))))
        if inactive:
            n += 1
            if o.due_date and o.due_date >= date.today().isoformat(): live_looking += 1
    return n, live_looking

async def main():
    init_db(); se = SessionLocal()
    sent, digests = [], []
    async def cap_notif(cd, nfy): sent.append((cd.get("id"), len(nfy)))
    async def cap_digest(cd, items, label): digests.append((cd.get("id"), len(items), label))
    m.send_notif = cap_notif; m.send_opportunity_digest = cap_digest
    m.background_jobs_enabled = lambda: True          # exercise the code paths that would email; they are captured above

    rows0, comps0 = snapshot(se)
    out(f"baseline companies={len(comps0)} opportunities={len(rows0)} with_notes={sum(1 for r in rows0.values() if r[1])} not_new={sum(1 for r in rows0.values() if r[0] not in (None, '', 'new'))} manual={sum(1 for r in rows0.values() if r[6] != 'sam.gov')}")
    for c in se.query(Company).all(): out(f"   access {c.id[:11]} {(c.name or '').strip()[:28]!r}: {ACCESS.access_state(c, se)['reason']}")

    # 1. A real failure first (bad file name): [STAGING] alert email expected
    good = SYNC.EXTRACT_URL
    SYNC.EXTRACT_URL = good.replace("ContractOpportunitiesFullCSV.csv", "DOES_NOT_EXIST.csv")
    r = await SYNC.run_extract_sync("rehearsal-failure"); se.expire_all()
    run = se.get(SyncRun, r["id"]) if r.get("id") else None
    out(f"failure_test status={r['status']} cause={run.error_kind if run else None} detail={run.error_detail if run else None!r}")
    SYNC.EXTRACT_URL = good

    # 2. Real import of today's file: recovery alert email expected
    t0 = time.time(); r = await SYNC.run_extract_sync("rehearsal")
    c = {k: v for k, v in (r.get("counts") or {}).items() if k != "naics_filter"}
    out(f"import status={r['status']} wall={time.time()-t0:.0f}s peak_rss_mb={rss()} counts={json.dumps(c)}")
    se.expire_all()
    for a in se.query(AdminAlert).order_by(AdminAlert.created_at).all(): out(f"   alert {a.kind} delivered={a.delivered} message={a.message[:120]!r}")
    if engine.dialect.name == "postgresql":
        with engine.connect() as cn:
            for t in ("public_notices", "opportunities", "sync_runs", "company_sync"):
                v = cn.execute(text(f"select pg_total_relation_size(to_regclass('{t}'))")).scalar(); out(f"   table {t} {round((v or 0)/1e6,1)} MB")
            out(f"   database {round(cn.execute(text('select pg_database_size(current_database())')).scalar()/1e6,1)} MB")

    # 3. Matching as production would run it: first match for every active account is a silent backfill
    t0 = time.time(); tot = await m.run_matching(se, trigger="rehearsal"); out(f"matching {tot} in {time.time()-t0:.0f}s notifications_captured={len(sent)}")
    for cs in se.query(CompanySync).all(): out(f"   counts {cs.company_id[:11]}: {cs.last_counts}")
    # A second pass with nothing new must change nothing and notify nobody
    F = ("due_date","title","sam_type","sam_notice_id","sam_sol_number","sam_posted_date","sam_link","poc_name","poc_email","poc_phone","location","set_aside","naics","scope")
    pre = {o.id: tuple(getattr(o, k) for k in F) for o in se.query(Opportunity).all()}
    t2 = await m.run_matching(se, trigger="rehearsal-second-pass"); se.expire_all()
    diffs = [(o.id, [F[j] for j in range(len(F)) if pre[o.id][j] != getattr(o, F[j])]) for o in se.query(Opportunity).all() if o.id in pre and pre[o.id] != tuple(getattr(o, k) for k in F)]
    out(f"second_pass_rows_changed={len(diffs)} examples={diffs[:6]}")
    out(f"second_pass {t2} notifications_captured={len(sent)} per_company={[ (cs.company_id[:11], (cs.last_counts or {}).get('updated'), (cs.last_counts or {}).get('added')) for cs in se.query(CompanySync).all() if cs.first_matched_at]}")
    # 4. Complimentary access (staging only) for the outage-credit candidates, 30 days, then their silent backfill
    for cid, label in CANDIDATES.items():
        co = se.get(Company, cid)
        if not co: out(f"   comp {cid} not found"); continue
        before = se.query(Opportunity).filter(Opportunity.company_id == cid).count()
        ca = se.get(CompanyAccess, cid) or CompanyAccess(company_id=cid)
        ca.complimentary = True; ca.note = "Outage credit (staging rehearsal)"; ca.granted_by = "rehearsal"; ca.granted_at = datetime.utcnow()
        ca.expires_at = datetime.utcnow() + timedelta(days=30); se.merge(ca); se.commit()
        await m.match_one_company(cid, "complimentary_granted"); se.expire_all()
        after = se.query(Opportunity).filter(Opportunity.company_id == cid).count()
        out(f"   comp {label}: access={ACCESS.access_state(se.get(Company, cid), se)} rows {before}->{after}")
    for co in se.query(Company).all():
        try: await m.maybe_send_digest(se, co, m.c2d(co))
        except Exception as e: out("   digest error", co.id, str(e)[:80])
    out(f"notifications_captured={sent} digests_captured={digests}")

    # 5. Customer data preserved
    rows1, comps1 = snapshot(se)
    missing = [i for i in rows0 if i not in rows1]
    changed_user = [i for i in rows0 if i in rows1 and rows0[i][:5] != rows1[i][:5]]
    due_changed = [i for i in rows0 if i in rows1 and rows0[i][5] != rows1[i][5]]
    comp_changed = [i for i in comps0 if comps0[i] != comps1.get(i)]
    url_before = [i for i in rows0 if (rows0[i][10] or "").startswith("http")]
    filled = [i for i in url_before if i in rows1 and not (rows1[i][10] or "").startswith("http")]
    out(f"descriptions: pre-outage rows with only a link={len(url_before)}, now with full text={len(filled)}")
    moved = [i for i in rows0 if i in rows1 and rows0[i][8] != rows1[i][8]]
    out(f"existing rows moved to a newer notice of the same procurement={len(moved)}")
    # Audit against the incoming SAM.gov notice record itself (looked up by the notice ID the row moved to), not the
    # row's stored fields: the stored agency is kept on update, so comparing it with itself would prove nothing.
    bad = []; nf = []; offices = Counter()
    for i in moved:
        pn = se.get(PublicNotice, rows1[i][8])
        if not pn: nf.append(i); continue
        d = pn.data or {}
        ok_office = SYNC._same_office(rows0[i][12], d.get("agency")); ok_sol = SYNC._sol_base(rows0[i][9]) == SYNC._sol_base(d.get("sam_sol_number"))
        ok_title = SYNC._titles_agree(rows0[i][11], d.get("title"))
        offices["exact_office_text" if (rows0[i][12] or "").split(".")[-1].strip().upper() == (d.get("agency") or "").split(".")[-1].strip().upper() else "office_code_match_only"] += 1
        if not (ok_office and ok_sol and ok_title): bad.append((i, ok_office, ok_sol, ok_title))
    out(f"merge_audit_vs_incoming_notice moved={len(moved)} incoming_notice_found={len(moved)-len(nf)} all_three_agree={len(moved)-len(nf)-len(bad)} violations={len(bad)} not_found={len(nf)} {dict(offices)}")
    for b_ in bad[:10]:
        i = b_[0]; d = (se.get(PublicNotice, rows1[i][8]).data or {})
        out(f"   VIOLATION office={b_[1]} number={b_[2]} title={b_[3]}: {rows0[i][12][-40:]!r} vs {(d.get('agency') or '')[-40:]!r} | {rows0[i][9]} vs {d.get('sam_sol_number')} | {rows0[i][11][:40]!r} vs {(d.get('title') or '')[:40]!r}")
    for i in [x for x in moved if x not in {b_[0] for b_ in bad}][:6]:
        d = (se.get(PublicNotice, rows1[i][8]).data or {})
        out(f"   merged: {rows0[i][12].split('.')[-1][:28]!r} == {(d.get('agency') or '').split('.')[-1][:28]!r} | {rows0[i][9]} -> {d.get('sam_sol_number')} | {rows0[i][11][:35]!r} -> {(d.get('title') or '')[:35]!r}")
    out(f"preservation deleted={len(missing)} user_fields_changed={len(changed_user)} deadlines_updated_by_amendments={len(due_changed)} company_plan_or_stripe_changed={len(comp_changed)} new_rows={len(rows1)-len(rows0)}")
    today_s = date.today().isoformat()
    into_past = [i for i in due_changed if (rows0[i][5] or "") >= today_s and rows1[i][5] and rows1[i][5] < today_s]
    out(f"deadline_corrections total={len(due_changed)} moved_into_the_past={len(into_past)}")
    for i in (into_past[:5] + [i for i in due_changed if i not in into_past][:5]): out(f"   deadline update {i}: {rows0[i][5]!r} -> {rows1[i][5]!r} ({rows1[i][8]})")

    # 6. Per company: duplicates, deadlines vs source, archived flags, geography
    today = date.today().isoformat()
    for co in se.query(Company).all():
        opps = se.query(Opportunity).filter(Opportunity.company_id == co.id).all()
        if not opps: continue
        cd = m.c2d(co); new = [o for o in opps if o.id not in rows0]
        sols = Counter((SYNC._agency_top(o.agency), SYNC._sol_base(o.sam_sol_number)) for o in new if o.sam_sol_number)
        dup_sol = sum(1 for k, v in sols.items() if v > 1)
        for k, v in sols.items():
            if v > 1:
                g = [o for o in new if o.sam_sol_number and (SYNC._agency_top(o.agency), SYNC._sol_base(o.sam_sol_number)) == k]
                out(f"   same number among new rows {k[1]}: " + " | ".join(f"{o.sam_sol_number} {o.agency.split('.')[-1][:24]!r} {o.title[:40]!r}" for o in g[:3]))
        ta = defaultdict(set)
        for o in opps:
            if o.source == "sam.gov": ta[((o.title or "").strip().lower(), (o.agency or "").strip().lower())].add(SYNC._sol(o.sam_sol_number))
        separate = [(k[0][:50], sorted(v)) for k, v in ta.items() if len(v) > 1]
        info = m.notice_info(se, [o.sam_notice_id for o in opps])
        checked = mism = 0; ex = []; pchecked = pmism = 0
        for o in opps:
            ni = info.get(o.sam_notice_id)
            if o.source != "sam.gov" or not ni or not (o.due_date or ni["due"]): continue
            past = bool(ni["due"]) and ni["due"] < today
            if past: pchecked += 1
            else: checked += 1
            if (ni["due"] or "") != (o.due_date or ""):
                if past: pmism += 1
                else: mism += 1
                if len(ex) < 3: ex.append((o.id, o.due_date, ni["due"], o.sam_type))
        inact, live = flagged_inactive(se, opps)
        scope = m.geo_scope(se, cd); open_new = [o for o in opps if o.status in (None, "", "new") and (not o.due_date or o.due_date >= today)]
        cls = Counter(GEO.geo_class((info.get(o.sam_notice_id) or {}).get("state") or o.location, cd, (info.get(o.sam_notice_id) or {}).get("country", "")) for o in open_new)
        shown = sum(1 for o in open_new if GEO.visible(scope, GEO.geo_class((info.get(o.sam_notice_id) or {}).get("state") or o.location, cd, (info.get(o.sam_notice_id) or {}).get("country", "")), o.status))
        out(f"company {co.id[:11]} {(co.name or '').strip()[:26]!r} access={ACCESS.access_state(co, se)['reason']} rows={len(opps)} new={len(new)} dup_solicitations={dup_sol} "
            f"same_title_separate_solicitations={len(separate)} deadlines_match={checked-mism}/{checked} past_deadlines_match={pchecked-pmism}/{pchecked} flagged_no_longer_active={inact} (future deadline {live}) "
            f"scope={scope} open_new_by_area={dict(cls)} shown_by_default={shown}/{len(open_new)}")
        for e in ex: out("   deadline differs:", e)
        for e in separate[:2]: out("   kept separately:", e)
    h = SYNC.health(se); out("health", json.dumps({k: h[k] for k in ("last_success_at", "last_attempt_status", "stale_for_admin", "stale_for_customers", "sam_file_age_hours")}))
    out(f"peak_rss_mb={rss()}")
    se.close()

asyncio.run(main())
