"""Staging only, read-only: what AI has actually cost, from the recorded usage in the staging copy of production
(taken Dec 21). Prints [AICOST] lines; writes nothing and calls no AI. The projections are worked out from these
numbers in ENGINEERING_PROGRESS.md and the review doc."""
import os, sys, collections, json
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def P(*a): print("[AICOST]", *a, flush=True)

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": P("not staging"); return
    from app.database import SessionLocal, AIUsage, NoticeAnalysis, CompanyAnalysis, PublicNotice, Company
    from app import intel as INTEL
    se = SessionLocal()
    try:
        rows = se.query(AIUsage).all()
        real = [r for r in rows if not (r.kind or "").startswith("reserved:")]
        P("budget cap", INTEL.MONTHLY_BUDGET, "| usage rows", len(rows), "| reserved rows", len(rows) - len(real))
        P("prices per million tokens (input, output) by tier", json.dumps(INTEL.PRICES))
        tot = collections.defaultdict(lambda: [0, 0.0, 0, 0])
        for r in real:
            t = tot[r.kind or "?"]; t[0] += 1; t[1] += r.cost_usd or 0; t[2] += r.input_tokens or 0; t[3] += r.output_tokens or 0
        for k, (n, c, i, o) in sorted(tot.items(), key=lambda x: -x[1][1]):
            P("kind", k, "| calls", n, "| cost", round(c, 4), "| avg", round(c / n, 5) if n else 0, "| avg in", round(i / n) if n else 0, "| avg out", round(o / n) if n else 0)
        bym = collections.defaultdict(float)
        for r in real: bym[(r.created_at or datetime.utcnow()).strftime("%Y-%m")] += r.cost_usd or 0
        P("by month", {k: round(v, 3) for k, v in sorted(bym.items())})
        bymod = collections.defaultdict(lambda: [0, 0.0])
        for r in real: bymod[r.model or "?"][0] += 1; bymod[r.model or "?"][1] += r.cost_usd or 0
        P("by model", {k: [n, round(c, 3)] for k, (n, c) in bymod.items()})
        last30 = datetime.utcnow() - timedelta(days=30)
        r30 = [r for r in real if r.created_at and r.created_at >= last30]
        P("last 30 days: cost", round(sum(r.cost_usd or 0 for r in r30), 3), "| calls", len(r30),
          "| shared (no company)", round(sum(r.cost_usd or 0 for r in r30 if not r.company_id), 3),
          "| company-specific", round(sum(r.cost_usd or 0 for r in r30 if r.company_id), 3))
        perco = collections.defaultdict(float)
        for r in r30:
            if r.company_id: perco[r.company_id] += r.cost_usd or 0
        vals = sorted(perco.values())
        P("company-specific cost per company, last 30 days: companies", len(vals), "| median", round(vals[len(vals)//2], 4) if vals else 0, "| max", round(vals[-1], 4) if vals else 0)
        na = se.query(NoticeAnalysis).all()
        ok = [a for a in na if a.status in ("done", "partial")]
        P("notice analyses", len(na), "| done or partial", len(ok), "| avg cost", round(sum(a.cost_usd or 0 for a in ok) / len(ok), 5) if ok else 0,
          "| with documents read", sum(1 for a in ok if ((a.data or {}).get("documents") or [])))
        ca = se.query(CompanyAnalysis).all()
        P("company analyses", len(ca), "| avg cost", round(sum(getattr(a, "cost_usd", 0) or 0 for a in ca) / len(ca), 5) if ca else 0)
        days = collections.Counter((p.posted_date or "")[:10] for p in se.query(PublicNotice.posted_date).all() if p.posted_date)
        recent = sorted(d for d in days if d >= (datetime.utcnow() - timedelta(days=45)).strftime("%Y-%m-%d"))
        if recent:
            nums = [days[d] for d in recent]
            P("public notices stored per posting day, last 45 days: days", len(recent), "| mean", round(sum(nums) / len(nums), 1), "| max", max(nums))
        P("companies", se.query(Company).count())
    finally:
        se.close()

if __name__ == "__main__":
    try: main()
    except Exception as e:
        import traceback; P("ERROR", type(e).__name__, str(e)[:300]); traceback.print_exc()
