"""Cycle 7: what the second batch of real documents taught the reader. The wording is made up; the layouts are the ones that failed."""
from app import attach as A
X = lambda *t: {"pages": [{"n": i + 1, "text": s} for i, s in enumerate(t)]}
O = {"title": "Roof", "pop_state": "DE"}
def D(*t): return {(e["kind"], e["date"], e["time"]) for e in A.dates(X(*t), O)}

INVITE = """INVITATION TO BID
Sealed bids for Contract No. EX1002 - Example Generator Replacement,
will be received by the Example Office of Facilities, Division of Works
at 1 Example Blvd. South, Dover DE 19901, Example Building, until
11:00 AM, local time on Monday, June 30, 2025, at which time they will be opened. Any bids received after
the stated time will be returned unopened.
A MANDATORY Pre-Bid Meeting will be held at 11:00 AM on Monday, June 9, 2025, at the Example
Building for the purpose of establishing the listing of subcontractors and to answer questions. ATTENDANCE AT THIS MEETING IS A
PREREQUISITE FOR BIDDING ON THIS CONTRACT."""

def test_formal_invitation_has_its_due_date():
    d = D(INVITE); assert ("bid_deadline", "2025-06-30", "11:00") in d and ("pre_bid", "2025-06-09", "11:00") in d
    assert not [x for x in d if x[0] == "questions"]                     # "to answer questions" is not a question deadline

def test_schedule_with_labels_first_then_dates():
    t = "2.0 SCHEDULE\nIssue Date\nMandatory Pre-Proposal Conference/Site-Visit\nQuestion Deadline\nFinal Addendum Issuance\nProposal Due Date/Time\nMarch 30, 2026\nApril 8, 2026, at 11:30 AM PT\nApril 16, 2026, at 12:00 PM PT\nBy April 20, 2026\nApril 23, 2026, at 2:00 PM PT\nThe schedule may change without notice to anyone at all."
    d = D(t); assert ("bid_deadline", "2026-04-23", "14:00") in d and ("questions", "2026-04-16", "12:00") in d
    assert not [x for x in d if x[1] == "2026-03-30"]                    # the issue date is nobody's deadline

def test_schedule_that_does_not_pair_is_left_out():
    t = "SCHEDULE\nIssue Date\nQuestion Deadline\nProposal Due Date/Time\nMarch 30, 2026\nApril 16, 2026\nApril 20, 2026\nApril 23, 2026\nEverything else follows the instructions given in the sections below."
    assert D(t) == set()

def test_time_that_lost_its_am_or_pm_is_not_given():
    assert not [x for x in D("RFP DUE DATE/TIME:\nApril 23, 2026, at 2:00M Pacific Time (PT) via the electronic portal named in this request.") if x[2] == "02:00"]

def test_wrong_weekday_is_pointed_out():
    e = [e for e in A.dates(X("A MANDATORY Pre-Bid Meeting will be held on Wednesday, September 10, 2026 at 1:00pm local time at the example campus building."), O) if e["kind"] == "pre_bid"][0]
    assert "Thursday" in e["confirm"] and e["status"] == "unresolved"
    e = [e for e in A.dates(X("A MANDATORY Pre-Bid Meeting will be held on Thursday, September 10, 2026 at 1:00pm local time at the example campus building."), O) if e["kind"] == "pre_bid"][0]
    assert "Thursday" not in (e.get("confirm") or "")

def test_other_until_dates_are_not_the_due_date():
    assert not [x for x in D("Bids received may not be withdrawn until August 30, 2025 by any bidder who has submitted one.") if x[0] == "bid_deadline"]
    assert not [x for x in D("Proposals will be received at the office named above. Questions will be accepted until 5:00 PM on June 3, 2025 by email only.") if x[0] == "bid_deadline"]

def test_wording_a_bidder_is_thrown_out_over():
    f = {x["cat"] for x in A.findings(X(INVITE, "Change Orders will be denied if they are based upon tariffs or inflation, and the bidder shall include them in the bid.\nEach Bidder shall submit with the bid the Affidavit of Contractor Qualifications.\nProposers are strictly prohibited from communicating with any other employee about this request.\nProvide the names of the Project Manager and Superintendent for this work.\nSubstantial Completion: December 31, 2025."), O, "")}
    assert {"attend", "late", "no_extras", "affidavit", "contact", "name_people", "finish_by"} <= f

def test_received_on_a_day_is_the_due_date():
    d = D("Sealed bids for Contract No. 2-26-53, will be received by the Example School\nDistrict on April 6, 2026 at 11:00am at the Example Office, 1 Example Road, in the Conference Room, at which time they will be opened.")
    assert ("bid_deadline", "2026-04-06", "11:00") in d

def test_limits_and_enclosures_are_listed():
    f = {x["cat"] for x in A.findings(X("Commercial General Liability Insurance\n$1,000,000 per occurrence/ $2,000,000 aggregate.\n\u2022 Attach at least three references.\nPercent mark-up SHALL NOT exceed 10% on any material.\nThe price proposed shall be considered firm and cannot be altered after receipt."), O, "")}
    assert {"limits", "enclose", "markup", "firm"} <= f


def test_a_saved_recompete_list_drops_contracts_that_have_ended():
    from datetime import date
    from app.main import still_ending
    r = still_ending([{"end_date": "2026-12-28", "days_out": 3}, {"end_date": "2027-01-09", "days_out": 15}, {"end_date": None}], date(2026, 12, 30))
    assert [(x["end_date"], x["days_out"]) for x in r] == [("2027-01-09", 10)]
