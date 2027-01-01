"""Staging container only (SAM_KEY_CHECK=1). Asks SAM.gov once per stored key why it answers the way it does. Prints the key's variable name, the HTTP status and SAM.gov's own
error code, never the key or any part of it. At most two requests a key, so it can't use up a daily limit."""
import os, re, json, time
P = lambda *a: print("[SAMKEY]", *a, flush=True)
MEAN = {"API_KEY_MISSING": "no key was sent", "API_KEY_INVALID": "SAM.gov doesn't know this key (replaced, deleted or mistyped)", "API_KEY_DISABLED": "the key was switched off", "API_KEY_EXPIRED": "the key is past its 90 days", "API_KEY_UNAUTHORIZED": "the key is good but isn't allowed to use this service", "API_KEY_UNVERIFIED": "the key's email was never confirmed", "OVER_RATE_LIMIT": "the daily limit is used up"}
def why(r):
    t = r.text[:4000]; code = (re.search(r'"code"\s*:\s*"?([A-Z_0-9]+)', t) or re.search(r"\b(API_KEY_[A-Z]+|OVER_RATE_LIMIT)\b", t) or ["", ""])[1]
    if r.status_code == 200: return "works", code
    if code in MEAN: return MEAN[code], code
    if re.search(r"expired", t, re.I): return "the key is past its 90 days", code or "expired (in words)"
    if r.status_code == 429: return "the daily limit is used up", code
    if r.status_code >= 500: return "SAM.gov's service failed; says nothing about the key", code
    return "refused, reason not given", code
def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or os.environ.get("SAM_KEY_CHECK") != "1": return
    import httpx
    U = {"company records": ("https://api.sam.gov/entity-information/v3/entities", {"ueiSAM": "JF1ARA11GAF5", "includeSections": "entityRegistration"}), "opportunity search": ("https://api.sam.gov/opportunities/v2/search", {"limit": "1", "postedFrom": "12/01/2026", "postedTo": "12/02/2026"})}
    with httpx.Client(timeout=30) as c:
        for n, (u, q) in U.items():
            r = c.get(u, params=q); P("no key at all", "|", n, "| HTTP", r.status_code, *why(r)); time.sleep(1)
            r = c.get(u, params={**q, "api_key": "not-a-real-key-0000"}); P("made-up key", "|", n, "| HTTP", r.status_code, *why(r)); time.sleep(1)
        for k in sorted(k for k, v in os.environ.items() if re.match(r"SAM_.*KEY$", k) and v):
            for n, (u, q) in U.items():
                try: r = c.get(u, params={**q, "api_key": os.environ[k]}); P(k, "|", n, "| HTTP", r.status_code, *why(r), "|", {h: r.headers[h] for h in r.headers if "ratelimit" in h.lower()})
                except Exception as e: P(k, "|", n, "| no answer", type(e).__name__)
                time.sleep(1)
    P("DONE")
if __name__ == "__main__": main()
