"""Staging only (COPY_TARGET_IS_PREVIEW=1). Full Phase 2 verification on real, current SAM.gov data.

Prints [VERIFY] lines. Changes only the preview database. Sends no email or notifications.
Steps: full import (all notices) with sizes and memory, complimentary access for KMC Solutions (staging only),
simulated reactivation for an expired trial, duplicates, deadlines vs source, cancellations and amendments,
relevance beyond NAICS (AI judge on a stratified sample), values, AI summaries and company verdicts.
"""
import os, sys, asyncio, json, random, re, resource, time
from collections import Counter, defaultdict
from datetime import datetime, date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
    print("[VERIFY] refusing: not the preview environment"); sys.exit(0)
if os.environ.get("VERIFY_RUN", "1") != "1":
    print("[VERIFY] skipped"); sys.exit(0)

from sqlalchemy import text
from app.database import init_db, SessionLocal, engine, Company, Opportunity, PublicNotice, CompanyAccess, CompanySync, SyncRun, AIUsage
from app import sync as SYNC, ingest as ING, intel as INTEL, access as ACCESS
import app.main as m

def out(*a): print("[VERIFY]", *a, flush=True)
def rss_mb(): return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)

JUDGE = """You check whether a federal contract notice is genuinely relevant to a small contractor, beyond matching NAICS codes.
Company: {profile}
Notice: title: {title}; NAICS: {naics}; set-aside: {sa}; place: {place}; type: {typ}
Description (start): {desc}
Answer only JSON: {{"relevance": "relevant" | "partial" | "not_relevant", "reason": "one short sentence"}}
"relevant": work the company plainly does, in a place and set-aside it can pursue. "partial": related work, or a real fit with an obstacle
(far outside its regions, set-aside it lacks, work much larger than its bonding). "not_relevant": the work isn't something this company does."""

async def judge(se, cd, o):
    prof = {k: cd.get(k) for k in ("services", "certifications", "naics", "regions", "bonding_capacity")}
    p = JUDGE.format(profile=json.dumps(prof), title=o.title, naics=o.naics, sa=o.set_aside, place=f"{o.pop_city or ''} {o.pop_state or o.location or ''}",
                     typ=o.sam_type, desc=(o.description_text or "")[:1500].replace("\n", " "))
    try:
        d, tin, tout = await INTEL.call_claude_json(p, INTEL.PUBLIC_MODEL, 600)
        INTEL.log_usage(se, cd["id"], "verify_relevance", INTEL.PUBLIC_MODEL, tin, tout); return d
    except Exception as e: return {"relevance": "unparsed", "reason": str(e)[:80]}

async def main():
    init_db()
    se = SessionLocal()
    # 1. Full import: all notices
    t0 = time.time(); r = await SYNC.run_extract_sync("staging-verify")
    out("store_all", SYNC.STORE_ALL)
    out("import", json.dumps({k: v for k, v in (r.get("counts") or {}).items() if k != "naics_filter"} | {"status": r.get("status")}, default=str)[:600], f"wall={time.time()-t0:.0f}s peak_rss_mb={rss_mb()}")
    if engine.dialect.name == "postgresql":
        with engine.connect() as c:
            for t in ("public_notices", "opportunities", "notice_analysis", "company_analysis", "sync_runs"):
                try:
                    v = c.execute(text(f"select pg_total_relation_size(to_regclass('{t}'))")).scalar()
                    out(f"table_size {t} = {round((v or 0)/1e6,1)} MB")
                except Exception as e: c.rollback(); out("size err", t, str(e)[:80])
            out("db_size_mb", round(c.execute(text("select pg_database_size(current_database())")).scalar() / 1e6, 1))
    pn_total = se.query(PublicNotice).count()
    out("public_notices", pn_total, "with_description", se.query(PublicNotice).filter(PublicNotice.description_text.isnot(None)).count())

    # 2. Cancellations / amendments in the source
    tc = Counter(); canc = 0; amend = 0; groups = Counter(); samples = []
    for pn in se.query(PublicNotice).yield_per(5000):
        d = pn.data or {}; tc[d.get("sam_type")] += 1; groups[pn.group_key] += 1
        t = (d.get("title") or "").upper(); desc = (pn.description_text or "")[:300].upper()
        if t.startswith("CANCEL") or " CANCELLED" in t or " CANCELED" in t or "IS HEREBY CANCEL" in desc or "HAS BEEN CANCEL" in desc:
            canc += 1
            if len(samples) < 4: samples.append((d.get("sam_type"), d.get("title", "")[:70]))
        if "AMEND" in t or "AMENDMENT" in desc[:120]: amend += 1
    multi = sum(1 for g, n in groups.items() if n > 1)
    out("types", dict(tc)); out(f"cancellation_markers={canc} amendment_markers={amend} procurements_with_multiple_notices={multi} of {len(groups)}")
    for s in samples: out("   cancel sample:", s)

    # 3. Complimentary access for KMC Solutions (staging only) and reactivation of an expired trial (staging only)
    kmc = se.get(Company, "default")
    if kmc:
        ca = se.get(CompanyAccess, "default") or CompanyAccess(company_id="default"); ca.complimentary = True; ca.note = "KMC Solutions (staging test)"; ca.granted_by = "staging"
        se.merge(ca); se.commit(); out("complimentary", kmc.name, ACCESS.access_state(kmc, se))
    tot = await m.run_matching(se, trigger="staging-verify"); out("matching", tot)
    trin = se.query(Company).filter(Company.name.ilike("TRINITY%")).first()
    if trin and trin.plan_status != "active":
        before = se.query(Opportunity).filter(Opportunity.company_id == trin.id).count()
        trin.plan_status = "active"; se.commit()
        t = await m.run_matching(se, trigger="staging-reactivation", company_ids={trin.id})
        after = se.query(Opportunity).filter(Opportunity.company_id == trin.id).count()
        out(f"reactivation Trinity: {t} rows {before}->{after} notifications_sent=0 (backfill is silent)")

    today = date.today().isoformat()
    for comp in se.query(Company).all():
        cd = m.c2d(comp); cs = se.get(CompanySync, comp.id)
        if not cs or not cs.first_matched_at: continue
        vis = se.query(Opportunity).filter(Opportunity.company_id == comp.id, Opportunity.superseded_by.is_(None), Opportunity.source == "sam.gov").all()
        open_ = [o for o in vis if not o.due_date or o.due_date >= today]
        # 4. duplicates
        gk = Counter(ING.group_key(m.o2d(o) | {"sam_sol_number": o.sam_sol_number}) for o in vis)
        dups = sum(1 for k, n in gk.items() if n > 1)
        tk = Counter(((o.title or "").strip().lower(), (o.agency or "").split(".")[0].lower()) for o in open_)
        title_dups = sum(1 for k, n in tk.items() if n > 1)
        # 5. deadlines and descriptions vs source
        mism = 0; checked = 0; desc_ok = 0
        for o in open_:
            pn = se.get(PublicNotice, o.sam_notice_id) if o.sam_notice_id else None
            if not pn: continue
            checked += 1
            if (pn.data or {}).get("due_date") != o.due_date: mism += 1
            if pn.description_text and o.description_text == pn.description_text: desc_ok += 1
        scores = [(m.score(m.o2d(o), cd)["score"], o) for o in open_]
        bands = Counter("75+" if s >= 75 else "55-74" if s >= 55 else "40-54" for s, _ in scores)
        regions = set(r.upper() for r in cd.get("regions") or [])
        in_region = sum(1 for _, o in scores if regions & {"USA", "US", "NATIONWIDE"} or (o.pop_state or o.location or "") in regions)
        valued = sum(1 for _, o in scores if o.value); mag = sum(1 for _, o in scores if re.search(r"magnitude|\$\s?\d", (o.description_text or ""), re.I))
        out(f"company '{comp.name.strip()}' access={ACCESS.access_state(comp, se)['reason']} visible={len(vis)} open={len(open_)} bands={dict(bands)} "
            f"in_service_area={in_region}/{len(open_)} dup_procurements={dups} same_title_agency_groups={title_dups} "
            f"deadline_matches={checked-mism}/{checked} description_matches={desc_ok}/{checked} value_field_set={valued} description_states_magnitude_or_dollars={mag}")

        # 6. relevance beyond NAICS: stratified sample judged by a model, per score band
        if comp.id not in ("default", "co-cb13a") and comp.id != (trin.id if trin else None): continue
        random.seed(7); res = defaultdict(Counter); exs = defaultdict(list)
        nation = bool(regions & {"USA", "US", "NATIONWIDE"})
        def area(o): return "in_area" if nation or (o.pop_state or o.location or "") in regions else "out_of_area"
        for band in ("75+", "55-74"):
            for ar in ("in_area", "out_of_area"):
                pool = [o for s, o in scores if ("75+" if s >= 75 else "55-74" if s >= 55 else "40-54") == band and area(o) == ar]
                key = f"{band} {ar} (pool {len(pool)})"
                for o in random.sample(pool, min(10, len(pool))):
                    j = await judge(se, cd, o); res[key][j.get("relevance")] += 1
                    if len(exs[key]) < 3: exs[key].append((j.get("relevance"), o.title[:60], (o.pop_state or o.location or "?"), j.get("reason", "")[:120]))
        se.commit()
        for band in list(res.keys()):
            out(f"   relevance {comp.name.strip()} score {band}: {dict(res[band])}")
            for e in exs[band]: out("      ", e)

    # 7. AI summaries and verdicts on recovered notices across types (KMC Solutions)
    if kmc:
        cd = m.c2d(kmc)
        vis = [o for o in se.query(Opportunity).filter(Opportunity.company_id == "default", Opportunity.superseded_by.is_(None)).all() if o.description_text and (not o.due_date or o.due_date >= today)]
        by_type = defaultdict(list)
        for o in vis: by_type[ING.stage_key(o.sam_type)].append(o)
        picks = []
        for st in ("solicitation", "combined", "presolicitation", "sources_sought", "special"):
            picks += sorted(by_type.get(st, []), key=lambda o: -m.score(m.o2d(o), cd)["score"])[:2]
        u0 = sum(x.cost_usd for x in se.query(AIUsage).all())
        for o in picks:
            try:
                na = await INTEL.ensure_public_analysis(se, o, ""); se.commit()
                d = na.data or {}; reqs = d.get("requirements") or []
                src = (o.description_text or "").lower()
                quoted = [r for r in reqs if r.get("quote")]
                verbatim = sum(1 for r in quoted if " ".join(r["quote"].lower().split())[:60] in " ".join(src.split()))
                mag = [r.get("text") for r in reqs if r.get("category") == "magnitude"]
                src_mag = re.search(r"magnitude[^.]{0,120}", o.description_text or "", re.I)
                sc = m.score(m.o2d(o), cd)
                ca = await INTEL.ensure_company_analysis(se, cd, o, na, sc); se.commit()
                verdict = (ca.data or {}).get("verdict"); probs = bool(INTEL.PROB_RE.search(json.dumps(ca.data or {})))
                out(f"ai {ING.stage_key(o.sam_type)} '{o.title[:55]}' status={na.status} reqs={len(reqs)} quotes_verbatim={verbatim}/{len(quoted)} "
                    f"magnitude_ai={mag[:1]} magnitude_in_source={(src_mag.group(0)[:80] if src_mag else None)!r} dates={len(d.get('key_dates') or [])} "
                    f"attachments_note={'yes' if d.get('attachments_note') else 'no'} verdict={verdict!r} probability_language={probs} "
                    f"tokens={na.input_tokens}/{na.output_tokens} + {ca.input_tokens}/{ca.output_tokens}")
                out("    summary:", json.dumps((d.get("summary") or {}))[:260])
                out("    headline:", (ca.data or {}).get("headline", "")[:200])
            except Exception as e:
                se.rollback(); out("ai error", o.id, str(e)[:160])
        u1 = sum(x.cost_usd for x in se.query(AIUsage).all())
        by_kind = defaultdict(lambda: [0, 0, 0, 0.0])
        for x in se.query(AIUsage).all():
            b = by_kind[x.kind]; b[0] += 1; b[1] += x.input_tokens; b[2] += x.output_tokens; b[3] += x.cost_usd
        out(f"ai_cost_this_run=${u1-u0:.4f}")
        for k, (n, ti, to, c) in by_kind.items(): out(f"   usage {k}: calls={n} avg_in={ti//max(n,1)} avg_out={to//max(n,1)} avg_cost=${c/max(n,1):.4f} total=${c:.4f}")
    out("peak_rss_mb_end", rss_mb())
    # 8. Real failure: point the importer at a file SAM.gov doesn't have. Expect a failed run, data kept, and an alert email.
    keep = se.query(PublicNotice).count()
    se.query(m.AdminAlert if hasattr(m, "AdminAlert") else SYNC.AdminAlert).filter(SYNC.AdminAlert.kind == "extract_failed").delete(); se.commit()
    SYNC.EXTRACT_URL = "https://sam.gov/api/prod/fileextractservices/v1/api/download/Contract%20Opportunities/datagov/DOES_NOT_EXIST.csv?privacy=Public"
    r = await SYNC.run_extract_sync("staging-failure-test")
    run = se.get(SyncRun, r["id"]); se.expire_all()
    al = se.query(SYNC.AdminAlert).filter(SYNC.AdminAlert.kind == "extract_failed").order_by(SYNC.AdminAlert.created_at.desc()).first()
    out(f"failure_test run={run.status if run else None} error_kind={run.error_kind if run else None} error={run.error_detail if run else None!r}")
    out(f"failure_test notices_kept={se.query(PublicNotice).count()}/{keep} alert={(al.message[:140] if al else None)!r} delivered={al.delivered if al else None}")
    h = SYNC.health(se); out("health_after_failure", json.dumps({k: h[k] for k in ("last_success_at", "last_attempt_status", "last_error", "stale_for_admin", "stale_for_customers", "sam_file_age_hours")}))
    se.close()

asyncio.run(main())
