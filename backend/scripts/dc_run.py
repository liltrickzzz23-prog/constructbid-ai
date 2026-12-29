"""Staging only (DC_RUN=1, DC_SOURCE=1). Loads DC's open data into staging's local_notices through the real importer, runs it a second time to show
nothing repeats, then measures volume and what it would add for made-up companies. No account is changed. Prints [DCRUN] lines."""
import os, sys, json, collections, statistics
from datetime import date, datetime, timedelta
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
P = lambda *a: print("[DCRUN]", *a, flush=True)
def main():
    if os.environ.get("DC_RUN") != "1" or os.environ.get("DC_SOURCE") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    os.environ["DC_COMPANIES"] = "none"
    from app import dcsource as DC, buckets as B; from app.database import SessionLocal, LocalNotice, Opportunity, init_db; import supply_full as SF
    init_db(); se = SessionLocal()
    try:
        n0 = se.query(Opportunity).count(); rows = DC.read(); P("rows read", len(rows)); recs = DC.fold(rows); P("solicitations", len(recs), "| rows folded away", len(rows) - len(recs))
        P("first run", json.dumps(DC.run(se, "staging"))); P("second run", json.dumps(DC.run(se, "staging"))); P("opportunities added to any account", se.query(Opportunity).count() - n0)
        al = [n.data for n in se.query(LocalNotice).filter(LocalNotice.source == DC.SOURCE).all()]; w = [r for r in al if r["work"]]; op = [r for r in w if DC.is_open(r)]; P("construction or repair", len(w), "of", len(al), "| open now", len(op), "of", sum(DC.is_open(r) for r in al))
        mo = collections.Counter((r["opened"] or "none")[:7] for r in w); full = [v for k, v in sorted(mo.items()) if "2025-12" <= k <= "2026-11"]; P("construction by month opened", json.dumps(dict(sorted(mo.items())))); P("last 12 full months: per month", round(sum(full) / 12, 1))
        miss = collections.Counter(m for r in w for m in r["missing"]); P("missing in construction records, percent", json.dumps({k: round(100 * v / len(w)) for k, v in miss.most_common()})); P("market", json.dumps(collections.Counter(r["market"] or "not stated" for r in w))); P("method", json.dumps(collections.Counter(r["method"] or "not stated" for r in w).most_common(8)))
        t = collections.Counter(" ".join(r["title"].lower().split()) + r["due_date"] for r in w); P("same title and due date under different numbers", sum(v - 1 for v in t.values() if v > 1))
        lead = [(date.fromisoformat(r["due_date"]) - date.fromisoformat(r["opened"])).days for r in w if r["due_date"] and r["opened"] and r["due_date"] >= r["opened"]]; P("days from opening to due, median", statistics.median(lead) if lead else None)
        rec = [r for r in w if "2025-12" <= (r["opened"] or "")[:7] <= "2026-11"]
        for rg in ("Washington DC", "Northern Virginia", "Maryland"):
            for tr in SF.TRADES:
                cd = SF.company(rg, tr); h = [r for r in rec if DC.fits(r, cd)]; o = [r for r in op if DC.fits(r, cd)]; P("COMPANY", rg, "|", tr, "|", json.dumps({"per_month": round(len(h) / 12, 1), "open_to_all_per_month": round(sum(r["market"] == "open" for r in h) / 12, 1), "open_now": len(o)}))
        for r in sorted(w, key=lambda r: r["opened"] or "", reverse=True)[:60]: P("LIST", r["number"], "|", r["title"][:90], "|", (r["lines"] or [{}])[0].get("text", "")[:50], "|", r["market"] or "-", "|", r["status"], r["due_date"])
        P("status", json.dumps(DC.status(se)))
    finally: se.close()
if __name__ == "__main__": main()
