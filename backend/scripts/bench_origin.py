"""D3 supplemental report input (not part of the frozen benchmark). For every notice the frozen export selects for a
window, how early is its procurement known to have started, and how reliable is that?

Runs on staging only, at report time (after the window closes), when BENCH_ORIGIN=1 with BENCH_FROM/BENCH_TO, read-only
against SOURCE_DATABASE_URL. It also reads SAM.gov's public files (today's active extract and the FY2026 and FY2027
archived-opportunities files), the same public files production imports. Nothing is written to any database.
Output: [BENCHORIGIN i/n] gzip+base64 chunks of {"window", "sources_checked", "notices": {id: {...}}}, then a summary.

Per notice: group_key (frozen ingest.group_key), earliest posted date of any notice of the same procurement found in
production's copy (any date, including stripped rows, which keep sam_sol_number and the posted_date column), in the
active file and in the archived files, and amendment markers in the notice itself. supplement.py turns this into:
  pre_window   an earlier notice of the same procurement was found (posted before the window)
  in_window    none found in any source checked, the notice carries no amendment marker and has a solicitation number
  undetermined anything else (no solicitation number, or an amendment marker with no earlier notice found)
An absence in incomplete sources is never treated as proof (D3)."""
import os, sys, json, re, gzip, base64, hashlib, asyncio, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..")); sys.path.insert(0, HERE)
AMEND = re.compile(r"\bamend(ment)?s?\b|\bmod(ification)?\s*(no\.?|#)?\s*0*\d", re.I)


def P(*a): print("[BENCHORIGIN]", *a, flush=True)


def main():
    if os.environ.get("BENCH_ORIGIN") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    lo, hi = os.environ["BENCH_FROM"], os.environ["BENCH_TO"]
    url = os.environ.get("SOURCE_DATABASE_URL") or ""
    from sqlalchemy import create_engine, text
    from app import ingest as ING, sync as SYNC
    import bench_export as BE
    eng = create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"} if url.startswith("postgres") else {})
    with eng.connect() as c:
        rows = [(r[0], r[1], r[2], r[3] if isinstance(r[3], dict) else json.loads(r[3] or "{}"), r[4]) for r in c.execute(text(
            "SELECT notice_id, posted_date, source, data, description_text FROM public_notices WHERE posted_date >= :lo AND posted_date <= :hi"), {"lo": lo, "hi": hi + "T23:59:59"})]
        sel, _ = BE.select(rows, lo, hi)
        gk = {n["sam_notice_id"]: ING.group_key({"sam_sol_number": n.get("sam_sol_number"), "agency": n.get("agency"), "sam_notice_id": n["sam_notice_id"]}) for n in sel}
        want = set(gk.values())
        earliest_prod = {}
        for g, p in c.execute(text("SELECT group_key, min(posted_date) FROM public_notices WHERE posted_date < :lo GROUP BY group_key"), {"lo": lo}):
            if g in want: earliest_prod[g] = (p or "")[:10]
        # stripped rows keep sam_sol_number: their group key may differ from the stored column, so recompute
        for nid, p, d in c.execute(text("SELECT notice_id, posted_date, data FROM public_notices WHERE posted_date < :lo AND description_text IS NULL"), {"lo": lo}):
            d = d if isinstance(d, dict) else json.loads(d or "{}")
            g = ING.group_key({"sam_sol_number": d.get("sam_sol_number"), "agency": d.get("agency"), "sam_notice_id": nid})
            if g in want: earliest_prod[g] = min(earliest_prod.get(g, "9999"), (p or "")[:10])
    sols = {ING.sol_base(n.get("sam_sol_number")): gk[n["sam_notice_id"]] for n in sel if ING.sol_base(n.get("sam_sol_number"))}
    earliest_files, checked = {}, []

    def scan(path, label):
        f, rd, mapping, missing = SYNC._mapped_rows(path)
        with f:
            for raw in rd:
                try: n = SYNC.row_to_notice({mapping[k]: v for k, v in raw.items() if k in mapping and mapping[k]})
                except Exception: continue
                if not n: continue
                s = ING.sol_base(n.get("sam_sol_number")); p = (n.get("sam_posted_date") or "")[:10]
                if s in sols and p and p < lo: earliest_files[sols[s]] = min(earliest_files.get(sols[s], "9999"), p)
        checked.append(label)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv"); tmp.close()
    ok, _, _ = asyncio.run(SYNC.download_extract(tmp.name))
    if ok: scan(tmp.name, "active_extract")
    try:
        from app import archive as ARCH
        for fy in ("FY2026", "FY2027"):
            if isinstance(asyncio.run(ARCH.download(f"{fy}_archived_opportunities.csv", tmp.name)), int): scan(tmp.name, f"{fy}_archive")
    except Exception as e: P("archive download failed", type(e).__name__)
    os.unlink(tmp.name)
    out = {}
    for n in sel:
        nid = n["sam_notice_id"]; g = gk[nid]
        e = min([x for x in (earliest_prod.get(g), earliest_files.get(g)) if x] or ["9999"])
        marker = bool(AMEND.search(n.get("title") or "") or AMEND.search((n.get("desc") or "")[:700]) or "amend" in (n.get("sam_type") or "").lower())
        has_sol = bool((n.get("sam_sol_number") or "").strip())
        origin = "pre_window" if e < lo else ("in_window" if has_sol and not marker else "undetermined")
        out[nid] = {"group_key": g, "earliest_known_before_window": None if e == "9999" else e, "in_production": earliest_prod.get(g), "in_public_files": earliest_files.get(g),
                    "amendment_marker": marker, "has_solicitation_number": has_sol, "origin": origin}
    payload = {"window": [lo, hi], "sources_checked": ["production_copy"] + checked, "notices": out}
    blob = base64.b64encode(gzip.compress(json.dumps(payload).encode(), 9)).decode()
    for i in range(0, len(blob), 40000):
        print(f"[BENCHORIGIN {i // 40000 + 1}/{(len(blob) + 39999) // 40000}] {blob[i:i + 40000]}", flush=True)
    import collections
    P("SHA", hashlib.sha256(blob.encode()).hexdigest(), "notices", len(out), json.dumps(collections.Counter(v["origin"] for v in out.values())), "sources", checked)


if __name__ == "__main__":
    main()
