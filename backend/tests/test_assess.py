"""The second-stage assessment on real notices from Mac's walkthrough (all posted before Dec 22, so outside the
benchmark holdout). Text excerpts are quoted from the notices on SAM.gov."""
from datetime import date
from app import assess as A

TODAY = date(2026, 12, 22)
CO = {"naics": ["236220", "238220", "238160"], "services": ["HVAC", "commercial renovation", "HVAC installation", "roof replacement", "roofing"],
      "regions": ["VA", "MD", "DC"], "certifications": [], "bonding_capacity": 2_000_000}

DSCR = ("This acquisition is set-aside for 100% small businesses. The North American Industry Classification System (NAICS) Code is 238150 "
        "(Roofing Contractors). The small business size standard is $19M. Department of Labor Wage Determination based on location of the service "
        "provided (Chesterfield County, VA). Partial proposals will not be accepted. In order for an offer to be considered for award, the contractor "
        "must own, possess, or otherwise control a bona fide place of business from which mobilization occurs within 120 miles of DSCR. A bona fide place "
        "of business refers to a location where the offeror regularly maintains an office with at least one full-time employee. Past performance will be "
        "considered a part of Technical Acceptability, and the Contracting Officer will pull contractor data from CPARS and SPRS. A site visit will be held "
        "12/03/2026 @1000. See p.46 of SOW for map for location of DSCR Building 70. Questions are due on December 8, 2026, end of day.")
DSCR_O = {"title": "DSCR Building 70 Roof Replacement", "naics": "238160", "psc_code": "Z2FZ", "set_aside": "Small Business", "pop_city": "Richmond", "pop_state": "VA",
          "resource_links": [], "days": 6}
REC_STRONG = {"key": "strong", "label": "Strong fit", "rank": 0, "trade": {"score": 100}, "geo": {"class": "in_area", "state": "VA", "source": "sam"},
              "blocker": {"kind": "verify", "text": "No value is published, so the job size can't be checked against your bonding", "source": "missing"},
              "value": {"kind": "unknown"}, "eligibility": {"state": "verify"}, "headline": "Main work (from the title): roofing."}

def test_dscr_roof_requirements_found_with_their_sentences():
    r = A.assess(DSCR_O, CO, dict(REC_STRONG), pub={"requirements": [], "documents": []}, text=DSCR, today=TODAY)
    a = r["assess"]
    assert r["key"] == "strong"                                  # trade, place and set-aside fit: the label stays, with checks attached
    texts = " | ".join(c["text"] for c in a["checks"])
    assert "within 120 miles of DSCR" in texts and "Eligibility unconfirmed" in texts and "isn't in your profile" in texts
    assert r["assess"]["eligibility"] == "unconfirmed"
    assert "site visit was Dec 3" in texts and "doesn't say attendance was required" in texts
    assert "questions deadline (Dec 8) has passed" in texts
    assert "probably a typo" in texts and "238160" in texts       # 238150 in the text, but it names Roofing Contractors
    assert "size standard" in texts and "not on a certification" in texts
    assert "statement of work" in texts                            # SOW referenced, no attachment available
    assert r["blocker"]["kind"] == "concern" and "120 miles" in r["blocker"]["text"]
    assert r["headline"].startswith("Roof replacement in Richmond, VA, in your service area. Small business set-aside.")
    assert a["must_confirm"] and a["preliminary"] is False
    q = next(c for c in a["checks"] if "120 miles" in c["text"])
    assert "bona fide place of business" in q["quote"]

def test_preliminary_until_the_notice_is_read():
    r = A.assess(DSCR_O, CO, dict(REC_STRONG), pub=None, text=DSCR, today=TODAY)
    assert r["assess"]["preliminary"] is True
    assert any("preliminary" in c["text"] for c in r["assess"]["checks"])

def test_ac_unit_rental_is_not_hvac_installation():
    o = {"title": "Rental of 70 Ton Ac Unit with Heaters", "naics": "532490", "psc_code": "W041", "pop_state": "VA", "resource_links": []}
    r = A.assess(o, CO, dict(REC_STRONG, trade={"score": 95}), text="Contractor shall provide rental of one 70 ton AC unit with heaters.", today=TODAY)
    assert r["assess"]["scope"]["kind"] == "rental"
    assert r["key"] == "weak"                                    # rental, and 532490 is not one of the company's codes
    assert "Equipment rental, not construction" in r["blocker"]["text"]
    # With the same NAICS as the company, it is kept for review rather than dropped.
    r2 = A.assess(dict(o, naics="238220"), CO, dict(REC_STRONG), text="", today=TODAY)
    assert r2["key"] == "review"
    # A contractor who says it takes rental work keeps it.
    r3 = A.assess(o, dict(CO, work_types=["construction", "rental"]), dict(REC_STRONG), text="", today=TODAY)
    assert r3["key"] == "strong"

NIH = ("BONDING CAPACITY Offerors competing for an unrestricted/full-and-open award shall provide evidence from their surety demonstrating, at a minimum, "
       "bonding capacity of: $100 million for a single project; and $300 million aggregate bonding capacity. Offerors competing for an award under a small "
       "business reserve shall provide evidence from their surety demonstrating, at a minimum, bonding capacity of: $3 million for a single project; and "
       "$10 million aggregate bonding capacity. SITE VISITS The Government anticipates conducting two organized site-visit sessions for the seed project on "
       "November 9, 2026.")
def test_nih_macc_bonding_minimum_exceeds_profile():
    o = {"title": "NIH MULTIPLE-AWARD CONSTRUCTION CONTRACT (MACC) FOR GENERAL CONSTRUCTION SERVICES", "naics": "236220", "psc_code": "Y1JZ",
         "set_aside": "Full & Open", "pop_state": "MD", "resource_links": []}
    b = A.bonding_requirements(NIH)
    assert {(x["track"], x["single"], x["aggregate"]) for x in b} == {("unrestricted", 100e6, 300e6), ("small", 3e6, 10e6)}
    r = A.assess(o, CO, dict(REC_STRONG, geo={"class": "in_area", "state": "MD", "source": "sam"}), pub={"requirements": [], "documents": []}, text=NIH, today=TODAY)
    assert r["key"] == "blocker"
    assert "$3M single project" in r["blocker"]["text"] and "$2M" in r["blocker"]["text"]
    # A $5M company clears the small business track.
    r2 = A.assess(o, dict(CO, bonding_capacity=5e6), dict(REC_STRONG), pub={"requirements": [], "documents": []}, text=NIH, today=TODAY)
    assert r2["key"] == "strong" and any(c["dim"] == "size" and c["status"] == "ok" for c in r2["assess"]["checks"])

def test_ai_claims_checked_against_text():
    pub = {"requirements": [{"category": "other", "text": "Place of business within 120 miles", "quote": "bona fide place of business from which mobilization occurs within 120 miles of DSCR"},
                            {"category": "bonding", "text": "Payment and performance bonds required", "quote": "Performance and payment bonds are required at 100 percent"}],
           "documents": []}
    r = A.assess(DSCR_O, CO, dict(REC_STRONG), pub=pub, text=DSCR, today=TODAY)
    v = {c["text"]: c["verified"] for c in r["assess"]["ai_claims"]}
    assert v["Place of business within 120 miles"] is True and v["Payment and performance bonds required"] is False
    assert any("could not be matched" in c["text"] for c in r["assess"]["checks"])

def test_mandatory_past_site_visit_is_a_blocker_and_sole_source_is_not_a_lead():
    t = "A mandatory pre-bid site visit will be held on November 3, 2026. Attendance is mandatory."
    o = {"title": "Replace Chiller Building 5", "naics": "238220", "psc_code": "Z2JZ", "pop_state": "VA", "resource_links": []}
    r = A.assess(o, CO, dict(REC_STRONG), pub={"requirements": [], "documents": []}, text=t, today=TODAY)
    assert r["key"] == "blocker" and "mandatory site visit" in r["blocker"]["text"]
    q = r["assess"]["brief"]["qualify"]; assert q["state"] == "unconfirmed" and q["word"] == "Only if you attended"   # we can't know whether they went
    s = A.assess(o, CO, dict(REC_STRONG), text="The agency intends to award a sole-source contract to ABC Mechanical.", today=TODAY)
    assert s["key"] == "weak"

def test_scope_classes():
    assert A.scope_of({"title": "A-E Services for Roof Design", "psc_code": "C219"})["kind"] == "design"
    assert A.scope_of({"title": "Purchase of RTU units", "psc_code": "4120"})["kind"] == "supply"
    assert A.scope_of({"title": "Repair HVAC Building 12", "psc_code": "J041"})["kind"] == "equipment_service"
    assert A.scope_of({"title": "Construct Fire Station", "psc_code": "Y1JZ"})["kind"] == "construction"
    assert A.scope_of({"title": "Annual preventive maintenance of boilers", "psc_code": "J045"})["kind"] == "maintenance_service"
    assert A.scope_of({"title": "Design-Build Support Facility", "psc_code": ""})["kind"] == "construction"

def test_clause_text_and_task_order_wording_are_not_bid_restrictions():
    clause = ("(3) Contracts that have been awarded on a sole-source basis in accordance with subpart 19.8. (End of clause) "
              "Task orders may be competed among all eligible MACC holders or restricted to eligible small business MACC holders.")
    assert A.flags(clause) == []
    assert [x["kind"] for x in A.flags("The Government intends to award a sole-source contract to Acme LLC under FAR 6.302-1.")] == ["sole_source"]
    assert [x["kind"] for x in A.flags("This requirement is limited to current MATOC holders.")] == ["holders"]
    assert [x["kind"] for x in A.flags("THIS IS A NOTICE OF INTENT TO AWARD and is not a request for quotes.")] == ["sole_source"]

def test_intent_with_far_citation_in_same_sentence():
    t = "The Government intends to award a sole-source contract to Acme LLC under the authority of FAR 6.302-1, only one responsible source"
    assert [x["kind"] for x in A.flags(t)] == ["sole_source"]

def test_competitive_single_award_is_not_sole_source():
    t = "This is a full and open, competitive acquisition. The government intends to award to one (1) responsive, responsible offeror."
    assert A.flags(t) == []
    assert [x["kind"] for x in A.flags("The agency intends to award on a sole source basis to Acme LLC.")] == ["sole_source"]

def test_sources_sought_market_research_is_not_sole_source():
    t = ("This notice is for market research purposes only and is not a request for proposals (RFP) and does not constitute a "
         "solicitation nor does it restrict the Government as to the ultimate acquisition approach.")
    assert A.flags(t) == []


def test_distance_rule_never_reads_as_met():
    r = A.assess(DSCR_O, dict(CO, business_zip="22801"), dict(REC_STRONG), pub={"requirements": [], "documents": []}, text=DSCR, today=TODAY)
    t = next(c["text"] for c in r["assess"]["checks"] if "120 miles" in c["text"])
    assert t.startswith("Eligibility unconfirmed") and "22801" in t and "confirm the distance yourself" in t
    assert r["assess"]["eligibility"] == "unconfirmed"
    assert r["assess"]["next_step"] in r["headline"] and r["assess"]["brief"]["qualify"]["state"] == "unconfirmed"
    assert not any(c["status"] == "ok" and "miles" in c["text"] for c in r["assess"]["checks"])

def test_next_action_follows_the_company_stage():
    import app.main as M
    o = {**DSCR_O, "status": "pursuing", "due_date": "2026-12-28", "_text": DSCR}
    r = M.rec_for(o, CO)
    assert "Decide" not in r["next"] and "checklist" in r["next"]

def test_eligibility_unconfirmed_only_for_real_requirements():
    o = {"title": "Replace Chiller Building 5", "naics": "238220", "psc_code": "Z2JZ", "pop_state": "VA", "set_aside": "Small Business", "resource_links": []}
    pub = {"requirements": [], "documents": []}
    # A set-aside with the company's own "we are small" answer and no value published: no eligibility question left.
    r = A.assess(o, dict(CO, small_business=True), dict(REC_STRONG), pub=pub, text="Replace the chiller.", today=TODAY)
    assert r["assess"]["eligibility"] == "no_known_barrier"
    # Without that answer the size status is a real open question.
    r = A.assess(o, CO, dict(REC_STRONG), pub=pub, text="Replace the chiller.", today=TODAY)
    assert r["assess"]["eligibility"] == "unconfirmed"
    # Full and open with no value published: still no eligibility question (missing value is information, not eligibility).
    r = A.assess(dict(o, set_aside="Full & Open"), CO, dict(REC_STRONG), pub=pub, text="Replace the chiller.", today=TODAY)
    assert r["assess"]["eligibility"] == "no_known_barrier"
    # The profile says not small: blocked.
    r = A.assess(o, dict(CO, small_business=False), dict(REC_STRONG), pub=pub, text="Replace the chiller.", today=TODAY)
    assert r["assess"]["eligibility"] == "blocked"

def test_contract_checklist_for_dscr_roof():
    from app import checklist as CL
    pub = {"requirements": [{"category": "submission_instructions", "text": "Partial proposals will not be accepted.", "quote": "Partial proposals will not be accepted."},
                            {"category": "insurance", "text": "Carry $5M umbrella", "quote": "umbrella policy of five million"}], "documents": []}
    o = dict(DSCR_O, due_date="2026-12-28", deadline_raw="2026-12-28T23:59:00-05:00")
    r = A.assess(o, CO, dict(REC_STRONG), pub=pub, text=DSCR + " Partial proposals will not be accepted.", today=TODAY)
    items = CL.build(o, CO, r, pub, today=TODAY)
    t = [i["text"] for i in items]
    keys = [i["key"] for i in items]
    assert keys[0] == "read" and keys[-1] == "submit"
    assert any("statement of work" in x for x in t)
    assert any("questions deadline was Dec 8" in x for x in t) and any("site visit was Dec 3" in x for x in t)
    assert any(x.startswith("Confirm your place of business is within 120 miles of DSCR") for x in t)
    assert any("size standard for NAICS 238160" in x for x in t)
    assert any("which NAICS code applies" in x for x in t)
    assert any(x.startswith("How to submit: Partial proposals") for x in t)
    assert not any(x.startswith("Insurance") for x in t)          # its quote isn't in the notice, so it isn't trusted
    assert "Submit by Dec 28 at 23:59" in t[-1]
    assert all(i["source"] in ("verified", "notice_text", "calculated", "ai", "missing") for i in items)
    saved = [dict(i, done=True) for i in items[:3]]
    assert all(s["key"] not in {x["key"] for x in saved} for s in CL.merge(saved, items))

def test_checklist_endpoint_builds_from_the_contract(tmp_path):
    import app.main as M
    from fastapi.testclient import TestClient
    c = TestClient(M.app)
    tok = c.post("/api/signup", json={"email": "cl-test@example.com", "password": "test-pass-1", "company_name": "CL Co"}).json()["token"]
    h = {"Authorization": "Bearer " + tok}
    o = c.post("/api/opportunities", headers=h, json={"title": "Replace Chiller", "agency": "VA", "naics": "238220", "location": "VA",
               "due_date": "2027-03-01", "value": 0, "set_aside": "None", "scope": "x"}).json()
    d = c.get(f"/api/opportunities/{o['id']}/checklist", headers=h).json()
    assert d["items"][0]["key"] == "read" and d["items"][-1]["key"] == "submit" and d["suggested"] == []
    c.put(f"/api/opportunities/{o['id']}/checklist", headers=h, json={"items": [dict(d["items"][0], done=True)]})
    d2 = c.get(f"/api/opportunities/{o['id']}/checklist", headers=h).json()
    assert d2["items"][0]["done"] is True and d2["items"][0]["source"] and len(d2["suggested"]) == len(d["items"]) - 1


def test_zip_distance_is_labeled_approximate_and_never_settles_eligibility():
    o = dict(DSCR_O, pop_zip="23297")
    far = A.assess(o, dict(CO, business_zip="22801"), dict(REC_STRONG), pub={"requirements": [], "documents": []}, text=DSCR, today=TODAY)
    t = next(c["text"] for c in far["assess"]["checks"] if "120 miles" in c["text"])
    assert "straight line between ZIP areas (approximate, not a driving distance)" in t and "about 102 miles" in t and "confirm it yourself" in t
    assert far["assess"]["eligibility"] == "unconfirmed"
    near = A.assess(o, dict(CO, business_zip="23666"), dict(REC_STRONG), pub={"requirements": [], "documents": []}, text=DSCR, today=TODAY)
    tn = next(c["text"] for c in near["assess"]["checks"] if "120 miles" in c["text"])
    assert "looks within the limit" in tn and near["assess"]["eligibility"] == "unconfirmed"
    assert near["key"] == REC_STRONG["key"]     # an approximate distance never changes the rating

def test_travel_radius_check():
    o = dict(DSCR_O, pop_zip="23297")
    r = A.assess(o, dict(CO, business_zip="22801", max_travel_miles=50), dict(REC_STRONG), pub={"requirements": [], "documents": []}, text=DSCR, today=TODAY)
    t = [c for c in r["assess"]["checks"] if c["dim"] == "travel"][0]
    assert t["status"] == "check" and "Beyond your radius" in t["text"] and "approximate" in t["text"]

def test_dimensions_keep_missing_value_out_of_eligibility():
    r = A.assess(DSCR_O, CO, dict(REC_STRONG), pub={"requirements": [], "documents": []}, text=DSCR, today=TODAY)
    d = {x["key"]: x for x in r["assess"]["dimensions"]}
    assert [x["key"] for x in r["assess"]["dimensions"]] == ["trade", "formal", "geographic", "bonding", "financial", "info", "readiness"]
    assert d["financial"]["status"] == "unknown" and any("not a reason you can't bid" in i for i in d["financial"]["items"])
    assert d["geographic"]["status"] == "check"        # the distance rule
    assert d["trade"]["status"] == "ok"                # a trade match ...
    assert d["formal"]["status"] != "ok" or "Small Business" not in (DSCR_O.get("set_aside") or "")   # ... says nothing about eligibility


def test_distance_questions_are_not_rules():
    q = ("Are there concerns by prime contractors on the availability of skilled construction labor? Are there large-scale construction projects "
         "in the area (over $15M, within 50 miles of Watervliet, New York) which could impact availability of skilled labor for this project?")
    assert A.distance_limits(q) == []
    r = A.distance_limits("For an offer to be considered for award, the contractor must own, possess, or otherwise control a bona fide place of business "
                          "from which mobilization occurs within 125 miles of Defense Supply Center Richmond.")
    assert r and r[0]["miles"] == 125 and r[0]["mandatory"]
