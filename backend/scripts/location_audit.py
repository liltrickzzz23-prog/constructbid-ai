"""Staging only, read-only: why do so many matched opportunities have no location?
Part 1 reads production's opportunities and stored notices (READ ONLY transaction).
Part 2 scans today's SAM.gov extract to see what the place-of-performance columns actually contain."""
import os, sys, csv, re, asyncio, tempfile, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit(0)
from datetime import date
import psycopg
from app import sync as SYNC

def out(*a): print("[LOC]", *a, flush=True)

def norm(u): return u.replace("postgresql+psycopg://", "postgresql://").replace("postgres://", "postgresql://")

def db_part():
    with psycopg.connect(norm(os.environ["SOURCE_DATABASE_URL"])) as cx:
        cx.read_only = True
        cur = cx.cursor(); today = date.today().isoformat()
        cur.execute("""select o.location, pn.data->>'pop_state', pn.data->>'pop_city', pn.data->>'pop_zip', pn.data->>'pop_country', o.sam_type, o.agency
                       from opportunities o left join public_notices pn on pn.notice_id=o.sam_notice_id
                       where o.source='sam.gov' and o.due_date>=%s""", (today,))
        rows = cur.fetchall()
    n = len(rows); miss = [r for r in rows if not (r[0] or "").strip()]
    out(f"open SAM.gov opportunity rows across all companies: {n}; without a location: {len(miss)} ({100*len(miss)/max(n,1):.0f}%)")
    c = collections.Counter()
    for loc, st, city, z, ctry, typ, ag in miss:
        c["notice found" if st is not None or city or z or ctry else "notice row missing or no PoP fields"] += 1
        if city: c["has PoP city"] += 1
        if z: c["has PoP zip"] += 1
        if ctry and ctry.upper() not in ("USA", "US", "UNITED STATES"): c["foreign PoP country"] += 1
    out("missing-location breakdown:", dict(c))
    out("missing by notice type:", dict(collections.Counter((r[5] or "?") for r in miss).most_common(8)))
    out("missing by agency (top level):", dict(collections.Counter(((r[6] or "?").split(".")[0])[:40] for r in miss).most_common(6)))

async def extract_part():
    path = os.path.join(tempfile.gettempdir(), "loc_audit.csv")
    ok, *_ = await SYNC.download_extract(path)
    if not ok: out("extract download failed"); return
    f, rd, mapping, _ = SYNC._mapped_rows(path)
    hdr = rd.fieldnames or []
    out("extract columns that look like places:", [h for h in hdr if re.search(r"state|city|zip|country|pop", h, re.I)])
    rev = {v: k for k, v in mapping.items() if v}
    shapes = collections.Counter(); other = collections.Counter(); empty_has = collections.Counter(); office_only = 0; active = 0
    office_state_col = next((h for h in hdr if SYNC._norm(h) == "state"), None)
    today = date.today().isoformat()
    for r in rd:
        g = lambda k: (r.get(rev.get(k, ""), "") or "").strip()
        if g("active").lower() != "yes": continue
        active += 1
        s = g("pop_state")
        if not s: shapes["empty"] += 1
        elif re.fullmatch(r"[A-Za-z]{2}", s): shapes["2-letter code"] += 1
        elif re.fullmatch(r"[A-Za-z]{2}-.+", s): shapes["code-name"] += 1
        else: shapes["other"] += 1; other[s[:30]] += 1
        if not s:
            if g("pop_city"): empty_has["city"] += 1
            if g("pop_zip"): empty_has["zip"] += 1
            if g("pop_country"): empty_has["country"] += 1
            if office_state_col and (r.get(office_state_col) or "").strip(): office_only += 1
    f.close(); os.remove(path)
    out(f"active notices in today's file: {active}; PopState shapes: {dict(shapes)}")
    out("PopState values that are not a 2-letter code (top):", dict(other.most_common(12)))
    out(f"of the notices with an empty PopState: has PoP city {empty_has['city']}, PoP zip {empty_has['zip']}, PoP country {empty_has['country']}, "
        f"office state only {office_only}")

if __name__ == "__main__":
    db_part()
    asyncio.run(extract_part())
