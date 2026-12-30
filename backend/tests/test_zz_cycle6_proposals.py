"""Cycle 6: proposals that answer the solicitation's conditions with the contractor's own plan, and never invent one."""
import os, sys
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_c6.db")
HERE = os.path.dirname(__file__); sys.path[:0] = [HERE, os.path.join(HERE, "..", "qa")]
import pytest
from four_scenarios_data import CASES, ELEC_ANS
from fixtures_solicitations import CONFLICT_RFP_TEXT, RENO_RFP_TEXT, ROOF_RFP_TEXT, ELEC_RFP_TEXT, SROOF_RFP_TEXT, BOILER_RFP_TEXT, HVAC_RFQ_TEXT
from app import propgen as G, consistency as CK
R = lambda k: G.requirement_items(CASES[k]["opp"], CASES[k]["company"], {}, CASES[k]["text"])
def D(key, k, ans): return G.draft(key, key, R(k), CASES[k]["company"], ans, {"past_performance": [{**p, "id": f"pp-{i}"} for i, p in enumerate(CASES[k]["pp"])]}, {}, CASES[k]["price"], "Agency")[0]

def test_each_condition_gets_the_contractors_answer_beside_it():
    t = D("understanding", "two_part", ELEC_ANS); line = next(x for x in t.split("\n") if x.startswith("- Occupied building")); assert "The building will remain occupied." in line and "Our plan: We will feed critical loads" in line
def test_nothing_is_written_when_nothing_was_answered():
    t = D("understanding", "two_part", {}); assert "Our plan" not in t and "how we will meet them" not in t and "The risks we see" not in t
    c = D("cover", "two_part", {}); assert "Why this offer" not in c
def test_questions_come_from_this_solicitation():
    q = {x["id"]: x["q"] for x in G.job_questions("understanding", R("renovation"))}; assert {"plan_occupied", "plan_hours", "plan_access", "plan_phasing", "risks"} <= set(q) and "after 6:00 p.m." in q["plan_hours"]
    assert "plan_occupied" not in {x["id"] for x in G.job_questions("understanding", R("quote"))}
def test_past_work_says_how_it_compares_only_when_told():
    assert "How it compares" not in D("past_performance", "small_roof", {}); assert "- How it compares with this project: Same membrane." in D("past_performance", "small_roof", {"rel_pp0": "same membrane"})
def test_the_advice_names_real_gaps_and_stops_when_they_are_filled():
    r = R("small_roof"); a = CASES["small_roof"]["answers"]; assert any("occupied building" in x for x in G.stronger("understanding", r, {})) and not G.stronger("understanding", r, a)
    assert any("12,400" in x for x in G.stronger("technical", r, a)) and any("4 steps" in x or "3 steps" in x for x in G.stronger("technical", r, {"approach": "demo; frame; paint"}))
def test_a_solicitation_that_contradicts_itself_is_reported():
    k = {x[0] for x in CK.notice_conflicts(CONFLICT_RFP_TEXT)}; assert k == {"period of performance", "offer validity", "page limit"}
@pytest.mark.parametrize("t", [RENO_RFP_TEXT, ROOF_RFP_TEXT, ELEC_RFP_TEXT, SROOF_RFP_TEXT, BOILER_RFP_TEXT, HVAC_RFQ_TEXT, "The technical proposal shall not exceed 10 pages. The price proposal shall not exceed 5 pages."])
def test_and_an_ordinary_one_is_not(t): assert CK.notice_conflicts(t) == []
def test_restating_the_solicitations_days_is_not_a_mismatch():
    r = R("conflict"); p = {"answers": {"duration": "88"}, "_notice": CONFLICT_RFP_TEXT, "sections": [{"key": "understanding", "title": "U", "body": "- All work, including final cleaning, shall be complete within 90 calendar days after notice to proceed."}, {"key": "schedule", "title": "Schedule", "body": "We will complete the work within 95 calendar days."}]}
    t = [c["text"] for c in CK.checks(p, r, {})]; assert not any("“U” says 90" in x for x in t) and any("says 95 days" in x for x in t)
def test_a_past_result_in_the_contractors_words_is_theirs_and_a_promise_is_not():
    a = {"why_us": "we replaced a lineup in 2024 and restored both outages on time"}
    assert all(f["supported"] for f in G.claim_check("- We replaced a lineup in 2024 and restored both outages on time.", {}, "", a) if f["kind"] == "schedule")
    assert any(not f["supported"] for f in G.claim_check("We will finish on time.", {}, "", a) if f["kind"] == "schedule")
def test_no_empty_forms_section_when_the_notice_names_none(): assert not next(s for s in G.plan(R("conflict")) if s["key"] == "acknowledgments")["included"] and next(s for s in G.plan(R("small_roof")) if s["key"] == "acknowledgments")["included"]
def test_past_work_is_read_before_the_price():
    k = [s["key"] for s in G.plan(R("small_roof"), {"sections_required": []}) if s["included"]]; assert "past_performance" in k and k.index("past_performance") < k.index("pricing")
def test_work_to_be_done_is_never_answered_by_past_work():
    r = R("renovation"); a = CASES["renovation"]["answers"]; secs = [{"key": k, "title": k, "included": True, "body": D(k, "renovation", a)} for k in ("technical", "understanding", "past_performance", "schedule", "safety", "pricing")]
    w = {q[:40]: t for _, q, t, _ in G.matrix(r, secs)}; t = next(v for k, v in w.items() if "demolish interior" in k); assert t == "technical", w
