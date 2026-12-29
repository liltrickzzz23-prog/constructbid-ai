"""Reads every sentence the app would write about a set of notices and lists ones that look wrong. python scripts/wording_scan.py <notices.json> [n]"""
import os, sys, json, re, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RULES = [("repeated word", r"\b(\w{2,}) \1\b(?! and)"), ("double punctuation", r"[,;:]{2}|\.\.(?!\.)|[.,;:] ?[,;:]|\?\."), ("space before punctuation", r" [,.;:](?:\s|$)"), ("empty value", r"\bNone\b|\bnull\b|\bundefined\b|\bnan\b|\(\)|\$0\b"), ("doubled 'set-aside'", r"set-aside[^.]{0,30}set-aside"),
         ("singular/plural", r"\b1 (?:days|attachments|bids|notices|matches|miles)\b|\b(?:[2-9]|\d\d+) (?:day|attachment|bid|notice|mile)\b(?!-)"), ("jargon", r"\b(?:heuristic|payload|enum|regex|NLP|token|confidence score|disq|geo_class)\b"), ("promise", r"\b(?:guarantee you|you will win|chance of winning is|\d+% chance|likely to win)\b"), ("broken instruction", r"^(?:Confirm|Check|Ask) [A-Z][a-z]+ (?:required|unconfirmed):"), ("ends on a joining word", r"\b(?:and|or|the|of|to|for|with|a)\.?$")]
def problems(kind, t):
    out = [n for n, p in RULES if re.search(p, t)]
    if t and not re.match(r"[A-Z0-9$\u201c(]|8\(a\)", t): out.append("starts in lower case")
    if kind in ("next", "headline", "qualify", "capacity", "stop") and not re.search(r"[.?!\u201d]$", t): out.append("no end punctuation")
    if t.count("(") != t.count(")"): out.append("unbalanced brackets")
    return out
def texts(a, r):
    b = a["brief"]; yield "next", a.get("next_step") or ""; yield "headline", r.get("headline") or ""; yield "recnext", r.get("next") or ""; yield "qualify", b["qualify"]["text"]; yield "capacity", b["capacity"]["text"]
    for s in b["stop"]: yield "stop", s["text"]
    for s in b["ask"]: yield "ask", s
    for c in a["checks"]: yield "check", c["text"]
    for e in a["dates"]: yield "date", e["label"]; yield "confirm", e.get("confirm") or ""
def main():
    from app import main as M
    rows = [n for n in json.load(open(sys.argv[1])) if n["sam_posted_date"][:10] <= "2026-12-21"][:int(sys.argv[2]) if len(sys.argv) > 2 else 1500]
    P = [{"naics": ["236220", "238220", "238160", "238210"], "services": ["HVAC", "roofing", "electrical"], "regions": ["Nationwide"], "bonding_capacity": 2e6, "business_zip": "23502", "certifications": ["Small Business"]}, {"naics": ["236220"], "services": [], "regions": ["VA"], "bonding_capacity": 0, "certifications": []},
         {"naics": ["562910", "561730", "237310"], "services": ["paving", "abatement"], "regions": ["Nationwide"], "bonding_capacity": 5e5, "certifications": ["SDVOSB"], "certs_confirmed": True, "small_business": True, "max_travel_miles": 150, "business_zip": "80202"}, {"naics": ["238220"], "services": ["HVAC"], "regions": ["TX", "OK"], "bonding_capacity": 1e6, "small_business": False, "certifications": []}]
    seen, bad, n = set(), collections.defaultdict(list), 0
    for r0 in rows:
        for cd in P:
            o = {k: (v if v is not None else "") for k, v in r0.items()}; o.update(value=r0.get("value") or 0, location=r0.get("pop_state") or "", source="sam.gov", scope=""); o["stage"] = M.stage_info(o); r = M.rec_for(o, cd, None, None, text=r0.get("desc") or "")
            if "assess" not in r: bad["assess missing"].append(r0["title"]); continue
            for k, t in texts(r["assess"], r):
                if not t or (k, t) in seen: continue
                seen.add((k, t)); n += 1
                for p in problems(k, t): bad[p].append(f"[{k}] {t[:230]}")
    print("distinct sentences read", n, "| flagged", sum(map(len, bad.values())))
    for p, L in sorted(bad.items(), key=lambda x: -len(x[1])): print(f"\n{p}: {len(L)}"); [print("   ", x) for x in L[:7]]
if __name__ == "__main__": main()
