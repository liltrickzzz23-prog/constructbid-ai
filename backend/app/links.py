"""Signed links from customer emails into the dashboard.

A link names the company it was sent to and the opportunity (row id plus SAM.gov notice id, so a link still finds the
opportunity if its row is replaced by a later import). The signature stops anyone from editing a link to point at another
company's data; the dashboard only ever opens an opportunity that belongs to the signed-in company."""
import os, hmac, hashlib
from urllib.parse import urlencode

PUBLIC_BASE = "https://constructbidai.com"

def base_url():
    return os.environ.get("PUBLIC_BASE_URL", PUBLIC_BASE).rstrip("/")

def dashboard_url():
    return base_url() + "/dashboard"

def sig(*parts):
    key = (os.environ.get("JWT_SECRET") or "dev").encode()
    return hmac.new(key, ("link|" + "|".join(str(p or "") for p in parts)).encode(), hashlib.sha256).hexdigest()[:24]

def opp_link(company_id, o):
    """Deep link to one opportunity. Falls back to the dashboard when the company or opportunity is unknown."""
    oid = (o or {}).get("id")
    if not company_id or not oid: return dashboard_url()
    n = (o or {}).get("sam_notice_id") or ""
    q = {"opp": oid, "c": company_id}
    if n: q["n"] = n
    if (o or {}).get("due_date"): q["d"] = str(o["due_date"])[:10]      # deadline at send time, used only to say it changed
    q["s"] = sig("opp", company_id, oid, n)
    return dashboard_url() + "?" + urlencode(q)

def settings_link(company_id):
    if not company_id: return dashboard_url() + "?view=settings"
    return dashboard_url() + "?" + urlencode({"view": "settings", "c": company_id, "s": sig("settings", company_id)})

def verify_opp(company_id, oid, n, s):
    return bool(s) and hmac.compare_digest(sig("opp", company_id, oid, n or ""), s)

def verify_view(view, company_id, s):
    return bool(s) and hmac.compare_digest(sig(view, company_id), s)
