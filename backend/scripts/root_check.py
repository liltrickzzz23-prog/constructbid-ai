"""Staging only, read-only: what Namecheap's own nameservers and public resolvers return for the root domain."""
import dns.resolver, dns.message, dns.query, dns.rdatatype, dns.flags
ROOT = "constructbidai.com"
pub = dns.resolver.Resolver(); pub.nameservers = ["8.8.8.8"]
# ask the .com registry who serves the domain (works even if the apex answers with a CNAME)
gtld = pub.resolve("a.gtld-servers.net", "A")[0].to_text()
ref = dns.query.udp(dns.message.make_query(ROOT, "NS"), gtld, timeout=5)
nss = sorted({x.to_text().rstrip(".") for a in ref.authority for x in a if dns.rdatatype.to_text(a.rdtype) == "NS"})
print(f"[ROOT] nameservers: {nss}", flush=True)
for ns in nss[:2]:
    ip = pub.resolve(ns, "A")[0].to_text()
    for name, t in ((ROOT, "MX"), (ROOT, "TXT"), (ROOT, "A"), (ROOT, "CNAME"), ("www." + ROOT, "CNAME"), ("mail." + ROOT, "NS"), ("send.mail." + ROOT, "TXT")):
        try:
            r = dns.query.udp(dns.message.make_query(name, t), ip, timeout=5)
            ans = [f"{dns.rdatatype.to_text(a.rdtype)}={x.to_text()}" for a in r.answer for x in a]
            auth = [f"{dns.rdatatype.to_text(a.rdtype)}={x.to_text()}" for a in r.authority for x in a][:2]
            print(f"[ROOT] {ns} {t:5} {name}: answer={ans} authority={auth}", flush=True)
        except Exception as e: print(f"[ROOT] {ns} {t} {name}: {type(e).__name__}", flush=True)
for res in ("8.8.8.8", "1.1.1.1", "9.9.9.9"):
    rr = dns.resolver.Resolver(); rr.nameservers = [res]
    for t in ("MX", "TXT"):
        try: print(f"[ROOT] resolver {res} {t}: {[x.to_text() for x in rr.resolve(ROOT, t)]}", flush=True)
        except Exception as e: print(f"[ROOT] resolver {res} {t}: {type(e).__name__}", flush=True)
