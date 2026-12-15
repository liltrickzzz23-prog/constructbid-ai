"""Staging only, read-only: HTTPS + certificate expiry for both website addresses, www DNS, and Reply-To on recent test emails."""
import os, sys, ssl, socket
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import httpx, dns.resolver
def out(*a): print("[INFRA]", *a, flush=True)
r = dns.resolver.Resolver(); r.nameservers = ["8.8.8.8"]
for h in ("www.constructbidai.com",):
    try: out(f"dns {h} CNAME: {[x.to_text() for x in r.resolve(h, 'CNAME')]}")
    except Exception as e: out(f"dns {h}: {type(e).__name__}")
for host in ("constructbidai.com", "www.constructbidai.com"):
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=10) as s, ctx.wrap_socket(s, server_hostname=host) as t:
            c = t.getpeercert()
        exp = datetime.strptime(c["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        sans = [v for k, v in c.get("subjectAltName", []) if k == "DNS"]
        issuer = dict(x[0] for x in c["issuer"]).get("organizationName")
        out(f"cert {host}: valid, issuer={issuer}, names={sans}, expires={exp:%Y-%m-%d} ({(exp - datetime.now(timezone.utc)).days} days)")
    except Exception as e:
        out(f"cert {host}: FAILED {type(e).__name__}: {e}")
    for path in ("/", "/dashboard", "/api/health/sync"):
        try:
            resp = httpx.get(f"https://{host}{path}", timeout=15, follow_redirects=False)
            out(f"http https://{host}{path}: {resp.status_code} {resp.headers.get('location','')}")
        except Exception as e: out(f"http https://{host}{path}: {type(e).__name__}")
    try: out(f"http http://{host}/ -> {httpx.get(f'http://{host}/', timeout=15, follow_redirects=True).url}")
    except Exception as e: out(f"http plain {host}: {type(e).__name__}")
if os.environ.get("COPY_TARGET_IS_PREVIEW") == "1":
    from app.database import init_db, SessionLocal, EmailLog
    init_db(); se = SessionLocal(); key = os.environ.get("RESEND_API_KEY", "")
    for row in se.query(EmailLog).filter(EmailLog.provider_id.isnot(None)).order_by(EmailLog.created_at.desc()).limit(5):
        try:
            e = httpx.get(f"https://api.resend.com/emails/{row.provider_id}", headers={"Authorization": f"Bearer {key}"}, timeout=15).json()
            out(f"email {row.kind} {row.created_at:%H:%M}: from={e.get('from')} reply_to={e.get('reply_to')} last_event={e.get('last_event')}")
        except Exception as ex: out(f"email {row.kind}: {type(ex).__name__}")
