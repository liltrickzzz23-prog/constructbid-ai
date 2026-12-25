"""Staging only, read only: measures how many construction solicitations two official open datasets publish, for the
state and local supply research (Dec 24 assignment). Writes nothing to any database and keeps nothing; prints counts.

- DC Office of Contracting and Procurement, "Solicitations from PASS" (Open Data DC, ArcGIS REST layer 19).
- Montgomery County, MD, "Solicitations" (dataMontgomery, Socrata dataset eeq6-nnwe).
Runs in the staging pre-deploy when SUPPLY_PROBE=1 and COPY_TARGET_IS_PREVIEW=1."""
import os, re, json, collections
import httpx

CONSTR = re.compile(r"\b(construct\w*|renovat\w*|roof\w*|hvac|mechanical|plumb\w*|electric\w*|paving|asphalt|concrete|demoli\w*|repair\w*|replace\w*|"
                    r"install\w*|building|facility|facilities|sidewalk|bridge|stormwater|sewer|water main|painting|flooring|elevator|generator|boiler|chiller|"
                    r"design[- ]build|abatement|landscap\w*|fenc\w*|masonry|carpentr\w*|glazing|fire (alarm|sprinkler|protection))\b", re.I)
def P(*a): print("[SUPPLY]", *a, flush=True)


def text_of(rec):
    return " ".join(str(v) for v in rec.values() if isinstance(v, str))


def year_of(rec):
    for k, v in rec.items():
        if any(w in k.lower() for w in ("issue", "post", "open", "release", "date")):
            if isinstance(v, (int, float)) and v > 1e11:      # ArcGIS epoch ms
                import datetime
                return datetime.datetime.utcfromtimestamp(v / 1000).year
            m = re.match(r"(20\d\d)", str(v or ""))
            if m: return int(m.group(1))
    return None


def dc():
    url = "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Government_Operations/MapServer/19/query"
    rows, off = [], 0
    with httpx.Client(timeout=60) as c:
        while off < 20000:
            r = c.get(url, params={"where": "1=1", "outFields": "*", "f": "json", "resultOffset": off, "resultRecordCount": 1000})
            d = r.json(); feats = d.get("features") or []
            rows += [f.get("attributes") or {} for f in feats]
            if len(feats) < 1000 or not d.get("exceededTransferLimit", True): break
            off += 1000
    report("DC OCP Solicitations from PASS", rows)


def montgomery():
    url = "https://data.montgomerycountymd.gov/resource/eeq6-nnwe.json"
    rows, off = [], 0
    with httpx.Client(timeout=60) as c:
        while off < 50000:
            r = c.get(url, params={"$limit": 5000, "$offset": off})
            b = r.json()
            if not isinstance(b, list) or not b: break
            rows += b; off += 5000
            if len(b) < 5000: break
    report("Montgomery County MD Solicitations", rows)


def report(name, rows):
    P(name, "| records", len(rows))
    if not rows: return
    P(name, "| fields", sorted(rows[0].keys())[:40])
    by_year = collections.Counter(year_of(r) for r in rows)
    con = [r for r in rows if CONSTR.search(text_of(r))]
    by_year_c = collections.Counter(year_of(r) for r in con)
    P(name, "| by year (all)", dict(sorted((k, v) for k, v in by_year.items() if k)))
    P(name, "| by year (construction-related words)", dict(sorted((k, v) for k, v in by_year_c.items() if k)))
    for r in con[-5:]: P(name, "| sample:", text_of(r)[:220])


def main():
    if os.environ.get("SUPPLY_PROBE") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    for f in (dc, montgomery):
        try: f()
        except Exception as e: P(f.__name__, "failed", type(e).__name__, str(e)[:200])


if __name__ == "__main__":
    main()
