"""Staging only, read only. Audits how much of SAM.gov's open construction work ConstructBid stores and can match.

Runs in the preview pre-deploy when COVERAGE_AUDIT=1 and COPY_TARGET_IS_PREVIEW=1. Downloads the same public extract
the daily import uses, writes nothing to any database, and prints:
  [COVERAGE] summary lines (counts by trade, NAICS, PSC, state, and what the import keeps)
  [COVFIX i/n] gzip+base64 chunks of open construction notices (public SAM.gov fields only), for offline testing
Never fails the deploy.
"""
import os, sys, json, gzip, base64, hashlib, asyncio, tempfile, collections, re
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# NAICS codes a contractor in each trade would normally list (SBA/NAICS manual).
TRADE_NAICS = {"general": ["236220", "236210", "236118"], "hvac": ["238220"], "plumbing": ["238220"], "mechanical": ["238220"], "electrical": ["238210"],
               "roofing": ["238160"], "landscaping": ["561730"], "fencing": ["238990"], "paving": ["237310", "238990"], "concrete": ["238110"],
               "sitework": ["238910"], "demolition": ["238910"], "painting": ["238320"], "flooring": ["238330"], "masonry": ["238140"],
               "carpentry": ["238310", "238350"], "glazing": ["238150"], "fireprot": ["238220"], "abatement": ["562910"], "elevator": ["238290"],
               "roads": ["237310"], "water": ["237110"], "marine": ["237990"], "dam": ["237990"]}
EXTRA_NAICS = {"561730", "562910", "562211", "562998", "561790", "561210", "811310", "541330"}

def is_construction(n):
    na = n.get("naics") or ""; psc = (n.get("psc_code") or "").upper()
    return na.startswith("23") or na in EXTRA_NAICS or psc[:1] in ("Y", "Z") or psc in ("S208", "S207", "S222")

def history_stats():
    """How much stored history the market coverage checker can use: construction notices by posting week, full record vs pruned stub."""
    from app.database import SessionLocal, PublicNotice
    from app import sync as SYNC
    se = SessionLocal(); P = lambda *a: print("[COVSTAT]", *a, flush=True)
    try:
        first = se.query(PublicNotice.first_seen_at).order_by(PublicNotice.first_seen_at).first()
        P("public_notices total", se.query(PublicNotice).count(), "first stored", first[0] if first else None)
        frm = (date.today() - timedelta(days=126)).isoformat()
        wk = collections.defaultdict(collections.Counter)
        for nid, na, posted, act, d, has_desc in se.query(PublicNotice.notice_id, PublicNotice.naics, PublicNotice.posted_date, PublicNotice.active,
                                                         PublicNotice.data, PublicNotice.description_text.isnot(None)).filter(PublicNotice.posted_date >= frm).yield_per(2000):
            d = d or {}; full = "agency" in d
            if full and not (SYNC.construction_scope(na, d.get("psc_code")) or SYNC.trade_titled(d)): continue
            if not full and not (na or "").startswith("23"): continue
            w = (date.fromisoformat(posted[:10]) - date.fromisoformat(frm)).days // 7
            wk[w]["full" if full else "stub"] += 1; wk[w]["inactive"] += act == "No"; wk[w]["desc"] += bool(has_desc)
        for w in sorted(wk): P("week", (date.fromisoformat(frm) + timedelta(days=7 * w)).isoformat(), dict(wk[w]))
    finally: se.close()

def coverage_report():
    """Runs the market coverage check on staging's real data for the 22 benchmark profiles."""
    from app.database import SessionLocal
    from app import coverage as COV, trades as TR
    se = SessionLocal(); P = lambda *a: print("[COVRPT]", *a, flush=True)
    try:
        import time; t = time.time(); procs, meta = COV.get_pool(se, force=True); P("pool", json.dumps(meta), f"{time.time()-t:.1f}s")
        prof = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cov_profiles.json")))
        for pid, cd in prof.items():
            inp = {"trades": [k for k in TR.company_trades(cd) if k in COV.TRADE_NAICS], "services": ", ".join(cd.get("services") or []),
                   "states": [r for r in cd.get("regions") or [] if len(r) == 2], "nationwide": any(len(r) > 2 for r in cd.get("regions") or []),
                   "certifications": cd.get("certifications") or [], "bonding_capacity": cd.get("bonding_capacity")}
            t = time.time(); r = COV.assess(procs, meta, inp)
            if pid in ("p01", "p20", "p09"): P("FULL", pid, json.dumps(r, default=str))
            P(pid, cd["name"][:45], f"{time.time()-t:.1f}s", json.dumps({"w": r.get("windows"), "rate": r.get("rate"), "open": r.get("open_now"), "v": (r.get("verdict") or {}).get("level"),
                  "ex": [(e["status"], e["fit"], e["title"][:60], e["place"]) for e in r.get("examples", [])]}))
    finally: se.close()

def segment_grid():
    """Measured federal supply by trade and state for the launch states: notices in the last 90 days and open now."""
    from app.database import SessionLocal
    from app import coverage as COV
    se = SessionLocal(); P = lambda *a: print("[SEGMENTS]", *a, flush=True)
    try:
        procs, meta = COV.get_pool(se, force=True)
        trades = ["general", "renovation", "hvac", "plumbing", "electrical", "roofing", "paving", "concrete", "sitework", "painting", "fireprot", "abatement", "landscaping"]
        for st in ["VA", "MD", "DC", "TX", "CA", "FL", "NC"]:
            row = []
            for t in trades:
                r = COV.assess(procs, meta, {"trades": [t], "services": "", "states": [st], "nationwide": False, "certifications": [], "bonding_capacity": None})
                w = ((r.get("windows") or {}).get("90") or {}); on = (r.get("open_now") or {})
                row.append(f"{t}={w.get('relevant', 'n/a')}/{on.get('total')}")
            P(st, "(relevant in last 90 days / open now)", " ".join(row))
    finally: se.close()

def _run(fname, tag):
    try:
        import importlib.util as U
        sp = U.spec_from_file_location(fname[:-3], os.path.join(os.path.dirname(os.path.abspath(__file__)), fname)); m = U.module_from_spec(sp); sp.loader.exec_module(m); m.main()
    except Exception as e: print(f"[{tag}] failed", type(e).__name__, str(e)[:200])

def _run2(fname, tag, fn):
    try:
        import importlib.util as U
        sp = U.spec_from_file_location(fname[:-3] + "_2", os.path.join(os.path.dirname(os.path.abspath(__file__)), fname)); m = U.module_from_spec(sp); sp.loader.exec_module(m); getattr(m, fn)()
    except Exception as e: print(f"[{tag}] failed", type(e).__name__, str(e)[:200])

def main():
    if os.environ.get("STRIPE_TEST") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("stripe_testmode.py", "STRIPETEST")
    if os.environ.get("STATE_PROBE") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("state_probe.py", "STATEPROBE")
    if os.environ.get("WALK_PROBE") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("walkthrough_probe.py", "WALK")
    if os.environ.get("AI_COST_REPORT") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("ai_cost_report.py", "AICOST")
    if os.environ.get("PREVIEW_DEMO") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("preview_setup.py", "PREVIEW")
    if os.environ.get("FOUNDER_DEMO") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("founder_demo.py", "FOUNDER")
    if os.environ.get("SMOKE") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("smoke_check.py", "SMOKE")
    if os.environ.get("INTAKE_DEMO") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("intake_demo.py", "INTAKE")
    if os.environ.get("COLLECTION_AUDIT") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("collection_audit.py", "COLLECT"); _run2("collection_audit.py", "COLLECT", "file_vs_stored")
    if os.environ.get("STAGING_WALK") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("staging_walk.py", "SWALK")
    if os.environ.get("STAGING_ACCEPT") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("accept_walk.py", "ACCEPT")
    if os.environ.get("DC_VOLUME") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("dc_volume.py", "DCVOL")   # open data (CC BY), counts only, stores nothing
    if os.environ.get("SUPPLY_DETAIL") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("supply_detail.py", "DETAIL")   # counts only, stores nothing
    if os.environ.get("SUPPLY_FULL") in ("1", "2") and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("supply_full.py", "FULL")   # counts only, stores nothing
    if os.environ.get("DC_PROFILE") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("dc_profile.py", "DCPROF")   # open data (CC BY 4.0), read only, stores nothing
    if os.environ.get("DC_RUN") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("dc_run.py", "DCRUN")   # DC open data into staging's own table; no account changed
    if os.environ.get("SUPPLY_RECHECK") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("supply_recheck.py", "RECHECK")   # aggregate only, stores nothing
    if os.environ.get("HOLDOUT_QUARANTINE") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("staging_quarantine.py", "QUAR")   # staging rows only, moved not deleted
    if os.environ.get("RELEASE_WATCH") and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("release_watch.py", "RELWATCH")   # production read only, plus the internal test company
    if os.environ.get("LIVE_CHECKS") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("live_checks.py", "LIVE")
    if os.environ.get("SAM_KEY_CHECK") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("sam_key_check.py", "SAMKEY")   # never prints a key
    if os.environ.get("REAL_DOCS") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("real_docs.py", "REALDOC")
    if os.environ.get("D2_VERIFY") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("d2_verify.py", "D2V")   # production read only, counts only
    if os.environ.get("SUPPLY_PROBE") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("supply_probe.py", "SUPPLY")
    if os.environ.get("BENCH_EXPORT") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1":
        # Benchmark holdout export (benchmark/RUNBOOK.md): read-only selection from the source database's notice copy.
        try:
            import subprocess
            subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "bench_export.py"), os.environ["BENCH_FROM"], os.environ["BENCH_TO"], "-"], timeout=900)
        except Exception as e: print("[BENCHFIX] failed", type(e).__name__, str(e)[:200])
    if os.environ.get("D2_PROBE") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("d2_probe.py", "D2PROBE")   # D2 sizing, isolated scratch schema on staging
    if os.environ.get("BENCH_ORIGIN") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1": _run("bench_origin.py", "BENCHORIGIN")   # D3 supplemental input, report time only
    if os.environ.get("HIST_BACKFILL") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1":
        try:
            import importlib.util as U
            sp = U.spec_from_file_location("hb", os.path.join(os.path.dirname(os.path.abspath(__file__)), "history_backfill.py")); m = U.module_from_spec(sp); sp.loader.exec_module(m); m.main()
        except Exception as e: print("[HISTBF] failed", type(e).__name__, str(e)[:200])
    if os.environ.get("COV_REPORT") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1":
        try: coverage_report()
        except Exception as e: print("[COVRPT] failed", type(e).__name__, str(e)[:300])
    if os.environ.get("COV_SEGMENTS") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1":
        try: segment_grid()
        except Exception as e: print("[SEGMENTS] failed", type(e).__name__, str(e)[:300])
    if os.environ.get("COV_STATS") == "1" and os.environ.get("COPY_TARGET_IS_PREVIEW") == "1":
        try: history_stats()
        except Exception as e: print("[COVSTAT] failed", type(e).__name__, str(e)[:200])
    if os.environ.get("COVERAGE_AUDIT") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1":
        print("[COVERAGE] skipped"); return
    from app import sync as SYNC, ingest as ING, trades as TR
    from app.database import SessionLocal
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
    ok, attempts, info = asyncio.run(SYNC.download_extract(tmp.name))
    if not ok: print(f"[COVERAGE] download failed: {info}"); return
    se = SessionLocal()
    try: stored_codes = SYNC.all_company_naics(se)      # what production's daily import keeps (a copy of production's companies)
    finally: se.close()
    today = date.today().isoformat()
    f, rd, mapping, missing = SYNC._mapped_rows(tmp.name)
    tot = collections.Counter(); by_trade = collections.Counter(); trade_cov = collections.Counter(); trade_std = collections.Counter()
    naics_c = collections.Counter(); psc_c = collections.Counter(); state_c = collections.Counter(); miss_naics = collections.Counter()
    trade_naics = collections.defaultdict(collections.Counter); fl_land = []; out = []
    hist = []; hist_from = (date.today() - timedelta(days=120)).isoformat()
    with f:
        for raw in rd:
            r = {mapping[k]: v for k, v in raw.items() if k in mapping and mapping[k]}
            n = SYNC.row_to_notice(r)
            if not n: continue
            tot["rows"] += 1
            # Historical benchmark export (staging only): every construction notice posted in the last 120 days, open or not
            if os.environ.get("HIST_EXPORT") == "1" and (n.get("sam_posted_date") or "")[:10] >= hist_from and ING.stage_key(n.get("sam_type"), n.get("title")) != "award" and is_construction(n):
                hist.append({k: n.get(k) for k in ("sam_notice_id", "title", "agency", "naics", "psc_code", "set_aside", "due_date", "sam_type", "pop_city", "pop_state",
                                                   "pop_zip", "pop_country", "value", "sam_posted_date", "sam_sol_number", "sam_active")} | {"desc": " ".join((n.get("_description_full") or "").split())[:700]})
            if (n.get("sam_active") or "").lower() == "no": continue
            sk = ING.stage_key(n.get("sam_type"), n.get("title"))
            if sk == "award": continue
            if n.get("due_date") and n["due_date"] < today: continue
            tot["open"] += 1
            if not is_construction(n): continue
            tot["construction"] += 1
            desc = (n.get("_description_full") or "")[:3000]
            primary, also, src = TR.notice_scope(n, desc)
            na = n.get("naics") or ""
            stored = SYNC._naics_match(na, stored_codes)
            tot["stored"] += stored
            naics_c[na] += 1; psc_c[(n.get("psc_code") or "?")[:1]] += 1; state_c[n.get("pop_state") or n.get("pop_country") or "?"] += 1
            if not stored: miss_naics[na] += 1
            for t in primary or {"unknown"}:
                by_trade[t] += 1; trade_cov[t] += stored; trade_naics[t][na] += 1
                if na in TRADE_NAICS.get(t, []): trade_std[t] += 1
            if "landscaping" in primary and (n.get("pop_state") or "") in ("FL", "GA", "AL"):
                fl_land.append({"title": n["title"][:80], "naics": na, "state": n.get("pop_state"), "due": n.get("due_date"), "sa": n.get("set_aside"), "stored": stored})
            out.append({k: n.get(k) for k in ("sam_notice_id", "title", "agency", "naics", "psc_code", "set_aside", "due_date", "response_deadline_raw", "sam_type",
                        "pop_city", "pop_state", "pop_zip", "pop_country", "value", "sam_posted_date", "sam_sol_number")} | {"desc": desc[:1500], "stored": stored})
    os.unlink(tmp.name)
    P = lambda *a: print("[COVERAGE]", *a, flush=True)
    P(f"file rows {tot['rows']}, open non-award notices {tot['open']}, open construction-related {tot['construction']}, kept by today's import filter {tot['stored']}")
    P(f"import keeps NAICS codes: {sorted(stored_codes)}")
    P("by PSC group:", dict(psc_c.most_common()))
    P("top NAICS:", naics_c.most_common(40))
    P("top NAICS not kept:", miss_naics.most_common(30))
    for t, c in by_trade.most_common():
        P(f"trade {t}: {c} open notices whose main work is this; kept {trade_cov[t]}; under the trade's usual NAICS {trade_std[t]}; NAICS used: {trade_naics[t].most_common(6)}")
    P("by state (top 25):", state_c.most_common(25))
    P(f"landscaping in FL/GA/AL: {len(fl_land)}")
    for x in fl_land[:40]: P("  FL/GA/AL landscaping:", json.dumps(x))
    blob = base64.b64encode(gzip.compress(json.dumps(out).encode())).decode()
    size = 60000; parts = [blob[i:i + size] for i in range(0, len(blob), size)]
    for i, p in enumerate(parts): print(f"[COVFIX {i + 1}/{len(parts)}] {p}", flush=True)
    print(f"[COVFIX-SHA] {hashlib.sha256(blob.encode()).hexdigest()} notices={len(out)}", flush=True)
    if hist:
        import time
        hb = base64.b64encode(gzip.compress(json.dumps(hist).encode(), 9)).decode(); hp = [hb[i:i + 40000] for i in range(0, len(hb), 40000)]
        for i, p in enumerate(hp): print(f"[HISTFIX {i + 1}/{len(hp)}] {p}", flush=True); time.sleep(1.5)   # paced, so the log service keeps every line
        print(f"[HISTFIX-SHA] {hashlib.sha256(hb.encode()).hexdigest()} notices={len(hist)}", flush=True)

if __name__ == "__main__":
    try: main()
    except Exception as e: print(f"[COVERAGE] failed: {type(e).__name__}: {str(e)[:200]}")
