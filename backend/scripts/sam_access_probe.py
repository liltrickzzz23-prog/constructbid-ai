"""Staging only, read-only, a handful of requests: what our existing SAM.gov key is allowed, and how attachments are reached.
Prints the key's daily limit and remaining count from SAM.gov's own response headers, the shape of one notice's attachment
links, and whether a download link answers without a key. Never prints the key or a full link that contains it."""
import os, sys, re
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or os.environ.get("SAM_PROBE") != "1": sys.exit(0)
import httpx
from datetime import date, timedelta
def out(*a): print("[SAMPROBE]", *a, flush=True)
key = os.environ.get("SAM_PROBE_KEY") or os.environ.get("SAM_ENTITY_API_KEY") or ""   # the platform key (production's, by reference), never a customer's key
def scrub(u): return re.sub(r"api_key=[^&]+", "api_key=…", str(u))
if not key: out("no key on this service"); sys.exit(0)
try:
    c = httpx.Client(timeout=40)
    p = {"api_key": key, "limit": 5, "postedFrom": (date.today() - timedelta(days=10)).strftime("%m/%d/%Y"), "postedTo": date.today().strftime("%m/%d/%Y"), "ncode": "236220", "ptype": "o"}
    r = c.get("https://api.sam.gov/opportunities/v2/search", params=p)
    hl = {k: v for k, v in r.headers.items() if k.lower().startswith("x-ratelimit")}
    out("search HTTP", r.status_code, "rate headers:", hl)
    if r.status_code != 200: out("body:", scrub(r.text[:200])); sys.exit(0)
    d = r.json(); ops = d.get("opportunitiesData") or []
    out("notices returned:", len(ops), "of", d.get("totalRecords"))
    withlinks = [o for o in ops if o.get("resourceLinks")]
    out("notices with attachment links:", len(withlinks))
    if withlinks:
        o = withlinks[0]; links = o["resourceLinks"]
        out("example notice:", o.get("noticeId"), "attachments:", len(links), "link shape:", scrub(links[0]).split("/files/")[0] + "/files/<id>/download")
        h = c.head(scrub(links[0]).replace("api_key=…", "").rstrip("?&"), follow_redirects=False)
        out("download without a key: HTTP", h.status_code)
        h2 = c.head(links[0], follow_redirects=False)
        out("download with the key: HTTP", h2.status_code, "| counts against the quota:", {k: v for k, v in h2.headers.items() if k.lower().startswith("x-ratelimit")} or "no rate headers on file downloads")
    desc = ops[0].get("description") if ops else None
    if desc:
        r3 = c.get(desc, params={"api_key": key}); out("description link with key: HTTP", r3.status_code, {k: v for k, v in r3.headers.items() if k.lower().startswith("x-ratelimit")})
except Exception as e:
    out("probe failed:", type(e).__name__, scrub(str(e))[:160])
