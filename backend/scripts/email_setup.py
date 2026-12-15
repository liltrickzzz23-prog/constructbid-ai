"""Staging only: email-domain setup helper. Sends no email and changes no DNS.

1. Reads the current public DNS of constructbidai.com (MX, TXT, and the names Resend will use) via DNS-over-HTTPS.
2. Lists the Resend account's domains; with EMAIL_SETUP_CREATE=1 adds EMAIL_DOMAIN (default mail.constructbidai.com).
3. Prints the exact DNS records Resend requires and their current verification status.
The API key is never printed.
"""
import os, sys, json
import httpx

DOMAIN = os.environ.get("EMAIL_DOMAIN", "mail.constructbidai.com")
ROOT = "constructbidai.com"

def out(*a): print("[EMAIL]", *a, flush=True)

def dns(name, typ):
    try:
        r = httpx.get("https://dns.google/resolve", params={"name": name, "type": typ}, timeout=10).json()
        T = {1: "A", 5: "CNAME", 15: "MX", 16: "TXT", 28: "AAAA"}
        return [f'{T.get(a.get("type"), a.get("type"))}:{a.get("name")}={a.get("data")}' for a in r.get("Answer", []) or []] or [f'status={r.get("Status")}']
    except Exception as e:
        return [f"lookup failed: {type(e).__name__}"]

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit("[EMAIL] not the preview environment")
    for name, typ in [(ROOT, "MX"), (ROOT, "TXT"), ("_dmarc." + ROOT, "TXT"), (DOMAIN, "ANY"), (DOMAIN, "MX"), (DOMAIN, "TXT"),
                      ("send." + DOMAIN, "MX"), ("send." + DOMAIN, "TXT"), ("send." + DOMAIN, "CNAME"), ("rsend." + DOMAIN, "CNAME"), ("resend._domainkey." + DOMAIN, "TXT"), ("www." + ROOT, "CNAME"), (ROOT, "A")]:
        out(f"dns {name} {typ}: {dns(name, typ)}")
    key = os.environ.get("ALERT_RESEND_API_KEY") or os.environ.get("RESEND_API_KEY", "")
    if not key: sys.exit("[EMAIL] no Resend key available")
    h = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    with httpx.Client(base_url="https://api.resend.com", headers=h, timeout=20) as c:
        r = c.get("/domains")
        if r.status_code != 200:
            out(f"list domains: HTTP {r.status_code} {r.text[:200]}"); return
        doms = r.json().get("data", [])
        out("domains in Resend:", [(d.get("name"), d.get("status"), d.get("region")) for d in doms])
        d = next((x for x in doms if x.get("name") == DOMAIN), None)
        if not d and os.environ.get("EMAIL_SETUP_CREATE") == "1":
            r = c.post("/domains", json={"name": DOMAIN, "region": "us-east-1"})
            out(f"create {DOMAIN}: HTTP {r.status_code}")
            if r.status_code not in (200, 201): out(r.text[:300]); return
            d = r.json()
        if not d: out(f"{DOMAIN} not in Resend (set EMAIL_SETUP_CREATE=1 to add it)"); return
        if os.environ.get("EMAIL_SETUP_VERIFY") == "1":
            v = c.post(f"/domains/{d['id']}/verify"); out(f"verify request: HTTP {v.status_code}")
        extra = os.environ.get("EMAIL_SETUP_WEBHOOK_URL", "")
        if extra:
            have = [w.get("endpoint") for w in (c.get("/webhooks").json() or {}).get("data", [])]
            if extra not in have:
                ev = ["email.sent", "email.delivered", "email.delivery_delayed", "email.bounced", "email.complained", "email.failed"]
                cr = c.post("/webhooks", json={"endpoint": extra, "events": ev})
                if cr.status_code >= 300: cr = c.post("/webhooks", json={"endpoint": extra, "events": ev[:-1]})
                out(f"create webhook {extra}: HTTP {cr.status_code} {cr.text[:200] if cr.status_code >= 300 else ''}")
        wr = c.get("/webhooks")
        out("webhooks:", [(w.get("endpoint"), w.get("status"), w.get("events")) for w in (wr.json() or {}).get("data", [])] if wr.status_code == 200 else f"HTTP {wr.status_code}")
        full = c.get(f"/domains/{d['id']}").json()
        out(f"domain {full.get('name')} status={full.get('status')} region={full.get('region')} id={full.get('id')}")
        for rec in full.get("records", []):
            out("record " + json.dumps({k: rec.get(k) for k in ("record", "type", "name", "value", "priority", "ttl", "status")}))

if __name__ == "__main__":
    main()
