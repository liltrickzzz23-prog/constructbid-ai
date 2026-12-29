"""How many DC government solicitations are posted, and how many are construction (Dec 29 assignment, Phase 6).
Staging only (DC_VOLUME=1). Reads DC's open dataset "Solicitations from PASS" (Creative Commons Attribution) through its
public API. Stores nothing. Counts each solicitation number once. Prints [DCVOL] lines."""
import os, re, collections, httpx
from datetime import datetime, timezone
P = lambda *a: print("[DCVOL]", *a, flush=True)
U = "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Government_Operations/MapServer/19/query"
CON = re.compile(r"\b(construct\w*|renovat\w*|roof\w*|hvac|plumb\w*|electrical (?:work|contract|install)\w*|demolition|paving|asphalt|concrete|masonry|boiler|chiller|elevator|abatement|general contract\w*|repair of|building repair)\b", re.I)

def main():
    if os.environ.get("DC_VOLUME") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    with httpx.Client(timeout=60) as c:
        info = c.get(U[:-6], params={"f": "json"}).json(); F = {f["name"]: f["type"] for f in info.get("fields", [])}; P("fields", F, "| page size", info.get("maxRecordCount"))
        dates = [k for k, t in F.items() if t.endswith("Date")]; sol = next((k for k in F if re.search(r"SOLIC.*(NUM|NO|ID)|^SOLICITATION", k, re.I)), None); oid = next(k for k, t in F.items() if t.endswith("OID")); P("date fields", dates, "| number field", sol)
        by = {}; n = 0; day = dates[0] if dates else None
        for d in dates:
            if re.search("ISSUE|OPEN|POST|ADVERT", d, re.I): day = d; break
        off = 0
        while off < 60000:
            r = c.get(U, params={"where": f"{day} >= DATE '2025-01-01'" if day else "1=1", "outFields": "*", "returnGeometry": "false", "orderByFields": oid, "f": "json", "resultOffset": off, "resultRecordCount": 1000}).json()
            fs = r.get("features") or []
            if r.get("error"): P("error", str(r["error"])[:200]); break
            for f in fs:
                a = f["attributes"]; n += 1; k = str(a.get(sol) or a.get(oid)); e = by.setdefault(k, {"t": set(), "d": a.get(day), "st": a})
                e["t"].add(" ".join(str(v) for kk, v in a.items() if isinstance(v, str)))
            if len(fs) < 1000 and not r.get("exceededTransferLimit"): break
            off += len(fs) or 1000
        mon = lambda ms: datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m") if isinstance(ms, (int, float)) else str(ms)[:7]
        al = collections.Counter(mon(e["d"]) for e in by.values()); co = collections.Counter(mon(e["d"]) for e in by.values() if any(CON.search(t) for t in e["t"]))
        P("rows", n, "| distinct solicitations", len(by), "| date used", day); P("by month", dict(sorted(al.items()))); P("construction words by month", dict(sorted(co.items())))
        for e in [e for e in by.values() if any(CON.search(t) for t in e["t"])][-4:]: P("example", {k: str(v)[:80] for k, v in e["st"].items() if v not in (None, "")})

if __name__ == "__main__":
    try: main()
    except Exception as e: P("failed", type(e).__name__, str(e)[:200])
