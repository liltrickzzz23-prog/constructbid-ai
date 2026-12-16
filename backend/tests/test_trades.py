"""Trade matching uses only what the company listed and the notice's main work."""
from datetime import date, timedelta
from app import trades as T, recommend as REC

VA = {"naics": ["236220", "238220"], "services": ["HVAC", "renovation", "roofing"], "certifications": [], "regions": ["VA", "MD", "DC"], "bonding_capacity": 2_000_000}
D30 = (date.today() + timedelta(days=30)).isoformat()
OPEN = {"key": "solicitation", "label": "Open solicitation", "accepting": True, "open": True, "means": "Taking bids"}
FAA = {"title": "Mobile Asset Deployment Center (MADC) Fencing, Landscaping and Paving", "naics": "236220", "set_aside": "Small Business",
       "location": "NC", "pop_state": "NC", "due_date": D30, "stage": OPEN,
       "scope": "The Federal Aviation Administration (FAA) has a requirement for fencing, landscaping and paving for Mobile Asset Deployment Center (MADC) in Greensboro, NC."}

def test_the_faa_fencing_notice_is_not_a_trade_match_for_an_hvac_renovation_roofing_company():
    m = T.match(FAA, VA, FAA["scope"])
    assert m["score"] < 45 and m["role"] == "none"
    assert m["primary"] == ["fencing", "landscaping", "paving"]
    text = " ".join(t for _, t in m["evidence"])
    assert "None of this is among your services (HVAC, renovation, roofing)" in text
    assert "a shared code alone doesn't show the work matches" in text
    assert "Mentions your trade" not in text
    r = REC.recommend(FAA, VA)
    assert r["key"] == "weak" and r["trade"]["score"] < 45

def test_a_company_that_lists_those_trades_gets_the_match():
    co = dict(VA, services=["fencing", "landscaping", "paving"], regions=["NC"])
    m = T.match(FAA, co, FAA["scope"])
    assert m["score"] >= 90 and m["role"] == "prime"

def test_shared_broad_naics_alone_never_scores_high():
    m = T.match({"title": "Dredging of the north channel", "naics": "236220"}, VA)
    assert m["score"] <= 20

def test_trade_only_mentioned_in_the_text_is_a_subcontracting_lead():
    o = {"title": "Barracks Building 12 roof and window replacement", "naics": "236220"}
    hvac_only = dict(VA, services=["HVAC"], naics=["238220"])
    m = T.match(o, hvac_only, "Work also includes replacing two rooftop HVAC units and ductwork.")
    assert m["role"] == "sub" and "subcontracting" in m["evidence"][1][1]
    r = REC.recommend(dict(o, location="VA", pop_state="VA", due_date=D30, stage=OPEN), hvac_only, text="Work also includes replacing two rooftop HVAC units.")
    assert r["key"] == "sub" and r["label"] == "Subcontract lead"

def test_naics_code_alone_counts_but_asks_to_confirm():
    m = T.match({"title": "Restroom plumbing replacement", "naics": "238220"}, dict(VA, services=["HVAC"]))
    assert m["role"] == "prime" and any(k == "verify" and "comes from your NAICS code" in t for k, t in m["evidence"])

def test_recommendation_changes_as_soon_as_the_profile_changes():
    assert REC.recommend(FAA, VA)["key"] == "weak"
    after = REC.recommend(FAA, dict(VA, services=VA["services"] + ["paving", "fencing", "landscaping"], regions=["VA", "NC"]))
    assert after["key"] in ("strong", "review") and after["trade"]["score"] >= 90

def test_rooftop_units_are_hvac_not_roofing():
    assert "roofing" not in T.trades_in("Replace rooftop units") and "hvac" in T.trades_in("Replace rooftop units")
    assert "paving" not in T.trades_in("New picnic pavilion")

def test_roofing_work_filed_under_another_naics_still_reaches_a_roofing_company():
    from app.database import SessionLocal, PublicNotice
    from app import sync as SYNC
    se = SessionLocal()
    try:
        se.merge(PublicNotice(notice_id="tr-roof", naics="236220", active="Yes", data={"title": "Replace roof, Building 12", "psc_code": "Z2AA", "due_date": D30}))
        se.merge(PublicNotice(notice_id="tr-soft", naics="541511", active="Yes", data={"title": "Roofing inspection software", "psc_code": "7A21", "due_date": D30}))
        se.merge(PublicNotice(notice_id="tr-hvac", naics="236220", active="Yes", data={"title": "HVAC replacement", "psc_code": "Z2AA", "due_date": D30}))
        se.commit()
        got = {n["sam_notice_id"]: n for n in SYNC.candidate_notices(se, {"id": "x", "naics": ["238160"], "services": ["roofing"]})}
        assert "tr-roof" in got and got["tr-roof"]["_trade_match"]
        assert "tr-soft" not in got and "tr-hvac" not in got        # not construction / not their trade
    finally:
        se.query(PublicNotice).filter(PublicNotice.notice_id.in_(["tr-roof", "tr-soft", "tr-hvac"])).delete(); se.commit(); se.close()
