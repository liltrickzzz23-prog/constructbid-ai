"""Count reconciliation: every page's numbers come from app/buckets.py."""
from app import buckets as B

T = "2026-12-22"
def rec(k): return {"key": k}
ITEMS = [
    {"rec": rec("strong"), "due_date": "2026-12-28"},
    {"rec": rec("review"), "due_date": "2027-01-08"},
    {"rec": rec("weak"), "due_date": "2027-01-02"},
    {"rec": rec("outside"), "due_date": "2027-01-02"},
    {"rec": rec("strong"), "due_date": "2026-12-21"},             # deadline passed: closed, not a strong lead
    {"rec": rec("noloc"), "due_date": ""},
    {"rec": rec("sub"), "due_date": "2027-02-01"},
    {"rec": rec("strong"), "due_date": "2027-01-05", "status": "pursuing"},
    {"rec": rec("watch"), "due_date": "2027-01-05", "stage": {"cancelled": True}},
]

def test_every_record_is_in_exactly_one_list_and_totals_add_up():
    s = B.summary(ITEMS, T)
    assert s["all"] == len(ITEMS) == sum(s[k] for k in B.LABELS)
    assert (s["review"], s["notfit"], s["closed"], s["checkloc"], s["sub"], s["pursuing"]) == (2, 2, 2, 1, 1, 1)
    assert s["to_review_mix"] == {"strong": 1, "review": 1, "watch": 0, "blocker": 0}

def test_insights_open_count_excludes_not_a_fit_and_closed():
    s = B.summary(ITEMS, T)
    assert s["relevant_open"] == 5           # review 2 + checkloc 1 + sub 1 + pursuing 1; the old Insights count included not-a-fit
    assert s["relevant_open"] != s["all"] - s["closed"]

def test_status_overrides_base_bucket():
    d = {"rec": rec("weak"), "due_date": "2027-01-02", "status": "passed"}
    assert B.base_bucket(d, T) == "notfit" and B.bucket(d, T) == "passed"

def test_open_lead_groups_add_up_to_relevant_open():
    items = ITEMS + [
        {"rec": {"key": "blocker"}, "due_date": "2027-01-08"},
        {"rec": {"key": "strong", "assess": {"eligibility": "unconfirmed"}}, "due_date": "2027-01-08"},
        {"rec": {"key": "strong"}, "due_date": "2027-01-08", "stage": {"accepting": False}},
    ]
    s = B.summary(items, T)
    assert sum(s["open_groups"].values()) == s["relevant_open"]
    assert s["open_groups"] == {"actionable": 3, "uncertain": 2, "subcontract": 1, "blocked": 1, "in_progress": 1}
    assert s["actionable_needs_eligibility_check"] == 1
