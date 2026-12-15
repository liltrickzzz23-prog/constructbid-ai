"""Staging only: check the mail.constructbidai.com zone directly on its own nameservers (before delegation) and through
public DNS (after). ZONE_NAMESERVERS = the four Route 53 names, comma-separated. Prints PASS/FAIL per record."""
import os, sys
import dns.resolver, dns.message, dns.query, dns.rdatatype
ZONE = "mail.constructbidai.com"
EXPECT = [("resend._domainkey." + ZONE, "TXT", "p=MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDT2b7Nw0qhyaxbOAJ4LJroYs9LykkvFkT7g3Ww4cf2l/cg1WCtcqnR4YwJvyAIVAa2wYiP2+9BL++Z3tMX0Yp3q3KFQ+aQfcZcHA7501V90kxpHAMYSCKdljwaxtTQqlvJuYUhM3InM1BTBSs5rqOZXyL50/xOVT6KMvKIvPszPQIDAQAB"),
          ("send." + ZONE, "MX", "10 feedback-smtp.us-east-1.amazonses.com."),
          ("send." + ZONE, "TXT", "v=spf1 include:amazonses.com ~all"),
          ("rsend." + ZONE, "CNAME", "send.forge.rmta.net."),
          ("_dmarc." + ZONE, "TXT", "v=DMARC1; p=none;")]
def norm(t, r):
    s = r.to_text()
    return "".join(x.strip('"') for x in s.split('" "')) if t == "TXT" else s
def ask(server_ip, name, t):
    resp = dns.query.udp(dns.message.make_query(name, t), server_ip, timeout=5)
    return [norm(t, r) for a in resp.answer for r in a if dns.rdatatype.to_text(a.rdtype) == t]
ok = True
servers = [s.strip().rstrip(".") for s in os.environ.get("ZONE_NAMESERVERS", "").split(",") if s.strip()]
for ns in servers:
    ip = dns.resolver.resolve(ns, "A")[0].to_text()
    for name, t, want in EXPECT:
        got = ask(ip, name, t); good = any(want.strip('"') == g.strip('"') for g in got)
        ok &= good or name.startswith("_dmarc")
        print(f"[ZONE] direct {ns} {t:5} {name}: {'PASS' if good else 'FAIL'} {got if not good else ''}", flush=True)
    soa = ask(ip, ZONE, "SOA"); print(f"[ZONE] direct {ns} SOA {ZONE}: {'PASS' if soa else 'FAIL'}", flush=True)
r = dns.resolver.Resolver(); r.nameservers = ["8.8.8.8", "1.1.1.1"]
try: print(f"[ZONE] public NS for {ZONE}: {[x.to_text() for x in r.resolve(ZONE, 'NS')]}", flush=True)
except Exception as e: print(f"[ZONE] public NS for {ZONE}: none yet ({type(e).__name__})", flush=True)
for name, t, want in EXPECT:
    try: got = [norm(t, x) for x in r.resolve(name, t)]
    except Exception as e: got = [type(e).__name__]
    print(f"[ZONE] public {t:5} {name}: {'PASS' if any(want.strip(chr(34)) == g.strip(chr(34)) for g in got) else 'not yet'}", flush=True)
for name, t in (("constructbidai.com", "MX"), ("constructbidai.com", "A"), ("www.constructbidai.com", "CNAME")):
    try: print(f"[ZONE] root unchanged check {t} {name}: {[x.to_text() for x in r.resolve(name, t)]}", flush=True)
    except Exception as e: print(f"[ZONE] root check {t} {name}: {type(e).__name__}", flush=True)
try: print(f"[ZONE] root unchanged check TXT constructbidai.com: {[x.to_text() for x in r.resolve('constructbidai.com', 'TXT')]}", flush=True)
except Exception as e: print(f"[ZONE] root check TXT: {type(e).__name__}", flush=True)
import httpx
for url in ("https://constructbidai.com/", "https://www.constructbidai.com/", "https://constructbidai.com/api/health/sync", "https://web-production-4fc55.up.railway.app/api/health/sync"):
    try:
        resp = httpx.get(url, timeout=15, follow_redirects=True); print(f"[ZONE] http {url}: {resp.status_code} {resp.text[:120]!r}", flush=True)
    except Exception as e: print(f"[ZONE] http {url}: {type(e).__name__}", flush=True)
print(f"[ZONE] {'READY FOR DELEGATION' if ok and servers else 'NOT READY'}", flush=True)
