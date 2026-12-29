"""Federal supply by contractor profile (Dec 29 assignment, Phase 6). Stores nothing.

  staging:  SUPPLY_DETAIL=1 (SAM.gov public active and archived files, as scripts/supply_recheck.py reads them, plus USAspending)
  local:    python scripts/supply_detail.py /path/to/notices.json   (development only: active notices, so counts are low)

Only notices posted Sep 22 to Dec 21, 2026. Anything dated Dec 22 or later is dropped on its date before it is read. The
frozen engine is called exactly as it is; what changes between scenarios is the profile, never a rule. One procurement
counts once: amendments and repeat notices are grouped first, and each procurement has one outcome. Prints [DETAIL] lines."""
import os, sys, json, copy, collections, statistics, tempfile, asyncio
from datetime import date
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, ".."), HERE]
import supply_recheck as SR
def P(*a): print("[DETAIL]", *a, flush=True)
D = lambda s: date.fromisoformat(s[:10])
A0, A1 = D(SR.FROM), D(SR.TO); MONTHS = ((A1 - A0).days + 1) / 30.4
# Work a company in this trade often also does. Applied only as a "what if they really do this" test.
SECOND = {"p03": (["238990", "238910"], ["fencing", "drainage", "hardscape"]), "p06": (["561621", "238220"], ["security systems", "access control", "data cabling"]), "p07": (["238170", "238390"], ["siding", "waterproofing", "sheet metal"]),
          "p09": (["238310", "236220"], ["drywall", "ceilings", "interior renovation"]), "p14": (["561621"], ["security systems", "access control", "data cabling"]), "p16": (["238170", "238390"], ["siding", "waterproofing", "sheet metal"]),
          "p17": (["238910", "238110"], ["site work", "concrete", "bollards"]), "p18": (["561621"], ["security systems", "backflow testing", "plumbing"]), "p19": (["236220"], ["boiler", "mechanical renovation", "building renovation"]),
          "p21": (["238910"], ["site work", "drainage", "curb and gutter"]), "p11": (["236220"], ["interior renovation", "site clearing"]), "p15": (["238910", "237990"], ["grading", "culvert", "site work"])}


def profile_rows(procs, cd):
    from app import recommend as REC, trades as TR, sync as SYNC, assess as AS
    ct = {k for k, v in TR.company_trades(cd).items() if v[0] == "service"}; rows = []
    for grp in procs:
        n = grp[-1]; prim, _, src = TR.notice_scope({"title": n["title"], "naics": n["naics"]}, "")
        by_trade = (SYNC.construction_scope(n["naics"], n["psc_code"]) or SYNC.trade_titled(n)) and src.startswith("the title") and bool(prim) and TR.title_covers(ct, prim)
        if not (SYNC._naics_match(n["naics"] or "", cd["naics"]) or by_trade): continue
        day = n["sam_posted_date"][:10]; o = SR.as_opp(n, D(day)); r = REC.recommend(o, cd, text=n["desc"], today=D(day)); key = r["key"]
        row = {"day": day, "key": key, "id": n["sam_notice_id"], "trade": (r.get("trade") or {}).get("score") or 0, "geo": (r.get("geo") or {}).get("class"), "value": (r.get("value") or {}).get("kind") not in (None, "unknown"), "first": grp[0]["sam_posted_date"][:10], "early": any("sources sought" in (g["sam_type"] or "").lower() or "presol" in (g["sam_type"] or "").lower() for g in grp)}
        if key in ("strong", "review", "blocker"):
            a = AS.assess({**o, "sam_notice_id": n["sam_notice_id"], "source": "sam.gov"}, cd, r, text=n["desc"], today=D(day))["assess"]; row["unconfirmed"] = a["brief"]["qualify"]["state"] == "unconfirmed" or a["eligibility"] == "unconfirmed"; row["blocked"] = a["eligibility"] == "blocked" or key == "blocker"
        rows.append(row)
    return rows


def stats(rows):
    st = [r for r in rows if r["key"] == "strong"]; rv = [r for r in rows if r["key"] == "review"]; close = [r for r in rv if r["trade"] >= 75 and r["geo"] in ("in_area", None)]
    rel = sorted({D(r["day"]) for r in st + close}); gaps = [(b - a).days for a, b in zip(rel, rel[1:])]; full = [(b - a).days for a, b in zip([A0] + rel, rel + [A1])]
    seen = st + rv + [r for r in rows if r["key"] == "blocker"]; pct = lambda k: round(100 * sum(1 for r in seen if r.get(k)) / len(seen)) if seen else None
    why = collections.Counter({"outside": "outside the service area", "weak": "not mainly this trade, or a purchase or non-local early notice", "ineligible": "set-aside they don't hold", "closed": "already closed", "noloc": "no place of work given", "sub": "main work is another trade (subcontract lead)", "blocker": "bonding, site visit or certification blocker"}.get(r["key"]) for r in rows if r["key"] not in ("strong", "review", "watch"))
    return {"strong": len(st), "strong_mo": round(len(st) / MONTHS, 1), "more_close_mo": round(len(close) / MONTHS, 1), "less_certain_mo": round((len(rv) - len(close)) / MONTHS, 1), "early_mo": round(sum(r["key"] == "watch" for r in rows) / MONTHS, 1),
            "sub_mo": round(sum(r["key"] == "sub" for r in rows) / MONTHS, 1), "median_gap": statistics.median(gaps) if gaps else None, "longest_gap": max(full), "value_pct": pct("value"), "confirm_pct": pct("unconfirmed"), "blocked_pct": pct("blocked"), "considered": len(rows), "why": why.most_common(3)}


def scenarios(pid, cd):
    from app import geo as GEO
    out = {"base": cd}
    if "Nationwide" not in cd["regions"]:
        nb = sorted({a for s in cd["regions"] for a in GEO.STATE_ADJ.get(s, [])} - set(cd["regions"]))
        if nb: out["neighbors"] = {**cd, "regions": cd["regions"] + nb}
        out["nationwide"] = {**cd, "regions": ["Nationwide"]}
    if pid in SECOND: out["second_trade"] = {**cd, "naics": cd["naics"] + SECOND[pid][0], "services": cd["services"] + SECOND[pid][1]}
    c = sorted(set(cd.get("certifications") or []) | {"Small Business"}); out["complete"] = {**cd, "certifications": c, "certs_confirmed": True, "small_business": True}
    b = copy.deepcopy(cd); b.update(services=[], certifications=[], bonding_capacity=0, certs_confirmed=False); out["sparse"] = b
    if "neighbors" in out and pid in SECOND: out["both"] = {**out["second_trade"], "regions": out["neighbors"]["regions"]}
    return out


def recompetes(profiles):
    import httpx, app.main as M
    today = date.today(); lim = today.replace(year=today.year + 1).isoformat()
    async def go():
        async with httpx.AsyncClient(timeout=40) as c:
            for pid, cd in profiles.items():
                st = None if "Nationwide" in cd["regions"] else cd["regions"]; seen = {}; whole = True; err = None
                for lo, hi in M.recompete_bands(0, cd["bonding_capacity"]):
                    b = await M._fetch_band(c, cd["naics"], today, lo, hi, st); whole &= b["complete"]; err = err or b["error"]
                    for x in b["rows"]:
                        if today.isoformat() <= str(x.get("End Date") or "")[:10] <= lim: seen[x.get("generated_internal_id")] = x
                lab = collections.Counter()
                for x in seen.values():
                    t = M.recurrence_label({"description": x.get("Description") or "", "award_type": x.get("Contract Award Type") or ""}, 0)[0]
                    lab["recurring service" if t.startswith("Recurring") else "multiple-order contract" if t.startswith("Multiple") else "one-time project" if t.startswith("One-time") else "unclear"] += 1
                P("RECOMPETE", pid, json.dumps({"ending_in_12_months": len(seen), "kinds": dict(lab), "complete": whole, "error": err}))
    asyncio.run(go())


def run(notices, tag):
    bad = [n for n in notices if not (SR.FROM <= n["sam_posted_date"][:10] <= SR.TO)]
    notices = [n for n in notices if SR.FROM <= n["sam_posted_date"][:10] <= SR.TO]; P("notices used", len(notices), "outside the window, not read", len(bad))
    from app import sync as SYNC
    procs = SR.group(notices); P("procurements", len(procs), "months", round(MONTHS, 2)); prof = json.load(open(os.path.join(HERE, "cov_profiles.json"))); med = collections.defaultdict(list); usable = collections.defaultdict(list)
    allstrong = set()
    for pid, cd in prof.items():
        for name, c in scenarios(pid, cd).items():
            rows = profile_rows(procs, c); s = stats(rows); med[name].append((pid, s["strong"] / MONTHS)); usable[name].append((pid, s["strong_mo"] + s["more_close_mo"]))
            if name == "base": allstrong |= {r["id"] for r in rows if r["key"] == "strong"}; P("BASE", pid, json.dumps({"name": cd["name"], **s}))
            else: P("SCEN", pid, name, json.dumps({k: s[k] for k in ("strong_mo", "more_close_mo", "less_certain_mo", "early_mo", "longest_gap", "confirm_pct", "considered")}))
    base = dict(med["base"])
    for name, v in med.items():
        ids = [p for p, _ in v]; P("SUMMARY", name, json.dumps({"profiles": len(v), "median_strong_mo": round(statistics.median(x for _, x in v), 2), "same_profiles_base_median": round(statistics.median(base[p] for p in ids), 2), "under_one": sum(x < 1 for _, x in v), "under_two": sum(x < 2 for _, x in v), "four_or_more": sum(x >= 4 for _, x in v), "median_strong_plus_close": round(statistics.median(x for _, x in usable[name]), 2)}))
    P("distinct procurements that were strong for at least one of the 22 profiles", len(allstrong))
    small = collections.Counter()
    from app import assess as AS
    for g in procs: small[AS.scope_of({**SR.as_opp(g[-1], D(g[-1]["sam_posted_date"])), "psc_code": g[-1].get("psc_code")})["kind"]] += 1
    P("KINDS", json.dumps(small.most_common()))


def main():
    if len(sys.argv) > 1:
        return run([{**n, "src": "active", "agency": n.get("agency") or ""} for n in json.load(open(sys.argv[1]))], "local")
    if os.environ.get("SUPPLY_DETAIL") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    from app import sync as SYNC, archive as ARCH
    keep = {}
    def one(name, dl, src):
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
        try:
            got = asyncio.run(dl(tmp.name))
            if isinstance(got, str) or (isinstance(got, tuple) and not got[0]): P("file unavailable", name, got); return
            P("file", name, json.dumps(dict(SR.read(tmp.name, src, keep))))
        finally: os.unlink(tmp.name)
    one("active", SYNC.download_extract, "active")
    for fy in ARCH.files_for(A0, A1): one(fy, lambda p, fy=fy: ARCH.download(fy, p), "archive")
    run(list(keep.values()), "staging")
    try: recompetes(json.load(open(os.path.join(HERE, "cov_profiles.json"))))
    except Exception as e: P("recompetes unavailable", type(e).__name__, str(e)[:160])
    P("done; nothing stored")


if __name__ == "__main__": main()
