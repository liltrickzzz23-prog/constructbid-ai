"""Cycle 8: the original roofing mistake, price items that look alike, and a solicitation that contradicts itself."""
import os, sys, copy, subprocess, json
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_c8.db")
HERE = os.path.dirname(__file__); sys.path[:0] = [HERE, os.path.join(HERE, "..", "qa")]
import pytest
import consistency_eval as E
from app import propgen as G, crosscheck as X, consistency as CK
from fixtures_solicitations import CONFLICT_RFP_TEXT

SENTENCE = "Wet insulation beyond what shows: moisture scan in the first week and a unit price in our offer."
def test_the_original_cycle_6_roofing_proposal_names_wet_insulation_and_not_the_decking():
    """Document 07 in Cycle 7 said the missing price was for rotten decking. It wasn't: decking had a price ($14.50 a square foot, 400 square feet). Wet insulation had none."""
    p, req, c, pps, docs = E.build("small_roof"); before = copy.deepcopy(p["price_lines"])
    assert any(SENTENCE.lower().rstrip(".") in " ".join((s["body"] or "").lower().split()) for s in p["sections"])
    d = next(l for l in p["price_lines"] if "deck" in l["description"].lower()); assert (d["qty"], d["unit"], float(d["unit_price"])) == ("400", "SF", 14.5) and not any("insulation" in l["description"].lower() for l in p["price_lines"])
    f = [x for x in X.review(p, req, c["company"], c["text"], [], pps) if "unit price" in x["text"]]; assert len(f) == 1 and f[0]["kind"] == "missing"
    assert "\u201cWet insulation beyond what shows\u201d" in f[0]["text"] and "no price line covers it" in f[0]["text"] and "deck" not in f[0]["text"].lower() and p["price_lines"] == before

def found(sentence, *lines):
    p, req, c, pps, docs = E.build("small_roof")
    for s in p["sections"]: s["body"] = (s["body"] or "").replace(SENTENCE, "").replace("a unit price in our offer", "a plan")
    E.add(p, "technical", sentence); p["price_lines"] = [{"clin": f"{n + 1:04}", "description": d, "qty": "10", "unit": u, "unit_price": "5"} for n, (d, u) in enumerate(lines)]
    return [x["text"] for x in X.review(p, req, c["company"], c["text"], [], pps) if x["text"].startswith("You promise")]
ALIKE = [  # a promise, a line for something that only looks the same, and a line that does cover it
 ("Extra roof insulation is replaced at the unit price in our offer.", "Roof decking replacement (unit price)", "Replace roof insulation (unit price)"),
 ("Demolition of extra ceiling tile is done at the unit price in our offer.", "Install ceiling tile (unit price)", "Demolish ceiling tile (unit price)"),
 ("Our offer has a unit price for installing owner-furnished pumps.", "Furnish pumps (material only)", "Install pumps (unit price)"),
 ("Our offer includes unit prices for optional carpet.", "Carpet, base bid", "Carpet, option 1"),
 ("Extra drywall labor is billed at the unit price in our offer.", "Drywall materials (unit price)", "Drywall labor (unit price)"),
 ("Our offer has a unit price for disposal of contaminated soil.", "Truck hauling of contaminated soil", "Dispose of contaminated soil"),
 ("Our offer has a unit price for temporary fencing.", "Permanent fencing", "Temporary fencing"),
 ("We also give a price alternate 2 for skylights.", "Alternate 1, skylights", "Alternate 2, skylights"),
 ("Our offer has a unit price for repairing concrete curb.", "Remove concrete curb", "Repair concrete curb"),
 ("Our offer has a unit price for copper pipe.", "PVC pipe", "Copper pipe"),
 ("Our offer has a unit price for fire dampers.", "Fire extinguishers", "Fire damper, each"),
]
@pytest.mark.parametrize("say,other,same", ALIKE)
def test_items_that_look_alike_are_told_apart(say, other, same):
    assert found(say, (other, "EA")), (say, other); assert not found(say, (other, "EA"), (same, "EA")), (say, same)
COVERED = [("Extra wet insulation is replaced at the unit price in our offer.", "Remove and replace wet insulation beyond base quantity"), ("Our offer has a unit price for removing rotted blocking.", "Replace rotted wood blocking"), ("Additional rock excavation has a unit price in our offer.", "Rock excavation, per CY"),
           ("Any extra ductwork is at the unit price in our offer.", "Additional ductwork"), ("Unforeseen asbestos removal is at the unit price in our offer.", "Asbestos abatement (unit price)"), ("Extra linear feet of gutter are at the unit price in our offer.", "Gutter replacement")]
@pytest.mark.parametrize("say,line", COVERED)
def test_a_line_that_covers_the_promise_in_other_words_is_accepted(say, line): assert not found(say, (line, "LF"))
def test_written_out_numbers_count(): p, req, c, pps, docs = E.build("small_roof"); E.add(p, "overview", "You get a fifteen-year manufacturer warranty."); assert any("15-year" in x["text"] for x in X.review(p, req, c["company"], c["text"], [], pps))

# ---- a solicitation that contradicts itself
def rd(acks=None, **ans):
    p, req, c, pps, docs = E.build("conflict"); p["answers"].update(ans)
    if ans:
        for s in p["sections"]: s["body"] = G.draft(s["key"], s["title"], req, c["company"], p["answers"], {"past_performance": pps}, {"sol_number": p["_sol"], "title": p["title"]}, p["price_lines"], "")[0]
    p["acks"] = {**p["acks"], **(acks or {})}; p["_docs"] = docs; p["_pps"] = pps; r = G.readiness(p, req, c["company"], notice_text=c["text"]); return r, next(g for g in r["groups"] if g["id"] == "consistency")["items"]
def ids(): return {c["key"]: c for c in CK.solicitation_conflicts(CONFLICT_RFP_TEXT)}
def test_a_tick_or_a_reason_cannot_settle_what_the_solicitation_says_twice():
    i = [c["id"] for c in ids().values()]; r, x = rd({"checked": i, "reasons": {k: "I checked, it's right" for k in i}}); assert len([y for y in x if y.get("settle")]) == 3 and not r["ready"]
def test_a_written_answer_settles_it_and_needs_who_and_when():
    c = ids()["pop"]; f = lambda **k: [y for y in rd({"resolved": {c["id"]: k}})[1] if y.get("settle") and y["settle"]["key"] == "pop"]
    assert f(source="answer", follow="90", ref="") and f(source="answer", follow="100", ref="Email from the contracting officer, Jan 6") and f(source="yes", follow="90", ref="Email from the contracting officer")
    assert not f(source="answer", follow="90", ref="Email from the contracting officer, January 6, 2027")
def test_the_proposal_has_to_follow_the_answer():
    c = ids(); a = lambda k, n: {"resolved": {c[k]["id"]: {"source": "answer", "follow": str(n), "ref": "Email from the contracting officer, January 6, 2027"}}}
    assert any("longer than the 90 days" in y["text"] for y in rd(a("pop", 90), duration="110")[1]); assert not any("longer than" in y["text"] for y in rd(a("pop", 120), duration="110")[1])
    assert any("still quotes the other one" in y["text"] for y in rd(a("pop", 120))[1]); assert any("good for 60 days" in y["text"] for y in rd(a("validity", 120), validity_days="60")[1])
def test_following_the_stricter_one_without_an_answer_stays_on_show():
    c = ids(); r, x = rd({"resolved": {v["id"]: {"source": "strict", "follow": "999", "ref": ""} for v in c.values()}}); assert not [y for y in x if y.get("settle")]
    assert len([t for t in r["carried"] if "without an answer from the contracting officer" in t]) == 3 and {k["follow"] for k in r["settled"]} == {90, 120, 6}
def test_a_file_with_unread_pages_holds_back_ready():
    p, req, c, pps, docs = E.build("quote"); p["_docs"] = docs; p["_pps"] = pps; p["_doc_unread"] = [{"id": "d", "name": "Solicitation.pdf", "status": "partly_read", "unread_say": " (page 3)"}]
    x = next(g for g in G.readiness(p, req, c["company"], notice_text=c["text"])["groups"] if g["id"] == "consistency")["items"]; assert any("(page 3)" in y["text"] and "deadline" in y["text"] for y in x)

# ---- the contractor's words against the solicitation
def test_fifth_and_sixth_sets_keep_what_they_reached_and_raise_nothing_on_good_sentences():
    import readiness_set5 as A5, readiness_set6 as A6
    for cases, clean, least in ((A5.SET5, A5.CLEAN5, 36), (A6.SET6, A6.CLEAN6, 13)):
        out, false = A5.evaluate(cases, clean); assert sum(x["found"] for x in out) >= least and not false, false
def test_every_requirement_is_read_next_to_the_contractors_words_and_a_change_opens_it_again():
    from app import compare as CP
    p, req, c, pps, docs = E.build("boiler"); p["_docs"] = docs; p["_pps"] = pps; R = lambda: G.readiness(p, req, c["company"], notice_text=c["text"]); r = R(); it = [i for g in r["groups"] for i in g["items"] if i.get("compare")]
    assert len(it) == 1 and it[0]["kind"] == "confirm" and not r["ready"] and len(r["compare"]) >= 4
    p["acks"] = {**p["acks"], "checked": [x["id"] for x in r["compare"]]}; assert not [i for g in R()["groups"] for i in g["items"] if i.get("compare")]
    E.add(p, "technical", "One of the two old boilers stays as a standby."); r = R(); openr = [x for x in r["compare"] if not x["ok"]]; assert openr and any("remove two existing" in x["must"].lower() and any("standby" in y["text"] for y in x["yours"]) for x in openr)


def test_job_size_stated_in_the_notice_is_read():
    """Found by the contractor demonstration on Jan 1: "Estimated value: Not published" beside a notice that states its magnitude."""
    from app import notice_facts as NF
    yes = {"The magnitude of this project is between $1,000,000 and $5,000,000.": "range", "Magnitude of Construction: $250,000 to $500,000": "range", "The estimated magnitude is more than $10,000,000.": "over"}
    for t, k in yes.items(): assert NF.magnitude(t)[1] == k, t
    for t in ("The magnitude of this project is less than $25,000.", "The size standard is $45 million.", "Provide the magnitude of similar projects between $1,000,000 and $5,000,000.", ""): assert NF.magnitude(t) is None, t
    given = {"requirements": [{"category": "magnitude", "text": "x"}]}; assert NF.enrich(given, next(iter(yes))) == (given, None)


def test_bonding_named_before_the_amount():
    from app import assess as A
    for t, s, a in (("Offerors must have a single project bonding capacity of $30,000,000.", 3e7, None), ("Bonding capacity for a single project of $5 million and $10 million aggregate is required.", 5e6, 1e7), ("aggregate bonding capacity of $9,000,000", None, 9e6), ("bonding capacity of $4,000,000 is required", None, None)):
        b = A.bonding_requirements(t)[0]; assert (b["single"], b["aggregate"]) == (s, a), t


def test_document_kind_follows_its_name_and_heading():
    from app import attach as A
    pg = lambda t: [{"n": 1, "text": t}]
    assert A.classify("Solicitation 75X.pdf", pg("Solicitation 75X. Davis-Bacon wage determination MD1 applies.")) == "solicitation"
    assert A.classify("doc1.pdf", pg("General Decision Number: VA20260012")) == "wage"
    assert A.classify("doc2.pdf", pg("ADDENDUM NO. 2. Invitation to Bid 7")) == "amendment"
    assert A.classify("Davis Hall RFP.pdf", pg("REQUEST FOR PROPOSALS")) == "solicitation"


def test_same_time_without_its_zone_is_not_a_disagreement():
    from app import docset as D
    d = lambda i, t: {"id": i, "name": i, "kind": "solicitation", "pages": [{"n": 1, "text": t}], "reviewed_at": None}
    r = D.compare([d("a", "Mandatory site visit January 14, 2027, 9:00 a.m. Eastern time")], "A site visit will be held on January 14, 2027 at 9:00 a.m.; attendance is mandatory.")
    assert not [t for t in r["topics"] if t["topic"] == "site_visit"]
    r = D.compare([d("a", "Mandatory site visit January 15, 2027, 9:00 a.m. Eastern time")], "A site visit will be held on January 14, 2027 at 9:00 a.m.; attendance is mandatory.")
    assert [t for t in r["topics"] if t["topic"] == "site_visit"]


def test_small_business_set_aside_is_recognised():
    from app import eligibility as E
    i = E.items("Small Business", "236220", "", {"small_business": "yes"})[0]; assert "recognize" not in i["evidence"]


def test_dates_keep_their_own_label():
    """From real county and school packages (Cycle 8, Phase 3): a question deadline or job walk was also listed as the offer deadline."""
    from app import attach as A
    dd = lambda t: {(e["kind"], e["date"], e["time"]) for e in A.dates({"pages": [{"n": 1, "text": t}]}, {})}
    assert dd("The Board will receive sealed bids at the Support Services offices at 9501 N. Main, not later than 1:00 P.M. on January 23, 2027.\nBidder qualifying documents must be submitted no later than 10:00 A.M. on January 9, 2027.") == {("bid_deadline", "2027-01-23", "13:00")}
    assert ("bid_deadline", "2027-07-30", "14:00") in dd("Bids must be sealed and filed at the County Office, 313 West Winton Avenue (Attention Purchasing) on July 30, 2027 before 02:00 PM on the clock designated by the Owner.")
    r = dd("Requests for Information related to this RFB must be submitted in writing via email to buyer@example.org, no later than 11 am on Monday, April 26, 2027."); assert r == {("questions", "2027-04-26", "11:00")}
    assert not any(k == "bid_deadline" for k, *_ in dd("A mandatory job walk is scheduled for Wednesday, April 21, 2027 @ 12 noon."))
    assert not dd("The anticipated construction start is not later than May 31, 2027 and the deadline for completion is June 30, 2027.")
    assert dd("April 26, 2027 @ 11am Deadline for Requests for Information") == {("questions", "2027-04-26", "11:00")}


def test_ligatures_and_split_numbers_read_as_words():
    from app import attach as A
    assert A.plain({"pages": [{"n": 1, "text": "Non-collusion afﬁdavit, speciﬁcations"}]})["pages"][0]["text"] == "Non-collusion affidavit, specifications"
    assert "ninety (90) days after" in A.unwrap("no bidder may withdraw its bid for a period of ninety\n(90) days after the date set for the opening")


def test_an_addendum_lists_what_it_adds_and_an_old_date_is_caught():
    from app import docset as D, crosscheck as X
    q = [s["quote"] for s in D.statements([{"n": 1, "text": "ADDENDUM NO. 1\nBidders shall provide pricing for units to be installed at ground level.\nHallway skylight wells are not to be painted.\nAll other terms remain unchanged."}])]
    assert any("ground level" in s for s in q) and any("not to be painted" in s for s in q) and not any("remain unchanged" in s for s in q)
    d = lambda i, k, t: {"id": i, "name": i, "kind": k, "pages": [{"n": 1, "text": t}], "reviewed_at": None}
    c = D.compare([d("s", "solicitation", "Completion Date: June 13th, 2027"), d("Addendum 1.pdf", "amendment", "ADDENDUM NO. 1. The date for Substantial Completion of the Work is June 6, 2027.")], "")
    t = next(t for t in c["topics"] if t["topic"] == "finish_by"); v = next(s for s in t["says"] if "Jun 6" in s["value"])
    c = D.compare([d("s", "solicitation", "Completion Date: June 13th, 2027"), d("Addendum 1.pdf", "amendment", "ADDENDUM NO. 1. The date for Substantial Completion of the Work is June 6, 2027.")], "", decided={t["id"]: {"doc": v["doc"], "value": v["value"]}})
    f = X.review({"title": "t", "sections": [{"key": "technical", "title": "Technical Proposal", "body": "We will finish by June 13, 2027.", "included": True}], "answers": {}, "price_lines": [], "_controls": D.controls(c)}, {"items": []}, {}, "")
    assert any("still says June 13, 2027" in x["text"] for x in f)


def test_a_solicitation_with_no_due_date_found_is_never_fully_read():
    from app import attach as A; import fixtures_attachments as F
    a = A.analyze("Solicitation.pdf", "pdf", F.pdf([["REQUEST FOR PROPOSALS 12-27", "The Contractor shall replace the roof of Building 4 and remove all debris.", "Offerors shall provide two references with their proposal."]]), {"title": "Roof"}, "")
    assert a["status"] == "partly_read" and a["detail"]["no_due"] and "No due date" in a["detail"]["notes"][0]


def test_an_acknowledged_amendment_is_not_still_needed():
    """Readiness said "ready" while the package step still listed the acknowledged amendment as needed."""
    from app import package as PK
    req = {"items": [{"id": "amend_0001", "cat": "amendments", "text": "Amendment 0001 must be acknowledged with your offer.", "quote": "", "level": "required"}]}
    r = PK.rows({"acks": {"amendments": ["0001"]}}, req)[0]; assert r["settled"] and not r["next"] and "No signed copy" in r["detail"]
    r = PK.rows({"acks": {}}, req)[0]; assert not r["settled"]
