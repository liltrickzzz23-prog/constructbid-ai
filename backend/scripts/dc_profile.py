"""What DC's open dataset "Solicitations from PASS" really holds, field by field (Cycle 5, Phase 5). Staging only (DC_PROFILE=1), read only,
stores nothing. CC BY 4.0, Office of Contracting and Procurement. Prints [DCPROF] lines."""
import os, re, json, collections, httpx
from datetime import datetime, timezone
P = lambda *a: print("[DCPROF]", *a, flush=True)
U = "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Government_Operations/MapServer/19"
def main():
    if os.environ.get("DC_PROFILE") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    with httpx.Client(timeout=60, headers={"user-agent": "ConstructBid AI (public open data, contact via constructbidai.com)"}) as c:
        i = c.get(U, params={"f": "json"}).json(); P("layer", json.dumps({k: i.get(k) for k in ("name", "maxRecordCount", "copyrightText", "editingInfo", "capabilities", "supportedQueryFormats")})[:900]); P("description", re.sub("<[^>]+>", " ", i.get("description") or "")[:900])
        P("fields", json.dumps({f["name"]: [f["type"][13:], f.get("alias"), f.get("length")] for f in i["fields"]}))
        rows = []; off = 0; oid = next(f["name"] for f in i["fields"] if f["type"].endswith("OID"))
        while off < 80000:
            r = c.get(U + "/query", params={"where": "OPENDATE >= DATE '2025-01-01' OR OPENDATE IS NULL", "outFields": "*", "returnGeometry": "false", "orderByFields": oid, "f": "json", "resultOffset": off, "resultRecordCount": 1000}).json()
            if r.get("error"): P("error", str(r["error"])[:300]); break
            fs = [f["attributes"] for f in r.get("features") or []]; rows += fs; off += len(fs)
            if not fs or (len(fs) < 1000 and not r.get("exceededTransferLimit")): break
        P("rows", len(rows)); n = len(rows) or 1
        for f in i["fields"]:
            v = [r.get(f["name"]) for r in rows]; full = [x for x in v if x not in (None, "", " ")]; d = collections.Counter(str(x)[:70] for x in full)
            P("FIELD", f["name"], json.dumps({"filled": round(100 * len(full) / n), "distinct": len(d), "top": d.most_common(12) if len(d) < 60 else d.most_common(2)}))
        by = collections.defaultdict(list)
        for r in rows: by[str(r.get("SOLICITATIONNUMBER") or "").strip()].append(r)
        P("distinct numbers", len(by), "blank number rows", len(by.get("", []))); P("rows per number", collections.Counter(min(len(v), 20) for v in by.values()).most_common(12))
        multi = [v for k, v in by.items() if k and len(v) > 1]; diff = collections.Counter(k for v in multi for k in v[0] if len({str(x.get(k)) for x in v}) > 1); P("fields that differ within one number", json.dumps(diff.most_common(25)))
        now = datetime.now(timezone.utc).timestamp() * 1000; op = {k: v for k, v in by.items() if k and any((x.get("CLOSEDATE") or x.get("DUE_DATE") or 0) >= now for x in v)}; P("numbers with a close or due date still ahead", len(op))
        P("due vs close differ", sum(1 for v in by.values() if v[0].get("DUE_DATE") and v[0].get("CLOSEDATE") and v[0]["DUE_DATE"] != v[0]["CLOSEDATE"]))
        for v in list(op.values())[:14] + [v for v in by.values() if v[0].get("OPENDATE") is None][:4] + multi[:3]: P("EX", len(v), json.dumps({k: (str(x)[:260]) for k, x in v[-1].items() if x not in (None, "", " ")}))
if __name__ == "__main__":
    try: main()
    except Exception as e: P("failed", type(e).__name__, str(e)[:300])
