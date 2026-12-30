"""Cycle 7: several documents for one job, and reading real-looking bid packages. Every document here is fictional."""
import os, sys, uuid
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_c7d.db"); os.environ.setdefault("DISABLE_SCHEDULER", "1")
sys.path.insert(0, os.path.dirname(__file__))
import pytest
from test_zz_attachments import client, acct, opp, up, flag
import fixtures_attachments as F
from app import docset as DS, attach as AT
SOL = [["REQUEST FOR PROPOSALS W912DR27R7070", "Date issued: January 5, 2027", "Offers are due March 4, 2027 at 2:00 p.m. ET.", "Performance shall be completed within 120 calendar days after notice to proceed.", "The technical volume shall not exceed 15 pages.", "Submit offers by email to roofing.bids@example.mil before the time stated above."]]
A1 = [["AMENDMENT 0001", "Effective date: January 20, 2027", "The due date for offers is extended. Offers are due March 11, 2027 at 2:00 p.m. ET.", "Section 07 54 23 is revised to require a 20-year manufacturer warranty.", "All other terms remain unchanged and in full force."]]
A2 = [["AMENDMENT 0002", "Effective date: February 3, 2027", "Offers are due March 18, 2027 at 2:00 p.m. ET.", "Performance shall be completed within 150 calendar days after notice to proceed.", "Add a unit price line for replacing wet insulation to the price schedule."]]
def pack(*docs):
    h, c = acct(); oid = opp(c); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]; ids = [up(h, oid, n, F.pdf(p)).json()["id"] for n, p in docs]; return h, oid, pid, ids
CH = lambda h, oid: client.get(f"/api/opportunities/{oid}/changes", headers=h).json()
RD = lambda h, pid: [x["text"] for g in client.get(f"/api/proposals/{pid}", headers=h).json()["readiness"]["groups"] if g["id"] == "consistency" for x in g["items"]]

def test_original_then_two_amendments_is_one_question_per_point_and_nothing_is_chosen():
    h, oid, pid, ids = pack(("Solicitation.pdf", SOL), ("Amendment 0002.pdf", A2), ("Amendment 0001.pdf", A1)); c = CH(h, oid); t = {x["topic"]: x for x in c["topics"]}
    assert [d["label"] for d in c["docs"]] == ["Notice", "Solicitation", "Amendment 1", "Amendment 2"] and [d["issued"] for d in c["docs"]][1:] == ["2027-01-05", "2027-01-20", "2027-02-03"]
    assert [s["value"][:16] for s in t["bid_deadline"]["says"]][-2:] == ["Thu, Mar 11, 202", "Thu, Mar 18, 202"] and t["pop"]["latest"]["value"] == "150 days" and all(x["decided"] is None for x in c["topics"]) and all(s["quote"] for s in t["pop"]["says"])
    r = RD(h, pid); assert sum("Offer due:" in x for x in r) == 1 and sum("Time to finish the work:" in x for x in r) == 1 and sum("haven't marked" in x for x in r) == 2
    assert any("20-year" in x["quote"] and x["part"] in ("technical", "schedule") for x in c["docs"][2]["changes"]) and not any("remain unchanged" in x["quote"] for d in c["docs"] for x in d["changes"])

def test_the_contractor_settles_it_and_a_new_amendment_opens_it_again():
    h, oid, pid, ids = pack(("Solicitation.pdf", SOL), ("Amendment 0001.pdf", A1)); t = next(x for x in CH(h, oid)["topics"] if x["topic"] == "bid_deadline"); s = t["says"][-1]
    before = client.get(f"/api/proposals/{pid}", headers=h).json()["sections"]
    assert client.post(f"/api/opportunities/{oid}/changes/{t['id']}", headers=h, json={"doc": s["doc"], "value": "made up"}).status_code == 400
    c = client.post(f"/api/opportunities/{oid}/changes/{t['id']}", headers=h, json={"doc": s["doc"], "value": s["value"]}).json(); assert next(x for x in c["topics"] if x["topic"] == "bid_deadline")["decided"]["value"] == s["value"]
    for i in ids: client.post(f"/api/attachments/{i}/reviewed", headers=h, json={"reviewed": True})
    r = RD(h, pid); assert not any("Offer due:" in x for x in r) and any("still shows Mar 4, 2027" in x for x in r) and not any("haven't marked" in x for x in r)
    up(h, oid, "Amendment 0002.pdf", F.pdf(A2)); r = RD(h, pid); assert any("Offer due:" in x for x in r) and any("Amendment 0002" in x for x in r); assert client.get(f"/api/proposals/{pid}", headers=h).json()["sections"] == before

def test_a_schedule_longer_than_the_document_that_controls_is_caught():
    from app import crosscheck as X, propgen as G
    f = X.review({"title": "t", "sections": [], "answers": {"duration": "160", "validity_days": "30"}, "price_lines": [], "_controls": {"pop": {"value": "150 days", "label": "Amendment 2"}, "validity": {"value": "90 days", "label": "Amendment 1"}}}, {"items": []}, {}, "")
    assert {"160" in x["text"] and "Amendment 2" in x["text"] for x in f if "Schedule" in x["a"]["where"]} == {True} and any("asks for 90" in x["text"] for x in f)

def test_a_missing_amendment_number_is_said():
    h, oid, pid, ids = pack(("Solicitation.pdf", SOL), ("Amendment 0003.pdf", [["AMENDMENT 0003", "Effective date: February 9, 2027", "Offers are due March 25, 2027 at 2:00 p.m. ET. The site is closed on Fridays."]])); assert CH(h, oid)["missing_numbers"] == [1, 2]

def test_one_company_cannot_see_or_settle_anothers():
    h, oid, pid, ids = pack(("Solicitation.pdf", SOL), ("Amendment 0001.pdf", A1)); t = CH(h, oid)["topics"][0]; o, _ = acct()
    assert client.get(f"/api/opportunities/{oid}/changes", headers=o).status_code == 404 and client.post(f"/api/opportunities/{oid}/changes/{t['id']}", headers=o, json={}).status_code == 404

def X(*pages): return {"pages": [{"n": i + 1, "text": t} for i, t in enumerate(pages)], "paged": True}
def test_dates_in_a_schedule_with_the_label_on_another_line():
    d = {(e["kind"], e["date"], e["time"]) for e in AT.dates(X("BID SCHEDULE\nBid Deadline: May 6, 2027, by 2:00pm\nPre-Bid Meeting: April 20, 2027, at 9:00am\nQuestions Deadline: April 28, 2027, by 4:00pm\nNotice of award: June 1, 2027", "Sealed bids for the library roof will be received until\nThursday, May 6th, 2027 at 2:00 pm. Bids must be sent electronically."), {})}
    assert d == {("bid_deadline", "2027-05-06", "14:00"), ("pre_bid", "2027-04-20", "09:00"), ("questions", "2027-04-28", "16:00")}
def test_an_award_date_is_not_a_deadline(): assert not AT.dates(X("Estimated notice to proceed\nMay 6, 2027\nAnticipated award date: April 2, 2027 and nothing else is stated on this page of the document"), {})
def test_what_a_bid_can_be_rejected_over_comes_first_with_its_page():
    f = AT.findings(X("GENERAL\nThe County likes good work and thanks everyone for reading this.\nBids will not be accepted by email or fax. Each bidder must include a list of three (3) references with the bid.", "No bid may be withdrawn for sixty (60) days after the opening date. The contractor shall keep the site clean every day."), {"title": "x"}, "")
    k = [(x["cat"], x["page"]) for x in f if x["key"]]; assert any(p == 1 and c in ("how_to_send", "disqualifiers") for c, p in k) and ("held", 2) in k and all(x["key"] for x in f[:len(k)])
def test_contents_pages_questions_and_running_heads_are_left_out():
    f = AT.findings(X("Contents\n" + "\n".join(f"Bonds and insurance shall be section {i} ............ {i}" for i in range(12)), "Q1. Shall the contractor provide a bid bond with the bid?\nA1. Yes, a bid bond of 5 percent is required with every bid."), {"title": "x"}, ""); assert f and all(x["page"] == 2 and not x["quote"].startswith("Q1") for x in f)
