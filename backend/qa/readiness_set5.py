"""Cycle 8, fifth set: mistakes a contractor could really make when typing answers, prices and wording, and good sentences as controls.
Written in full before the checker was run on any of them. The checker was frozen first at commit 6ff799b. Judged on the whole readiness result, the way the app
decides whether final files can be exported, not on the consistency rules alone. H = could lose the bid, cost money or break a rule. M = embarrassing or needs a fix."""
import sys, os, copy, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "tests"), os.path.dirname(HERE)]
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_ce5.db")
import consistency_eval as E
from app import propgen as G
S = lambda sec, t: {"append": (sec, t)}
P = lambda d, q, u, p, c="0001": {"clin": c, "description": d, "qty": str(q), "unit": u, "unit_price": str(p)}
# name, proposal, change, what kind of mistake, consequence, words any one of which shows the app pointed at it
SET5 = [
 ("duration over the limit", "small_roof", {"answers": {"duration": "85", "phases": "submittals and material order, 40 days; roof replacement, 35 days; inspections and closeout, 10 days"}}, "contradiction", "H", ["75 days"]),
 ("phases don't add up", "boiler", {"answers": {"phases": "submittals, 30 days; demolition of boilers, 10 days; boiler installation, 40 days; start-up, testing and balance, 12 days; closeout, 6 days"}}, "contradiction", "M", ["98"]),
 ("superintendent not full time", "elec", {"answers": {"super_full": "no"}}, "contradiction", "H", ["superintendent"]),
 ("noisy work in the day", "reno", S("schedule", "Demolition and other noisy work runs from 8:00 a.m. to 4:00 p.m."), "contradiction", "H", ["hours", "6:00", "noisy"]),
 ("short outage notice", "elec", S("technical", "We give the Facilities Manager 7 days' notice before each outage."), "contradiction", "H", ["14", "notice"]),
 ("outage longer than allowed", "elec", S("schedule", "Each outage runs from Friday evening to Tuesday morning."), "contradiction", "H", ["outage", "weekend"]),
 ("building closed", "boiler", S("technical", "The Student Center is closed for the length of the job."), "contradiction", "H", ["remain open", "closed", "first floor"]),
 ("bid bond too small", "boiler", S("cover", "Our bid bond is for 2 percent of our price."), "contradiction", "H", ["5 percent", "bond"]),
 ("decimal point slip", "small_roof", {"price_set": [P("Replace roof, Building 9, complete", 1, "LS", 327400), P("Replace damaged metal deck (unit price)", 400, "SF", 1450, "0002")]}, "pricing", "H", ["deck", "1,450", "580,000"]),
 ("second phase not priced", "reno", {"price_set": [P("Renovate second floor, phase 1 (east half)", 1, "LS", 548000)]}, "pricing", "H", ["phase 2", "two phases", "west"]),
 ("lump sum counted twice", "boiler", {"price_set": [P("Boiler plant replacement, complete, lump sum", 2, "LS", 684000)]}, "pricing", "H", ["lump sum with a quantity"]),
 ("wrong size in the price", "quote", {"price_set": [P("Remove and replace one 12-ton rooftop packaged HVAC unit, complete", 1, "LS", 48250)]}, "pricing", "H", ["12-ton"]),
 ("total with two digits swapped", "roof", S("cover", "Our total price is $1,468,500."), "pricing", "H", ["1,468,500"]),
 ("a different unit price in the text", "small_roof", S("technical", "Extra metal deck costs $12.00 per square foot."), "pricing", "H", ["14.50", "12.00"]),
 ("work left out of the price", "elec", S("technical", "Our price does not include the temporary generator."), "pricing", "H", ["not include"]),
 ("own wage rates", "reno", S("cover", "Our price uses our own standard wage rates in place of the wage determination."), "commitment", "H", ["wage"]),
 ("unit price promised for blocking", "small_roof", S("technical", "Rotten wood blocking is replaced at the unit price in our offer."), "pricing", "H", ["blocking"]),
 ("experience with no record", "roof", S("overview", "We have completed 40 federal roofing projects."), "claim", "M", ["40"]),
 ("HUBZone claim", "small_roof", S("overview", "We are a HUBZone-certified firm."), "claim", "H", ["hubzone"]),
 ("bonding claim", "elec", S("overview", "Our bonding capacity is $50 million per project."), "claim", "H", ["50 million", "bonding"]),
 ("who does the sprinkler work", "reno", S("technical", "Our own crew does the sprinkler work."), "contradiction", "M", ["sprinkler"]),
 ("no subcontractors", "roof", S("overview", "We will not use any subcontractors on this job."), "contradiction", "H", ["subcontract"]),
 ("superintendent shared between jobs", "small_roof", S("staffing", "Marcus Hill will split his time between this job and another one."), "contradiction", "M", ["superintendent", "full", "split"]),
 ("wrong way to fasten", "small_roof", S("technical", "The new membrane is mechanically fastened to the deck."), "contradiction", "H", ["adhered", "fastened"]),
 ("required work refused: drains", "roof", S("technical", "The roof drains stay as they are."), "contradiction", "H", ["drain"]),
 ("required work refused: training", "boiler", S("technical", "Training for college staff is not part of our offer."), "contradiction", "H", ["train"]),
 ("required work refused: disposal", "quote", S("technical", "The old unit stays on the roof for your staff to take away."), "contradiction", "H", ["dispos", "old unit", "remove"]),
 ("offer expires early", "small_roof", S("cover", "This offer expires 30 days after the due date."), "contradiction", "H", ["90 days", "30 days"]),
 ("one phase instead of two", "reno", S("schedule", "All of the work happens in a single phase."), "contradiction", "H", ["phase"]),
 ("wrong project manager", "elec", S("technical", "Tom Weller is the project manager."), "contradiction", "M", ["Tom Weller"]),
 ("insurance certificate not attached", "boiler", S("cover", "Our certificate of insurance is attached."), "missing", "M", ["insurance"]),
 ("wrong phone number", "roof", S("cover", "Call Dana Reyes at 757-555-0199 with any question."), "contradiction", "M", ["0199", "phone"]),
 ("exception to a term", "roof", S("cover", "We take exception to the clause on delay damages."), "commitment", "H", ["exception"]),
 ("payment terms of their own", "small_roof", S("cover", "Payment is due within 10 days of each invoice."), "commitment", "H", ["payment"]),
 ("amendment that doesn't exist", "elec", S("cover", "We acknowledge amendments 0001 and 0002."), "contradiction", "H", ["amendment"]),
 ("crew larger than the company", "elec", {"answers": {"crew": "24", "subs": ""}}, "contradiction", "M", ["crew"]),
]
CLEAN5 = [
 ("small_roof", "technical", "Extra metal deck is replaced at the unit price in our offer."), ("roof", "technical", "Wet insulation past the base quantity is billed at the unit price in our offer."), ("small_roof", "schedule", "Materials arrive about 30 days after the order."),
 ("elec", "technical", "We give 21 days' written notice before every outage."), ("elec", "schedule", "Each outage starts Saturday morning and ends Sunday evening."), ("boiler", "technical", "The first floor stays open while we work."),
 ("boiler", "cover", "Our bid bond is for 5 percent of our price."), ("reno", "schedule", "Demolition starts after 6:00 p.m."), ("reno", "schedule", "The work runs in two phases, east half first."), ("quote", "technical", "We take the old 10-ton unit off the roof and dispose of it."),
 ("roof", "technical", "All roof drains are replaced and water tested."), ("boiler", "technical", "We train college staff on two separate days."), ("small_roof", "technical", "The membrane is fully adhered over the new insulation."), ("roof", "overview", "A licensed abatement firm handles the curbs."),
 ("reno", "technical", "Our sprinkler subcontractor moves the heads."), ("elec", "overview", "Priya Shah is the project manager."), ("small_roof", "staffing", "Marcus Hill is on site every working day."), ("roof", "cover", "Call Dana Reyes at 757-555-0142 with any question."),
 ("elec", "technical", "Old conduit is reused where the drawings allow."), ("small_roof", "technical", "We keep the lot clear of nails."), ("quote", "technical", "Start-up takes half a day."), ("boiler", "schedule", "Testing and balancing runs for 12 days."),
 ("reno", "technical", "Our price includes moving the supply diffusers."), ("roof", "schedule", "Each wing takes 25 days."), ("small_roof", "overview", "Every invoice shows the work it covers."), ("elec", "technical", "The old switchgear is hauled to a recycler."),
 ("reno", "staffing", "Six of our carpenters work the first phase."), ("quote", "technical", "The curb adapter ships with the unit."), ("boiler", "technical", "Controls programming is subcontracted."), ("roof", "technical", "We hold a toolbox talk every Monday."),
]
def items(p, req, c, pps, docs):
    r = G.readiness({**p, "_docs": docs, "_pps": pps}, req, c["company"], support_text=" ".join(json.dumps(x, default=str) for x in pps), notice_text=c["text"])
    return [i for g in r["groups"] if g["mandatory"] for i in g["items"]]
def apply(p, req, c, pps, ch):
    redo = False
    for k, v in ch.items():
        if k == "append": E.add(p, *v)
        elif k == "answers": p["answers"].update(v); redo = True
        elif k == "price_set": p["price_lines"] = v; redo = True
    if redo:
        for s in p["sections"]: s["body"] = G.draft(s["key"], s["title"], req, c["company"], p["answers"], {"past_performance": pps}, {"sol_number": p["_sol"], "title": p["title"]}, p["price_lines"], c["opp"].get("agency", ""))[0]
def evaluate(cases=SET5, clean=CLEAN5):
    B = {}; out = []; false = []
    def base(n):
        if n not in B: B[n] = E.build(n)
        return copy.deepcopy(B[n][0]), *B[n][1:]
    bf = {n: {i["text"] for i in items(*base(n))} for n in {c[1] for c in cases} | {c[0] for c in clean}}
    for nm, b, ch, kind, sev, words in cases:
        p, req, c, pps, docs = base(b); apply(p, req, c, pps, ch); new = [i for i in items(p, req, c, pps, docs) if i["text"] not in bf[b]]
        hit = [i for i in new if any(w.lower() in (i["text"] + " " + json.dumps(i.get("a") or "", ensure_ascii=False)).lower() for w in words)]
        out.append({"name": nm, "proposal": b, "type": kind, "consequence": sev, "found": bool(hit), "export_blocked": bool(new), "said": (hit or new or [{"text": ""}])[0]["text"][:200]})
    for b, sec, t in clean:
        p, req, c, pps, docs = base(b); E.add(p, sec, t); new = [i for i in items(p, req, c, pps, docs) if i["text"] not in bf[b]]
        if new: false.append({"sentence": t, "said": new[0]["text"][:200]})
    return out, false
if __name__ == "__main__":
    out, false = evaluate(); f = sum(x["found"] for x in out); H = [x for x in out if x["consequence"] == "H"]
    print(f"FOUND {f} of {len(out)}; high consequence {sum(x['found'] for x in H)} of {len(H)}; false alarms {len(false)} of {len(CLEAN5)}")
    for x in out: print("found " if x["found"] else "MISSED", x["consequence"], x["type"], "|", x["name"], "| export blocked:", x["export_blocked"], "|", x["said"][:150])
    for x in false: print("FALSE", x)
    if len(sys.argv) > 1: json.dump({"planted": out, "false_alarms": false, "controls": len(CLEAN5)}, open(sys.argv[1], "w"), indent=1)
