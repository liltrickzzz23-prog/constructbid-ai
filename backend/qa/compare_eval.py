"""Does the side-by-side list put a wrong sentence next to the requirement it breaks? python qa/compare_eval.py. WANT holds words from the requirement each case breaks, fixed by reading the solicitation."""
import os, sys
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
from readiness_set5 import SET5, apply, E
from readiness_set6 import SET6
from app import compare as CP
WANT = {"insulation type changed": "polyisocyanurate", "fewer walkway pads": "walkway pads", "trucks at night": "Working hours", "warranty from the wrong day": "20-year", "abatement done in house": "abatement contractor", "conduit all new": "reusing the existing conduit", "manuals left out": "maintenance manuals", "testing skipped": "acceptance testing", "main breaker size in price": "2,000-amp",
 "duration in months": "period of performance", "outage on weekdays": "one weekend", "both halves together": "two phases", "doors short by two": "14 doors", "no escort": "Escort", "sprinkler heads untouched": "sprinkler", "boilers reused": "two existing", "atmospheric boilers": "condensing", "work runs into the term": "summer break", "unit prices for a lump sum": "lump sum", "two units priced": "one existing 10-ton", "curb adapter by others": "curb adapter"}
if __name__ == "__main__":
    n = h = 0; B = {}; L = []
    for nm, b, ch, kind, sev, words in SET6:
        if nm not in WANT: continue
        p, req, c, pps, docs = E.build(b); R0 = CP.rows(p, c["text"]); apply(p, req, c, pps, ch); R = CP.rows(p, c["text"]); t = (ch.get("append") or ("", ch["price_set"][0]["description"] if "price_set" in ch else ""))[1]; n += 1
        row = next((r for r in R if WANT[nm].lower() in r["must"].lower()), None); ok = bool(row and any(t.lower()[:60] in y["text"].lower() for y in row["yours"])); h += ok; L.append(len(R))
        if not ok: print("NOT NEXT TO IT", nm, "|", (row or {}).get("must", "requirement not listed")[:90], "|", [y["text"][:60] for y in (row or {}).get("yours", [])])
    print(f"{h} of {n} placed beside the requirement they break; rows to read per proposal: {min(L)} to {max(L)}")
