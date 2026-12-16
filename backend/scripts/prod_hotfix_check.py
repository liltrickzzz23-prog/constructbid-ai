"""Staging container -> live production: check the company-privacy hotfix. Signs in only as the internal verification
company A. Prints PASS/FAIL lines, never passwords, tokens or keys.
- /api/company returns no SAM.gov key and no Stripe ids (only whether a key is saved)
- the classic dashboard page holds no key
- a save that sends only some fields leaves the others as they were; invalid values are refused
- both domains and the sync health check answer"""
import os, sys
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or os.environ.get("HOTFIX_CHECK") != "1": sys.exit(0)
import httpx
def out(*a): print("[HOTFIX]", *a, flush=True)
PW = os.environ.get("VERIFY_PASSWORD", "")
if len(PW) < 24: out("no verification password available; skipping"); sys.exit(0)
BASE = "https://constructbidai.com"; res = []
def check(name, ok, detail=""):
    res.append(bool(ok)); out(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
try:
    c = httpx.Client(timeout=30, follow_redirects=True)
    for host in ("constructbidai.com", "www.constructbidai.com"):
        r = c.get(f"https://{host}/api/health/sync"); check(f"{host} health", r.status_code == 200 and r.json().get("ok") is not False, f"HTTP {r.status_code}")
    r = c.post(BASE + "/api/login", json={"email": "verify-a@constructbid.invalid", "password": PW})
    check("sign in as verification company A", r.status_code == 200, f"HTTP {r.status_code}")
    H = {"Authorization": "Bearer " + r.json()["token"]}
    g = c.get(BASE + "/api/company", headers=H).json()
    check("company response has no sam_api_key field", "sam_api_key" not in g, "fields: " + ",".join(sorted(k for k in g if "sam" in k or "stripe" in k)))
    check("company response has no Stripe ids", not any(k in g for k in ("stripe_customer_id", "stripe_subscription_id")))
    check("company response says whether a key is saved", "sam_api_key_set" in g)
    dash = c.get(BASE + "/dashboard").text
    check("dashboard page no longer fills the key into the form", "value=\"'+esc(company.sam_api_key" not in dash and "Saved and hidden" in dash)
    before = {k: g.get(k) for k in ("name", "notify_enabled", "notify_min_score", "digest_frequency", "theme", "naics", "regions", "bonding_capacity", "sam_api_key_set")}
    new_score = 85 if before["notify_min_score"] != 85 else 90
    r1 = c.put(BASE + "/api/company", headers=H, json={"notify_min_score": new_score})
    r2 = c.put(BASE + "/api/company", headers=H, json={"name": before["name"]})
    a = c.get(BASE + "/api/company", headers=H).json()
    check("partial save keeps the fields it didn't send", r1.status_code == 200 and r2.status_code == 200 and a["notify_min_score"] == new_score
          and all(a.get(k) == before[k] for k in ("notify_enabled", "digest_frequency", "theme", "naics", "regions", "bonding_capacity", "sam_api_key_set")))
    check("partial save response has no key or Stripe ids", not any(k in r2.json() for k in ("sam_api_key", "stripe_customer_id", "stripe_subscription_id")))
    check("invalid digest refused", c.put(BASE + "/api/company", headers=H, json={"digest_frequency": "hourly"}).status_code == 400)
    check("blank company name refused", c.put(BASE + "/api/company", headers=H, json={"name": "  "}).status_code == 400)
    c.put(BASE + "/api/company", headers=H, json={"notify_min_score": before["notify_min_score"]})
    check("test setting put back", c.get(BASE + "/api/company", headers=H).json()["notify_min_score"] == before["notify_min_score"])
    check("alerts stay off for the test company", a["notify_enabled"] is False)
except Exception as e:
    check("check ran", False, f"{type(e).__name__}: {str(e)[:120]}")
out(f"{sum(res)} of {len(res)} checks passed")
