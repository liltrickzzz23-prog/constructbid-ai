"""Federal supply with complete notice text, the 22 profiles again, and regional contractors (Cycle 5, Phase 4). Stores nothing.

  staging: SUPPLY_FULL=1    notices with full text: old (first 700 characters) against new for all 22, then the regional grid
           SUPPLY_FULL=2    recompetes from USAspending for profiles not finished before (RECOMP_ONLY=p08,p09 ...), then the regional ones

Same rules as supply_detail.py: only notices posted Sep 22 to Dec 21, 2026, a later one is dropped on its date before its text is
read, the frozen engine is called as it is, one procurement counts once. Prints [FULL] lines."""
import os, sys, json, copy, collections, statistics, tempfile, asyncio, re, time
from datetime import date
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, ".."), HERE]
import supply_recheck as SR, supply_detail as SD
def P(*a): print("[FULL]", *a, flush=True)
D = SD.D; A0, A1, MONTHS = SD.A0, SD.A1, SD.MONTHS; T0 = time.time()
CAP = 60000

# ---- regional companies: made up, one per region and trade. Bonding is a typical size for the trade; nobody holds a set-aside
# certification unless the variation says so. Everyone says they are small, because most of these firms are.
REGIONS = {"Hampton Roads": ("23510", ["VA", "NC"], 100), "Richmond": ("23219", ["VA"], 100), "Northern Virginia": ("22030", ["VA", "MD", "DC"], 75),
           "Washington DC": ("20001", ["DC", "MD", "VA"], 50), "Maryland": ("21201", ["MD", "DC", "VA", "DE", "PA"], 75), "North Carolina": ("27601", ["NC", "VA", "SC"], 125)}
TRADES = {"Small HVAC": (["238220"], ["HVAC"], 0.75), "Mechanical": (["238220"], ["mechanical", "HVAC", "plumbing", "boiler"], 5), "Commercial roofing": (["238160"], ["roofing"], 2),
          "Electrical": (["238210"], ["electrical"], 3), "General contractor": (["236220"], ["general construction", "renovation"], 5), "Plumbing": (["238220"], ["plumbing"], 1),
          "Concrete and paving": (["238110", "237310", "238990"], ["concrete", "paving"], 3), "Environmental remediation": (["562910"], ["environmental remediation", "asbestos abatement"], 5),
          "Multi-trade": (["236220", "238220", "238210", "238160"], ["general construction", "renovation", "HVAC", "electrical", "roofing"], 10)}


def company(region, trade, **k):
    z, st, r = REGIONS[region]; na, sv, b = TRADES[trade]
    return {"name": f"{region} {trade}", "naics": list(na), "services": list(sv), "certifications": ["Small Business"], "regions": list(st), "bonding_capacity": b * 1e6, "certs_confirmed": True, "small_business": True, "business_zip": z, "max_travel_miles": r, **k}


def variations(region, trade):
    c = company(region, trade); z, st, r = REGIONS[region]
    yield "bond_500k", {**c, "bonding_capacity": 5e5}
    yield "bond_10m", {**c, "bonding_capacity": 1e7}
    for cert in ("SDVOSB", "HUBZone", "8(a)"): yield cert, {**c, "certifications": ["Small Business", cert]}
    yield "home_state_only", {**c, "regions": st[:1]}
    yield "mid_atlantic", {**c, "regions": ["VA", "MD", "DC", "NC", "DE", "PA", "WV"]}
    yield "nationwide", {**c, "regions": ["Nationwide"]}
    if trade in ("Small HVAC", "Plumbing"): yield "second_trade", {**c, "naics": ["238220", "238160"], "services": c["services"] + ["plumbing" if trade == "Small HVAC" else "HVAC", "roofing"]}
    if trade == "Commercial roofing": yield "second_trade", {**c, "naics": ["238160", "238170", "238390"], "services": ["roofing", "siding", "waterproofing", "sheet metal"]}
    if trade == "Electrical": yield "second_trade", {**c, "naics": ["238210", "561621"], "services": ["electrical", "fire alarm", "security systems", "generators"]}
    if trade == "Concrete and paving": yield "second_trade", {**c, "naics": ["238110", "237310", "238990", "238910"], "services": ["concrete", "paving", "site work", "drainage"]}
    if trade == "Environmental remediation": yield "second_trade", {**c, "naics": ["562910", "238910"], "services": ["environmental remediation", "asbestos abatement", "demolition"]}


def rows_for(procs, cd, text="full", judge=True):
    from app import recommend as REC, trades as TR, sync as SYNC, assess as AS, zipdist as ZD
    ct = {k for k, v in TR.company_trades(cd).items() if v[0] == "service"}; rows = []
    for grp in procs:
        n = grp[-1]; prim, _, src = n["_scope"]
        by_trade = n["_cons"] and src.startswith("the title") and bool(prim) and TR.title_covers(ct, prim)
        if not (SYNC._naics_match(n["naics"] or "", cd["naics"]) or by_trade): continue
        t = n["desc"] if text == "full" else n["desc"][:700]; day = n["sam_posted_date"][:10]; o = n["_opp"]; r = REC.recommend(o, cd, text=t, today=D(day)); key = r["key"]
        row = {"day": day, "key": key, "id": n["sam_notice_id"], "trade": (r.get("trade") or {}).get("score") or 0, "geo": (r.get("geo") or {}).get("class"), "len": len(n["desc"])}
        if judge and key in ("strong", "review", "blocker"):
            a = AS.assess({**o, "sam_notice_id": n["sam_notice_id"], "source": "sam.gov"}, cd, r, text=t, today=D(day))["assess"]; ch = a["checks"]
            row.update(value=(r.get("value") or {}).get("kind") not in (None, "unknown"), mag=bool(re.search(r"magnitude|estimated (?:cost|price|value|range)[^.]{0,60}\$|between \$[\d,]+", t, re.I)), bond=bool(AS.bonding_requirements(t)), visit=any(v.get("mandatory") for v in AS.site_visits(t, D(day))), distance=any(d["mandatory"] for d in AS.distance_limits(t)),
                       setaside=bool(n["set_aside"]) and n["set_aside"].lower() not in ("none", "full & open", "no set aside used"), open_q=sum(c["status"] in ("check", "unknown") for c in ch), elig=any(c["dim"] == "eligibility" and c["status"] in ("check", "blocker") for c in ch),
                       toobig=any(c["dim"] == "size" and c["status"] == "blocker" for c in ch), dims=sorted({c["dim"] for c in ch if c["status"] == "blocker"}), unsure=sorted({c["dim"] for c in ch if c["status"] in ("check", "unknown")}), size_unknown=not any(c["dim"] == "size" and c["status"] in ("ok", "blocker") for c in ch), prep=(D(n["due_date"]) - D(day)).days if n["due_date"] else None,
                       miles=ZD.miles(cd["business_zip"], ZD.norm(n["pop_zip"])) if cd.get("business_zip") and n["pop_zip"] and ZD.norm(n["pop_zip"]) else None)
        rows.append(row)
    return rows


def stats(rows, cd):
    st = [r for r in rows if r["key"] == "strong"]; rv = [r for r in rows if r["key"] == "review"]; close = [r for r in rv if r["trade"] >= 75 and r["geo"] in ("in_area", None)]; use = st + close; m = lambda n: round(n / MONTHS, 1)
    days = sorted({D(r["day"]) for r in use}); gaps = [(b - a).days for a, b in zip(days, days[1:])]; full = [(b - a).days for a, b in zip([A0] + days, days + [A1])]
    pct = lambda k: round(100 * sum(bool(r.get(k)) for r in use) / len(use)) if use else None; pr = [r["prep"] for r in use if r.get("prep") is not None]; rad = cd.get("max_travel_miles")
    worth = [r for r in use if not r.get("toobig") and (r.get("prep") is None or r["prep"] >= 10)]; near = [r for r in use if r.get("miles") is not None and rad and r["miles"] <= rad]; nozip = [r for r in use if r.get("miles") is None]
    return {"strong": len(st), "strong_mo": m(len(st)), "close_mo": m(len(close)), "less_certain_mo": m(len(rv) - len(close)), "early_mo": m(sum(r["key"] == "watch" for r in rows)), "sub_mo": m(sum(r["key"] == "sub" for r in rows)), "worth_reviewing_mo": m(len(worth)),
            "median_gap": statistics.median(gaps) if gaps else None, "longest_gap": max(full), "value_pct": pct("value"), "magnitude_in_text_pct": pct("mag"), "bond_pct": pct("bond"), "visit_pct": pct("visit"), "distance_pct": pct("distance"), "setaside_pct": pct("setaside"), "elig_open_pct": pct("elig"), "size_unknown_pct": pct("size_unknown"),
            "too_big_pct": pct("toobig"), "open_questions": round(statistics.mean(r["open_q"] for r in use), 1) if use else None, "prep_days": statistics.median(pr) if pr else None, "blocked": sum(r["key"] == "blocker" for r in rows), "within_radius": len(near) if rad else None, "no_zip": len(nozip) if rad else None, "used": len(use)}


def base(procs):
    """The 54 regional companies as they are: strong matches in each of the three months, what blocks the rest, what needs checking, distance, and subcontract leads."""
    cut = ["2026-10-22", "2026-11-22"]
    for rg in REGIONS:
        for tr in TRADES:
            cd = company(rg, tr); rows = rows_for(procs, cd); s = stats(rows, cd); st = [r for r in rows if r["key"] == "strong"]; use = [r for r in rows if r["key"] in ("strong", "review")]; rad = cd["max_travel_miles"]
            by = [sum(sum(r["day"] >= c for c in cut) == i for r in st) for i in range(3)]; near = lambda k: sum(1 for r in st if r.get("miles") is not None and r["miles"] <= rad * k)
            P("BASE", rg, "|", tr, "|", json.dumps({"strong_by_month": by, "zero_months": by.count(0), "strong_mo": s["strong_mo"], "close_mo": s["close_mo"], "worth_mo": s["worth_reviewing_mo"], "less_certain_mo": s["less_certain_mo"], "sub_mo": s["sub_mo"], "early_mo": s["early_mo"], "elig_open_pct": s["elig_open_pct"],
                "longest_gap": s["longest_gap"], "blocked": s["blocked"], "blockers": dict(collections.Counter(d for r in rows if r["key"] == "blocker" for d in r.get("dims", []))), "to_check": dict(collections.Counter(d for r in use for d in r.get("unsure", []))), "strong_near": [near(1), near(2), sum(r.get("miles") is None for r in st), len(st)]}))


def load():
    from app import sync as SYNC, archive as ARCH, trades as TR
    keep = {}
    src = open(os.path.join(HERE, "supply_recheck.py")).read()
    assert '[:700]' in src; ns = {"__file__": os.path.join(HERE, "supply_recheck.py"), "__name__": "supply_recheck_full"}; exec(compile(src.replace("[:700]", f"[:{CAP}]"), "supply_recheck_full", "exec"), ns)
    def one(name, dl, tag):
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
        try:
            got = asyncio.run(dl(tmp.name))
            if isinstance(got, str) or (isinstance(got, tuple) and not got[0]): P("file unavailable", name, str(got)[:120]); return
            P("file", name, json.dumps(dict(ns["read"](tmp.name, tag, keep))))
        finally: os.unlink(tmp.name)
    one("active", SYNC.download_extract, "active")
    for fy in ARCH.files_for(A0, A1): one(fy, lambda p, fy=fy: ARCH.download(fy, p), "archive")
    allr = [n for n in keep.values() if SR.FROM <= n["sam_posted_date"][:10] <= SR.TO]; P("notices", len(allr), "outside the window", len(keep) - len(allr), f"{time.time() - T0:.0f}s"); return allr


def prepare(notices):
    from app import trades as TR, sync as SYNC
    L = [len(n["desc"]) for n in notices]; by = lambda f: sum(map(f, L)); q = sorted(L); P("TEXT", json.dumps({"notices": len(L), "none": by(lambda x: x == 0), "under_200": by(lambda x: 0 < x < 200), "200_to_700": by(lambda x: 200 <= x <= 700), "over_700_cut_before": by(lambda x: x > 700), "hit_new_cap": by(lambda x: x >= CAP), "median": q[len(q) // 2], "p90": q[int(len(q) * .9)], "longest": q[-1],
        "points_to_attachments": sum(bool(re.search(r"see (the )?attach|attached|refer to (the )?(solicitation|attach)", n["desc"], re.I)) for n in notices)}))
    procs = SR.group(notices)
    for g in procs:
        n = g[-1]; n["_scope"] = TR.notice_scope({"title": n["title"], "naics": n["naics"]}, ""); n["_cons"] = SYNC.construction_scope(n["naics"], n["psc_code"]) or SYNC.trade_titled(n); n["_opp"] = SR.as_opp(n, D(n["sam_posted_date"]))
    P("procurements", len(procs), "months", round(MONTHS, 2)); return procs


def run(notices, limit=1050):
    procs = prepare(notices); prof = json.load(open(os.path.join(HERE, "cov_profiles.json"))); old_m, new_m = [], []
    start = os.environ.get("SUPPLY_FROM") or ""; todo = [(rg, tr) for rg in REGIONS for tr in TRADES]     # "Region|Trade": only the variations from there on
    if start: todo = todo[[f"{a}|{b}" for a, b in todo].index(start):]; prof = {}
    for pid, cd in prof.items():
        a = rows_for(procs, cd, "700"); b = rows_for(procs, cd); so, sn = stats(a, cd), stats(b, cd); old_m.append(so["strong"] / MONTHS); new_m.append(sn["strong"] / MONTHS); ka, kb = ({r["id"]: r["key"] for r in x} for x in (a, b)); mv = collections.Counter(f"{ka[i]}>{kb[i]}" for i in kb if ka.get(i) != kb[i])
        P("P22", pid, json.dumps({"name": cd["name"], "old": so, "new": sn, "moved": dict(mv)}))
    for tag, v in (("old", old_m), ("new", new_m)) if prof else (): P("MEDIAN", tag, json.dumps({"median": round(statistics.median(v), 2), "under1": sum(x < 1 for x in v), "under2": sum(x < 2 for x in v), "four_plus": sum(x >= 4 for x in v), "none": sum(x == 0 for x in v)}))
    for rg in REGIONS if prof else ():
        for tr in TRADES: cd = company(rg, tr); P("REG", rg, "|", tr, "|", json.dumps(stats(rows_for(procs, cd), cd)))
    if start: base(procs)
    for rg, tr in todo:
            if time.time() - T0 > limit: P("time limit; variations stopped at", rg, tr); return
            out = {name: (lambda s: [s["strong_mo"], s["close_mo"], s["worth_reviewing_mo"], s["longest_gap"], s["within_radius"]])(stats(rows_for(procs, c), c)) for name, c in variations(rg, tr)}; P("VAR", rg, "|", tr, "|", json.dumps(out))
    P(f"done in {time.time() - T0:.0f}s; nothing stored")


def recompetes(limit=1080):
    import httpx, app.main as M
    from app import zipdist as ZD
    want = [x for x in (os.environ.get("RECOMP_ONLY") or "").split(",") if x]; prof = {k: v for k, v in json.load(open(os.path.join(HERE, "cov_profiles.json"))).items() if k in want}
    reg = {f"{r} | {t}": company(r, t) for r in REGIONS for t in TRADES}; today = date.today(); lim = today.replace(year=today.year + 1).isoformat(); cache = {}
    async def go():
        async with httpx.AsyncClient(timeout=40) as c:
            for pid, cd in [*prof.items(), *reg.items()]:
                if time.time() - T0 > limit: P("time limit; recompetes stopped before", pid); return
                st = None if "Nationwide" in cd["regions"] else cd["regions"]; seen = {}; whole = True; err = None
                for lo, hi in M.recompete_bands(0, cd["bonding_capacity"]):
                    k = (tuple(cd["naics"]), lo, hi, tuple(st or ()))
                    if k not in cache: cache[k] = await M._fetch_band(c, cd["naics"], today, lo, hi, st)
                    b = cache[k]; whole &= b["complete"]; err = err or b["error"]
                    for x in b["rows"]:
                        if today.isoformat() <= str(x.get("End Date") or "")[:10] <= lim: seen[x.get("generated_internal_id")] = x
                lab = collections.Counter()
                for x in seen.values():
                    t = M.recurrence_label({"description": x.get("Description") or "", "award_type": x.get("Contract Award Type") or ""}, 0)[0]; lab["recurring" if t.startswith("Recurring") else "multiple-order" if t.startswith("Multiple") else "one-time" if t.startswith("One-time") else "unclear"] += 1
                P("RECOMPETE", pid, json.dumps({"ending_in_12_months": len(seen), "kinds": dict(lab), "complete": whole, "error": err}))
    asyncio.run(go()); P(f"recompetes done in {time.time() - T0:.0f}s")


def main():
    if len(sys.argv) > 1:                      # local rehearsal on a development export; counts mean nothing
        return run([{**n, "src": "active", "agency": n.get("agency") or "", "desc": n.get("desc") or ""} for n in json.load(open(sys.argv[1]))])
    m = os.environ.get("SUPPLY_FULL")
    if m not in ("1", "2") or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    try: run(load()) if m == "1" else recompetes()
    except Exception as e: import traceback; P("failed", type(e).__name__, str(e)[:300]); print(traceback.format_exc()[-1500:], flush=True)


if __name__ == "__main__": main()
