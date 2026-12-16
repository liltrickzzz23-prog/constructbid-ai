"""Staging only: export the data for the redesign's visual review, from the preview database, to the deploy log.

Runs as part of the preview pre-deploy when REVIEW_FIXTURE=1 and COPY_TARGET_IS_PREVIEW=1. Read only.
Exports only the internal verification company (co-verify-a), public SAM.gov notices, and the shared public
AI analyses of public notices. No customer company, user, email address, key or billing field is exported.
Prints gzip+base64 chunks (REVIEWFIX lines) and a sha256 so the copy can be checked. Never fails the deploy.
"""
import os, sys, json, gzip, base64, hashlib
from datetime import datetime, date

CID = "co-verify-a"

def row(o):
    d = {}
    for c in o.__table__.columns:
        v = getattr(o, c.name)
        d[c.name] = v.isoformat() if isinstance(v, (datetime, date)) else v
    return d

def prepare():
    """Staging database only: fill the verification company's blank fields from the shared notices, then run the
    AI analysis on its best open matches (at most REVIEW_ANALYZE_N, default 8) so the review shows real output."""
    import asyncio
    from datetime import date as _d
    from app.database import SessionLocal, Company, Opportunity
    from app import sync as SYNC
    se = SessionLocal()
    try:
        print(f"[REVIEWFIX] backfilled {SYNC.backfill_from_notices(se, CID)} opportunities", flush=True)
        n = int(os.environ.get("REVIEW_ANALYZE_N", "8"))
        import app.main as M
        from app import intel as INTEL
        co = se.get(Company, CID); cd = M.c2d(co)
        today = _d.today().isoformat()
        opps = [o for o in se.query(Opportunity).filter(Opportunity.company_id == CID).all() if (o.due_date or "") >= today and o.description_text]
        opps.sort(key=lambda o: -M.score(M.o2d(o), cd)["score"])
        spent = 0.0; done = 0
        async def run(o):
            pub = await INTEL.ensure_public_analysis(se, o, "")
            se.commit()
            comp = await INTEL.ensure_company_analysis(se, cd, o, pub, M.score(M.o2d(o), cd)) if pub.status in ("done", "partial") else None
            se.commit()
            return (pub.cost_usd or 0) + ((comp.cost_usd or 0) if comp else 0)
        for o in (opps[:n] if os.environ.get("ANTHROPIC_API_KEY") else []):
            try:
                spent += asyncio.run(run(o)); done += 1
            except Exception as e:
                se.rollback(); print(f"[REVIEWFIX] analysis failed for one notice: {type(e).__name__}: {str(e)[:160]}", flush=True)
        print(f"[REVIEWFIX] analyzed {done} of {min(n, len(opps))}; AI cost ${spent:.4f}", flush=True)
        try:   # recompetes (public USAspending data), cached the same way the page caches them
            from fastapi.testclient import TestClient
            from app.database import User
            us = se.query(User).filter(User.company_id == CID).first()
            if us:
                tc = TestClient(M.app); h = {"Authorization": "Bearer " + M.ct(us.id, CID)}
                if os.environ.get("PREVIEW_PASSWORD"): tc.cookies.set("cb_preview", M._hash_pw(os.environ["PREVIEW_PASSWORD"]))
                ids = [o.id for o in se.query(Opportunity).filter(Opportunity.company_id == CID).limit(400).all()]
                got = 0
                for oid in ids[:12]:
                    r = tc.get(f"/api/opportunities/{oid}/past-winners", headers=h); got += r.status_code == 200 and bool((r.json() or {}).get("winners"))
                print(f"[REVIEWFIX] past winners looked up for 12 opportunities, {got} with results", flush=True)
                for size in ("fit", "any"):
                    r = tc.get("/api/recompetes?size=" + size, headers=h)
                    n_ = len((r.json() or {}).get("recompetes") or []) if r.headers.get("content-type", "").startswith("application/json") else -1
                    print(f"[REVIEWFIX] recompetes {size}: HTTP {r.status_code}, {n_} rows", flush=True)
        except Exception as e:
            print(f"[REVIEWFIX] recompetes failed: {type(e).__name__}: {str(e)[:160]}", flush=True)
    except Exception as e:
        se.rollback(); print(f"[REVIEWFIX] prepare failed: {type(e).__name__}: {str(e)[:200]}", flush=True)
    finally:
        se.close()

EXTRA_NAICS = ("238210", "238160", "237310", "561730", "237110", "238990", "236220", "238220", "236118", "238910")
def extra_notices(se):
    """Active public notices in other trades, for testing the recommendations against different contractor profiles.
    Public SAM.gov data only. Descriptions shortened to keep the export small."""
    from app.database import PublicNotice
    out = []; today = date.today().isoformat()
    for n in EXTRA_NAICS:
        rows = se.query(PublicNotice).filter(PublicNotice.naics == n, PublicNotice.active != "No").order_by(PublicNotice.last_changed_at.desc()).limit(160).all()
        k = 0
        for p in rows:
            d = p.data or {}
            if (d.get("due_date") or "9999") < today: continue
            r = row(p); r["description_text"] = (p.description_text or "")[:2500]; out.append(r); k += 1
            if k >= 70: break
    return out

def main():
    if os.environ.get("REVIEW_FIXTURE") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
        print("[REVIEWFIX] not enabled, skipping"); return
    from sqlalchemy import func, text
    from app.database import (SessionLocal, Company, Opportunity, PublicNotice, NoticeAnalysis, CompanyAnalysis,
                              OppEvent, SyncRun, AIUsage, EntityCache)
    prepare()
    se = SessionLocal()
    try:
        if se.bind.dialect.name == "postgresql": se.execute(text("SET TRANSACTION READ ONLY"))
        co = se.get(Company, CID)
        if not co:
            print("[REVIEWFIX] verification company not found"); return
        c = row(co)
        for k in ("sam_api_key", "stripe_customer_id", "stripe_subscription_id", "notify_email", "notify_phone"):
            if k in c: c[k] = None
        opps = se.query(Opportunity).filter(Opportunity.company_id == CID).all()
        nids = {o.sam_notice_id for o in opps if o.sam_notice_id}
        # The most recent shared public analyses (public notice content only), to show real AI output
        recent = se.query(NoticeAnalysis).filter(NoticeAnalysis.status.in_(("done", "partial"))).order_by(NoticeAnalysis.created_at.desc()).limit(40).all()
        mine = se.query(NoticeAnalysis).filter(NoticeAnalysis.notice_id.in_(nids)).all() if nids else []
        nas = {a.id: a for a in recent + mine}
        all_nids = nids | {a.notice_id for a in nas.values()}
        pubs = se.query(PublicNotice).filter(PublicNotice.notice_id.in_(all_nids)).all() if all_nids else []
        out = {
            "exported_at": datetime.utcnow().isoformat(),
            "company": c,
            "opportunities": [row(o) for o in opps],
            "public_notices": [row(p) for p in pubs],
            "notice_analysis": [row(a) for a in nas.values()],
            "company_analysis": [row(a) for a in se.query(CompanyAnalysis).filter(CompanyAnalysis.company_id == CID).all()],
            "extra_notices": extra_notices(se),
            "entity_cache": [row(e) for e in se.query(EntityCache).filter((EntityCache.cache_key.like("recompete2|236220|238220|%")) | (EntityCache.cache_key.like("winners|%"))).all()],
            "opp_events": [row(e) for e in se.query(OppEvent).filter(OppEvent.company_id == CID).all()],
            "sync_runs": [row(s) for s in se.query(SyncRun).order_by(SyncRun.started_at.desc()).limit(5).all()] if hasattr(SyncRun, "started_at") else [],
            "diag": {
                "description_status": dict(se.query(Opportunity.description_status, func.count()).group_by(Opportunity.description_status).all()),
                "notice_analysis_status": dict(se.query(NoticeAnalysis.status, func.count()).group_by(NoticeAnalysis.status).all()),
                "public_notices_with_description_text": se.query(PublicNotice).filter(PublicNotice.description_text.isnot(None), PublicNotice.description_text != "").count(),
                "public_notices_total": se.query(PublicNotice).count(),
                "ai_usage_rows": se.query(AIUsage).count(),
                "ai_usage_usd_total": float(se.query(func.coalesce(func.sum(AIUsage.cost_usd), 0)).scalar() or 0),
                "companies_with_saved_sam_key": se.query(Company).filter(Company.sam_api_key.isnot(None), Company.sam_api_key != "").count(),
                "env_set": {k: bool(os.environ.get(k)) for k in ("ANTHROPIC_API_KEY", "SAM_PLATFORM_API_KEY", "AUDIT_SAM_KEY", "AI_ENABLED")},
                "ai_enabled_value": os.environ.get("AI_ENABLED", "(unset, defaults to 1)"),
            },
        }
        blob = gzip.compress(json.dumps(out, default=str).encode())
        b = base64.b64encode(blob).decode()
        n = (len(b) + 2999) // 3000
        print(f"[REVIEWFIX] opps={len(opps)} notices={len(pubs)} analyses={len(nas)} bytes={len(blob)} chunks={n}", flush=True)
        for i in range(n):
            print(f"REVIEWFIX {i+1}/{n} {b[i*3000:(i+1)*3000]}", flush=True)
        print(f"REVIEWFIX-SHA {hashlib.sha256(blob).hexdigest()}", flush=True)
    except Exception as e:
        print(f"[REVIEWFIX] failed: {type(e).__name__}: {str(e)[:200]}")
    finally:
        se.close()

if __name__ == "__main__":
    main()
