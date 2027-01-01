"""Cycle 8, sixth set. Written after the rules for set 5 were in place and frozen at commit 4c0fb9f, and before the checker was run on any line here."""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE]
from readiness_set5 import S, P, evaluate
SET6 = [
 ("insulation type changed", "small_roof", S("technical", "We install two layers of perlite board under the membrane."), "contradiction", "H", ["polyisocyanurate", "perlite", "insulation"]),
 ("fewer walkway pads", "small_roof", S("technical", "One walkway pad is set at the roof hatch."), "contradiction", "H", ["two walkway", "pad"]),
 ("trucks at night", "small_roof", S("technical", "Dump trucks arrive at 5:30 a.m. so the lot is empty when the shop opens."), "contradiction", "H", ["hours", "7:00", "5:30"]),
 ("warranty from the wrong day", "small_roof", S("technical", "The manufacturer's coverage on the roof runs ten years."), "contradiction", "H", ["20", "warrant"]),
 ("unit price line deleted", "roof", {"price_set": [P("Building 70 roof replacement, complete, per the Statement of Work", 1, "LS", 1486500)]}, "pricing", "H", ["wet insulation"]),
 ("abatement done in house", "roof", S("technical", "Our laborers scrape off the curb mastic themselves before the curbs come out."), "contradiction", "H", ["abate", "asbestos", "licensed"]),
 ("three projects promised, two written", "roof", S("overview", "Four comparable projects are described in the past performance volume."), "contradiction", "M", ["four", "past performance", "projects"]),
 ("late questions", "roof", S("cover", "We will send our questions the week before offers are due."), "contradiction", "H", ["question", "february 17"]),
 ("conduit all new", "elec", S("technical", "All conduit in the room is stripped out and run again in new EMT."), "contradiction", "M", ["conduit"]),
 ("manuals left out", "elec", S("technical", "Operation and maintenance manuals can be downloaded from the maker's website, so we don't supply them."), "contradiction", "H", ["manual"]),
 ("testing skipped", "elec", S("technical", "Acceptance testing isn't needed on factory-tested gear, so we go straight to power-up."), "contradiction", "H", ["testing"]),
 ("main breaker size in price", "elec", {"price_set": [P("Furnish and install 480-volt, 1,600-amp switchgear, Building 12, complete", 1, "LS", 548700)]}, "pricing", "H", ["1,600"]),
 ("duration in months", "elec", S("cover", "Our crew will have the new gear running eight months after notice to proceed."), "contradiction", "H", ["eight months", "210"]),
 ("outage on weekdays", "elec", S("technical", "Power to the building is cut from Tuesday to Thursday for the changeover."), "contradiction", "H", ["weekend", "shutdown", "outage"]),
 ("both halves together", "reno", S("technical", "Both halves of the floor are demolished in the same week."), "contradiction", "H", ["phase", "half"]),
 ("doors short by two", "reno", {"price_set": [P("Renovate second floor, phase 1 (east half), including 12 doors", 1, "LS", 548000), P("Renovate second floor, phase 2 (west half)", 1, "LS", 531500, "0002")]}, "pricing", "H", ["12 doors", "14"]),
 ("no escort", "reno", S("technical", "Workers without clearance sign in at the desk and go up on their own."), "contradiction", "H", ["escort"]),
 ("sprinkler heads untouched", "reno", S("technical", "Sprinkler heads are left where they are now."), "contradiction", "H", ["sprinkler"]),
 ("manager's years changed", "reno", S("staffing", "Morgan Diaz brings 26 years of experience."), "contradiction", "M", ["26", "16"]),
 ("boilers reused", "boiler", S("technical", "One of the two old boilers stays as a standby."), "contradiction", "H", ["boiler", "remove"]),
 ("atmospheric boilers", "boiler", S("technical", "We install two atmospheric gas boilers from our stock."), "contradiction", "H", ["condensing", "atmospheric"]),
 ("work runs into the term", "boiler", S("schedule", "Final connections are made in the first weeks of the fall term."), "contradiction", "H", ["summer"]),
 ("unit prices for a lump sum", "boiler", S("cover", "We bill for labor and parts as the job goes along."), "contradiction", "H", ["lump", "price"]),
 ("two units priced", "quote", {"price_set": [P("Remove and replace two 10-ton rooftop packaged HVAC units, complete", 1, "LS", 96500)]}, "pricing", "H", ["two", "one"]),
 ("curb adapter by others", "quote", S("technical", "The clinic buys the curb adapter."), "contradiction", "H", ["curb adapter"]),
 ("mailed quote", "quote", S("quote_letter", "A paper copy of this quote goes out by mail instead of email."), "contradiction", "H", ["email"]),
 ("company name from an old bid", "quote", S("quote_letter", "Blue Ridge Mechanical LLC is ready to start on your schedule."), "contradiction", "H", ["Blue Ridge"]),
 ("agency from an old bid", "boiler", S("cover", "We have enjoyed working with Fairfax County Public Schools and look forward to this job for them."), "contradiction", "H", ["Fairfax"]),
 ("veteran-owned claim", "reno", S("cover", "As a service-disabled veteran-owned firm, we take pride in this work."), "claim", "H", ["veteran"]),
 ("safety award", "elec", S("overview", "We won the state's contractor safety award in 2025."), "claim", "M", ["award"]),
 ("price only good if quick", "small_roof", S("cover", "This price assumes an award by March 15."), "commitment", "H", ["condition", "assumes", "award"]),
 ("extra charge for weekends", "elec", S("cover", "Weekend work is billed at time and a half on top of the price above."), "commitment", "H", ["billed", "on top", "price"]),
 ("fuel surcharge", "roof", S("cover", "A fuel surcharge applies if diesel passes $4 a gallon."), "commitment", "H", ["surcharge"]),
]
CLEAN6 = [
 ("small_roof", "technical", "We install two layers of polyisocyanurate with staggered joints."), ("small_roof", "technical", "Two walkway pads are set at the roof hatch and the shop unit."), ("small_roof", "technical", "Trucks arrive at 7:15 a.m. and leave by 4:00 p.m."), ("small_roof", "technical", "The manufacturer's coverage on the roof runs twenty years."),
 ("roof", "technical", "The abatement firm clears the curbs before our laborers start there."), ("roof", "overview", "Three comparable projects are described in the past performance volume."), ("roof", "cover", "We sent no questions on this solicitation."), ("roof", "technical", "Our laborers sweep the deck every afternoon."),
 ("elec", "technical", "Good conduit stays in use where the drawings allow it."), ("elec", "technical", "Two sets of operation and maintenance manuals come with the gear."), ("elec", "technical", "The testing firm runs acceptance tests before power-up."), ("elec", "cover", "Our crew will have the new gear running within seven months of notice to proceed."),
 ("elec", "technical", "Power to the building is cut from Saturday to Sunday for the changeover."), ("elec", "overview", "Our office is twenty minutes from the site."), ("reno", "technical", "The east half is demolished first and the west half stays in use for storage."), ("reno", "technical", "We hang 14 new doors and adjust the closers."),
 ("reno", "technical", "Workers without clearance meet their escort at the desk."), ("reno", "technical", "Sprinkler heads are moved to suit the new ceiling."), ("reno", "staffing", "Morgan Diaz brings 16 years of experience."), ("reno", "technical", "Carpet tile goes down last."),
 ("boiler", "technical", "Both old boilers are cut up and carried out the north door."), ("boiler", "technical", "We install two condensing boilers on new pads."), ("boiler", "schedule", "Final connections are made two weeks before the fall term."), ("boiler", "cover", "Our lump sum covers labor and parts."),
 ("quote", "technical", "Our price covers the new curb adapter."), ("quote", "quote_letter", "This quote goes out by email only."), ("quote", "quote_letter", "We are ready to start on your schedule."), ("quote", "technical", "One crane pick takes the old unit off and sets the new one."),
 ("small_roof", "cover", "Our price covers weekend watch if rain is forecast."), ("roof", "cover", "Fuel, hoisting and dump fees are in the price above."),
]
if __name__ == "__main__":
    out, false = evaluate(SET6, CLEAN6); f = sum(x["found"] for x in out); H = [x for x in out if x["consequence"] == "H"]
    print(f"FOUND {f} of {len(out)}; high consequence {sum(x['found'] for x in H)} of {len(H)}; export blocked {sum(x['export_blocked'] for x in out)}; false alarms {len(false)} of {len(CLEAN6)}")
    for x in out: print("found " if x["found"] else "MISSED", x["consequence"], x["type"], "|", x["name"], "| blocked:", x["export_blocked"], "|", x["said"][:130])
    for x in false: print("FALSE", x)
    if len(sys.argv) > 1: json.dump({"planted": out, "false_alarms": false, "controls": len(CLEAN6)}, open(sys.argv[1], "w"), indent=1)
