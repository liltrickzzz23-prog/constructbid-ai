"""The single recommendation every screen and email uses."""
from datetime import date, timedelta
from app import recommend as REC

CO = {"naics": ["236220", "238220"], "services": ["HVAC", "renovation"], "certifications": ["Small Business"], "regions": ["VA", "MD", "DC"], "bonding_capacity": 2_000_000}
D30 = (date.today() + timedelta(days=30)).isoformat()
STRONG = ["✓ NAICS 236220 — exact match", "✓ Small business", "✓ Good: hvac, renovation, boiler, chiller"]
OPEN = {"key": "solicitation", "label": "Open solicitation", "accepting": True, "open": True, "means": "Taking bids"}
PRESOL = {"key": "presolicitation", "label": "Presolicitation", "accepting": False, "open": True, "means": "Not taking bids yet"}

def opp(**k):
    o = {"title": "HVAC renovation, Building 4", "naics": "236220", "set_aside": "Small Business", "due_date": D30, "location": "VA", "pop_state": "VA",
         "value": 0, "reasons": STRONG, "stage": OPEN}
    o.update(k); return o

def test_in_area_trade_match_is_a_strong_fit_and_missing_value_is_only_to_check():
    r = REC.recommend(opp(), CO)
    assert r["key"] == "strong" and r["label"] == "Strong fit"
    assert any(e["kind"] == "verify" and "No value is published" in e["text"] for e in r["evidence"])
    assert r["value"]["kind"] == "unknown" and r["deadline"]["kind"] == "bid"

def test_overseas_work_is_outside_the_service_area_never_a_strong_fit():
    r = REC.recommend(opp(location="", pop_state="", pop_country="ITA", title="Aviano AB ordering agreement"), CO)
    assert r["key"] == "outside" and "Italy" in r["blocker"]["text"]
    # Location only in the AI reading of the notice text
    pub = {"summary": {"where": "Aviano Air Base, Italy"}, "requirements": []}
    r2 = REC.recommend(opp(location="", pop_state=""), CO, pub)
    assert r2["key"] == "outside" and r2["geo"]["source"] == "ai"

def test_other_states_are_outside_and_neighbors_are_worth_reviewing():
    assert REC.recommend(opp(location="CA", pop_state="CA"), CO)["key"] == "outside"
    r = REC.recommend(opp(location="WV", pop_state="WV"), CO)
    assert r["key"] == "outside" and "next to your service area" in r["headline"]

def test_unknown_location_is_flagged_and_keeps_it_from_strong():
    r = REC.recommend(opp(location="", pop_state=""), CO)
    assert r["key"] == "noloc" and any("Place of performance isn't published" in e["text"] for e in r["evidence"])

def test_restricted_set_aside_needs_verification_unless_the_certification_list_is_confirmed():
    r = REC.recommend(opp(set_aside="SDVOSB"), CO)          # a missing certification doesn't prove the company lacks it
    assert r["key"] == "blocker" and r["eligibility"]["state"] == "verify" and "If you hold it" in r["blocker"]["text"]
    assert "Confirm whether you hold SDVOSB" in r["next"]
    r = REC.recommend(opp(set_aside="SDVOSB"), dict(CO, certs_confirmed=True))
    assert r["key"] == "ineligible" and r["eligibility"]["state"] == "ineligible"
    assert REC.recommend(opp(set_aside="SDVOSB"), dict(CO, certifications=["SDVOSB"]))["key"] == "strong"
    r = REC.recommend(opp(set_aside="Total Small Business"), dict(CO, certifications=[]))
    assert r["key"] == "strong" and any("size standard" in e["text"] for e in r["evidence"])

def test_nih_bonding_tier_is_a_potential_blocker_and_the_vehicle_ceiling_is_not_the_job_size():
    pub = {"summary": {"where": "Bethesda, MD 20892"}, "requirements": [
        {"category": "magnitude", "text": "Aggregate ceiling of $3 billion across all task orders", "quote": "aggregate ceiling of $3,000,000,000 for all task orders"},
        {"category": "magnitude", "text": "Individual task orders up to $800 million", "quote": "individual task orders not to exceed $800,000,000"},
        {"category": "bonding", "text": "Unrestricted offerors need at least $100 million single-project bonding", "quote": "$100 million for a single project; and $300 million aggregate bonding capacity"},
        {"category": "bonding", "text": "Small business reserve offerors need at least $10 million aggregate bonding capacity", "quote": "$3 million for a single project; and $10 million aggregate bonding capacity"},
        {"category": "bonding", "text": "Small business reserve offerors need at least $3 million single-project bonding", "quote": "$3 million for a single project; and $10 million aggregate bonding capacity"}]}
    r = REC.recommend(opp(title="NIH Multiple-Award Construction Contract (MACC)", location="", pop_state="", set_aside=""), CO, pub,
                      {"verdict": "Probably not a fit", "headline": "bonding"})
    assert r["key"] == "blocker" and "at least $3M (its lowest tier)" in r["blocker"]["text"] and r["blocker"]["source"] == "ai" and r["blocker"]["quote"]
    assert REC.recommend(opp(title="NIH MACC", set_aside=""), dict(CO, bonding_capacity=5_000_000), pub)["key"] != "blocker"   # $5M covers the small business tier
    assert r["value"]["kind"] == "task_order_ceiling" and "$3B" not in r["value"]["text"]
    assert r["value"]["note"].startswith("This is a contract vehicle")
    assert any("$3B total ceiling" in e["text"] and "not the size of one job" in e["text"] for e in r["evidence"])
    assert r["geo"]["state"] == "MD" and r["geo"]["source"] == "ai"

def test_maine_range_shows_the_whole_range_and_presolicitation_date_is_not_a_bid_deadline():
    pub = {"requirements": [{"category": "magnitude", "text": "Estimated between $6 million and $10 million", "quote": "magnitude of construction is between $6,000,000 and $10,000,000"}]}
    r = REC.recommend(opp(stage=PRESOL, location="ME", pop_state="ME"), dict(CO, regions=["ME"], bonding_capacity=20_000_000), pub)
    assert r["value"]["kind"] == "range" and r["value"]["text"] == "$6M to $10M"
    assert r["key"] == "watch" and r["deadline"]["kind"] == "response" and "not a bid deadline" in r["deadline"]["note"]
    r2 = REC.recommend(opp(stage=PRESOL, location="ME", pop_state="ME"), dict(CO, regions=["ME"]), pub)
    assert r2["key"] == "blocker" and "above your $2M bonding capacity" in r2["blocker"]["text"]

def test_ai_concerns_without_evidence_stay_items_to_check_not_a_verdict():
    r = REC.recommend(opp(), CO, None, {"verdict": "Probably not a fit", "headline": "Scope looks larger than your past work"})
    assert r["key"] == "strong" and any(e["kind"] == "verify" and "AI review raised concerns" in e["text"] for e in r["evidence"])

def test_closed_and_weak_matches():
    assert REC.recommend(opp(due_date=(date.today() - timedelta(days=2)).isoformat()), CO)["key"] == "closed"
    assert REC.recommend(opp(title="Grounds maintenance and mowing", naics="561730"), CO)["key"] == "weak"

def test_sorting_puts_the_best_recommendation_first():
    rows = [{"rec": REC.recommend(opp(location="CA", pop_state="CA"), CO), "due_date": D30}, {"rec": REC.recommend(opp(), CO), "due_date": D30},
            {"rec": REC.recommend(opp(set_aside="SDVOSB"), dict(CO, certs_confirmed=True)), "due_date": D30}, {"rec": REC.recommend(opp(set_aside="SDVOSB"), CO), "due_date": D30}]
    assert [r["rec"]["key"] for r in sorted(rows, key=REC.sort_key)] == ["strong", "blocker", "outside", "ineligible"]


def test_mandatory_site_visit_with_closed_registration_is_a_potential_blocker():
    soon = date.today() + timedelta(days=1); gone = date.today() - timedelta(days=13)
    pub = {"key_dates": [{"label": "Deadline to respond for bid walk email confirmation", "date": gone.strftime("%B %-d, %Y")},
                         {"label": "Mandatory bid walk (as amended)", "date": soon.strftime("%B %-d, %Y") + " at 12:00PM EST"}], "requirements": []}
    r = REC.recommend(opp(location="MD", pop_state="MD"), CO, pub)
    assert r["key"] == "blocker" and "registration for it closed" in r["blocker"]["text"] and "site visit" in r["next"]
    pub["key_dates"] = pub["key_dates"][1:]
    r = REC.recommend(opp(location="MD", pop_state="MD"), CO, pub)
    assert r["key"] == "review" and "tomorrow" in r["blocker"]["text"] and r["next"].startswith("Attend the mandatory site visit")


def test_place_named_in_the_title_counts_when_sam_gov_left_it_blank():
    r = REC.recommend(opp(title="HVAC renovation, Greensboro, North Carolina", location="", pop_state=""), CO)
    assert r["key"] == "outside" and r["geo"]["state"] == "NC" and r["geo"]["source"] == "title"      # NC borders VA: next to the area is still outside it
    assert "named in the notice title" in r["blocker"]["text"]
    assert REC.recommend(opp(title="HVAC renovation, Texas", location="", pop_state=""), CO)["key"] == "outside"
    assert REC.recommend(opp(location="", pop_state="", pop_zip="22801"), CO)["geo"] == {"class": "in_area", "state": "VA", "country": None, "source": "zip", "states": None}

def test_contracting_office_address_is_never_the_place_of_work():
    r = REC.recommend(opp(location="", pop_state="", agency="Dept of the Air Force.FA5682 31 CONS ITALY"), CO)
    assert r["geo"]["country"] is None and r["key"] == "noloc"
    assert any("contracting office is overseas" in e["text"] for e in r["evidence"])
