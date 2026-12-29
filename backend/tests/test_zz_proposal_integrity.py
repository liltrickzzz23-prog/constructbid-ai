"""Cycle 5, Phase 2: one status per document everywhere, eligibility that says who said what, and no unsourced sentence in
the real Word, print and ZIP files."""
import sys, os, io, re, itertools, zipfile, html, uuid, base64
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "qa"))
from datetime import date, timedelta
import pytest
from test_zz_cycle5_changes import client, D, acct, opp, get, put, grp, ready, G, PK, T
from app import eligibility as EL, proposal as PR
from fixtures_solicitations import ROOF_RFP, ROOF_RFP_TEXT, HVAC_RFQ, HVAC_RFQ_TEXT, ELEC_RFP, ELEC_RFP_TEXT, BOILER_RFP, BOILER_RFP_TEXT
import provenance as PV

PDF = base64.b64encode(b"%PDF-1.4 fictional").decode()
@pytest.fixture(autouse=True)
def _no_bg(monkeypatch): monkeypatch.setenv("SKIP_BACKGROUND_MATCH", "1")

# ---------------------------------------------------------------- 2A: every combination
REQ = {"items": [{"id": "form_bid_guarantee", "cat": "forms", "text": "Bid guarantee (bid bond, SF 24)", "level": "required", "quote": "A bid guarantee is required.", "source": "notice_text"},
                 {"id": "sig_bid_guarantee", "cat": "signatures", "text": "x", "level": "required", "quote": "", "source": "notice_text"}]}
COMBOS = list(itertools.product([None, *PK.SETTABLE], [False, True], [False, True], [False, True], [False, True], ["", "2027-03-01"], ["", "2027-03-03"]))

def _row(k, file, include, signed, plan, sent, got):
    st = {"status": k, "files": ["f"] if file else [], "include": include, "method": "Courier, from our surety" if plan else "", "by": "2027-03-02" if plan else "", "sent_on": sent, "received_on": got, "note": "Not asked for" if k == "na" else ""}
    prop = {"package": {"form_bid_guarantee": st}, "signatures": ["sig_bid_guarantee"] if signed else []}
    return prop, PK.rows(prop, REQ, {"f": {"name": "bond.pdf", "size": 10}})

def test_every_combination_of_file_signature_inclusion_and_delivery_tells_the_truth():
    seen = set()
    for c in COMBOS:
        k, file, include, signed, plan, sent, got = c; prop, rs = _row(*c); r = rs[0]; seen.add(r["standing"]); say = PK.provided_as(r); f = r["facts"]
        z, listed, _ = PK.build_zip(prop, rs, [], {"f": ("bond.pdf", "application/pdf", b"%PDF")}, "T", "Co", False); Z = zipfile.ZipFile(io.BytesIO(z)); there = any("Bid guarantee" in n for n in Z.namelist()); man = Z.read("Read first - package contents.txt").decode()
        assert r["in_package"] == there == f["included"], c                                                             # the word "included" and the ZIP agree
        assert ("Enclosed" in say) == there or r["standing"] in ("review",), (c, say)
        if there: assert file and include and k not in ("separate", "dispatched", "delivered", "na"), c
        if r["standing"] == "planned": assert say.startswith("Scheduled for separate delivery by courier, from our surety, on March 2, 2027") and "not yet confirmed" in say and not f["dispatched"] and not f["delivered"] and "PLANNED TO GO SEPARATELY, NOT CONFIRMED AS SENT" in man, (c, say)
        if r["standing"] == "dispatched": assert sent and "Delivery not yet confirmed" in say and not f["delivered"] and "DELIVERY NOT CONFIRMED" in man and "DELIVERY CONFIRMED" not in man, c
        if f["delivered"]: assert k == "delivered" and sent and got and "received March 3, 2027" in say and "DELIVERY CONFIRMED BY YOU" in man, c
        if not (sent and k in ("dispatched", "delivered")): assert not re.search(r"\b(sent separately|received|delivered|provided)\b", say, re.I), (c, say)
        if r["standing"] in PK.OPEN_STANDS: assert "[[" in say, (c, say)                                                # can't reach a final file
        st = {s["id"]: s for s in PK.stages({**prop, "status": "submitted", "submission_ref": "ABC", "submitted_at": "2027-03-01"}, {"groups": []}, rs)}
        if r["standing"] in ("planned", "completed", "signed", *PK.OPEN_STANDS): assert not st["external"]["done"] and not st["ready"]["done"], c
        if r["standing"] in ("planned", "dispatched"): assert not st["delivered"]["done"] and st["package"]["done"], c
    assert seen == set(PK.STAND) - {"acknowledged"}, set(PK.STAND) - seen                                              # every status was reached

def test_the_reported_case_reads_the_same_in_word_print_checklist_and_zip():
    h, c = acct(); oid = opp(c, ROOF_RFP, ROOF_RFP_TEXT); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]; g = get(h, pid); bg = next(r["id"] for r in g["pack"]["rows"] if "guarantee" in r["id"])
    for s in g["sections"]:
        if s["key"] in ("compliance", "acknowledgments"): s["included"] = True
    g = put(h, pid, sections=g["sections"], package={bg: {"status": "separate", "method": "Courier, from our surety", "by": "2027-03-02"}}); dr = {x["key"]: x["text"] for x in client.post(f"/api/proposals/{pid}/draft-all", headers=h).json()["sections"]}
    for s in g["sections"]: s["body"] = dr.get(s["key"], s["body"])
    g = put(h, pid, sections=g["sections"]); assert "Listed in the package" not in dr["compliance"] and "Bid guarantee (bid bond, SF 24): see the table of forms and documents." in dr["compliance"]
    want = "Scheduled for separate delivery by courier, from our surety, on March 2, 2027. Delivery not yet confirmed"
    word = _word(client.get(f"/api/proposals/{pid}/export.docx", headers=h).content); page = _print(client.get(f"/api/proposals/{pid}/print", headers=h).text)
    Z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/proposals/{pid}/package.zip", headers=h).content)); man = Z.read("Read first - package contents.txt").decode(); inzip = _word(Z.read(next(n for n in Z.namelist() if n.endswith(".docx"))))
    for t in (word, page, inzip):
        assert want in t and "Provided separately" not in t and "Listed in the package" not in t
        for ln in t.split("\n"):
            if re.search(r"bid (guarantee|bond)", ln, re.I) and "[[" not in ln and "still to do" not in ln.lower(): assert not re.search(r"\b(is|was|has been|are) (provided|enclosed|delivered|included|submitted)\b", ln), ln
    assert "Planned for separate delivery by courier, from our surety on March 2, 2027. Not sent yet." in man and not any("guarantee" in n.lower() for n in Z.namelist())
    # change the status and only the live table changes, in every file
    did = client.post("/api/documents", headers=h, json={"name": "bond.pdf", "file_type": "application/pdf", "file_data": PDF}).json()["id"]; put(h, pid, package={bg: {"status": "signed", "files": [did]}}, signatures=["sig_" + bg[5:]])
    word = _word(client.get(f"/api/proposals/{pid}/export.docx", headers=h).content); assert want not in word and "Enclosed as a separate file" in word

@pytest.mark.parametrize("line,bad", [("Our bid guarantee is enclosed.", True), ("The bid bond has been delivered to the contracting office.", True), ("The bid guarantee will be delivered separately by our surety.", False), ("We provided the bid bond with this offer.", True),
                                      ("The following are included with this offer:\n- Bid guarantee (bid bond, SF 24)", True), ("- Bid guarantee (bid bond, SF 24): see the table of forms and documents.", False), ("The bid guarantee is not yet delivered.", False)])
def test_text_that_outruns_a_planned_delivery_is_flagged(line, bad):
    _, rs = _row("separate", False, True, False, True, "", ""); assert bool(PK.false_included(line, rs)) is bad

def test_wording_saved_by_older_versions_is_flagged_not_silently_kept():
    h, c = acct(); oid = opp(c, ROOF_RFP, ROOF_RFP_TEXT); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]; g = get(h, pid); s = next(x for x in g["sections"] if x["key"] == "acknowledgments"); s["included"] = True
    s["body"] = "- Set-aside: Confirmed in SAM.gov and the representations.\n- Bid guarantee (bid bond, SF 24): Listed in the package."; g = put(h, pid, sections=g["sections"]); t = " ".join(x["text"] for x in grp(g, "claims")); assert "Nothing was checked in SAM.gov" in t and "whether or not a file was there" in t

def test_a_final_export_is_allowed_with_a_planned_delivery_but_the_submission_is_not_called_ready():
    h, c = acct(); oid, pid = ready(h, c); g = get(h, pid); st = {s["id"]: s for s in g["pack"]["stages"]}; assert g["readiness"]["ready"] and st["document"]["done"] and not st["ready"]["done"]      # eligibility isn't confirmed
    row = g["pack"]["rows"][0]; g = put(h, pid, package={row["id"]: {"status": "separate", "method": "Courier", "by": "2027-03-02"}}, acks={**g["acks"], "eligibility": {k: True for k in ("setaside", "size", "sam", "reps")}}); st = {s["id"]: s for s in g["pack"]["stages"]}
    assert g["readiness"]["ready"] and not st["ready"]["done"] and "not sent yet" in st["external"]["text"]; w = _word(client.get(f"/api/proposals/{pid}/export.docx?final=1", headers=h).content); assert "[[" not in w
    r = client.post(f"/api/proposals/{pid}/submitted", headers=h, json={"submitted_at": T.isoformat()}); assert r.status_code == 409 and any("Planned for separate delivery" in x for x in r.json()["detail"]["items"])

# ---------------------------------------------------------------- 2B: eligibility
CD = {"uei": "ABCDEF123456", "certifications": [], "small_business": None}
def E(sa, cd, text="", docs=None, cf=None, today=date(2027, 3, 1)): return {e["id"]: e for e in EL.items(sa, "238160", text, {**CD, **cd}, docs, cf, today)}
SDV = "Service-Disabled Veteran-Owned Small Business (SDVOSB) Set-Aside (FAR 19.14)"; SB = "Total Small Business Set-Aside (FAR 19.5)"

def test_no_certifications(): e = E(SDV, {})["setaside"]; assert e["state"] == "missing" and e["blocks_submission"] and e["proposal"].startswith("[[ADD") and not e["can_confirm"]
def test_a_complete_list_without_it_says_no(): e = E(SDV, {"certs_confirmed": True, "certifications": ["WOSB"]})["setaside"]; assert e["state"] == "no" and "Don't submit" in e["next"]
def test_incomplete_profile(): e = E(SB, {"uei": ""}); assert e["setaside"]["state"] == "missing" and e["sam"]["state"] == "missing" and e["reps"]["state"] == "confirm" and all("[[" in x["proposal"] for x in e.values())
def test_expired_certification():
    d = {"1": {"name": "SDVOSB certificate.pdf", "category": "certification", "expires_on": "2026-11-30"}}; e = E(SDV, {"certifications": ["SDVOSB"]}, docs=d)["setaside"]
    assert e["state"] == "confirm" and "expired on November 30, 2026" in e["evidence"] and "[[CONFIRM" in e["proposal"]; assert E(SDV, {"certifications": ["SDVOSB"]}, docs={**d, "2": {"name": "SDVOSB 2027.pdf", "category": "certification", "expires_on": "2029-01-01"}})["setaside"]["state"] == "contractor"
def test_unknown_small_business(): e = E(SB, {})["setaside"]; assert e["state"] == "missing" and "haven't said" in e["evidence"] and "The offeror states" not in e["proposal"]; assert E(SB, {"small_business": False})["setaside"]["state"] == "no"
def test_contractor_confirmed_is_not_called_verified():
    a = E(SDV, {"certifications": ["SDVOSB"], "small_business": True})["setaside"]; assert a["state"] == "contractor" and a["blocks_submission"] and "[[CONFIRM" in a["proposal"]
    b = E(SDV, {"certifications": ["SDVOSB"], "small_business": True}, cf={"setaside": "2027-02-27"})["setaside"]; assert b["state"] == "contractor" and not b["blocks_submission"] and b["proposal"] == "The offeror states that it holds SDVOSB status" and "You confirmed" in b["evidence"] and "didn't verify" in b["evidence"]
def test_independently_verified_needs_a_dated_lookup_for_this_uei():
    v = {"source": "SAM.gov entity record", "checked_on": "2027-02-20", "uei": "ABCDEF123456", "registration_status": "Active", "registration_expires": "2027-09-01", "certifications": ["SDVOSB"]}; e = E(SDV, {"certifications": ["SDVOSB"], "verified": v})
    assert e["setaside"]["state"] == e["sam"]["state"] == "verified" and "February 20, 2027" in e["setaside"]["proposal"] and "not a ruling" in e["setaside"]["evidence"] and e["reps"]["state"] == "confirm"
    for bad in ({**v, "uei": "ZZZZZZ999999"}, {**v, "checked_on": "2026-06-01"}, {**v, "checked_on": ""}, {**v, "source": "typed by hand"}): assert "verified" not in {x["state"] for x in E(SDV, {"certifications": ["SDVOSB"], "verified": bad}).values()}
    assert E(SDV, {"verified": {**v, "registration_status": "Expired"}})["sam"]["state"] == "confirm" and E(SDV, {"verified": {**v, "registration_expires": "2027-02-25"}})["sam"]["state"] == "confirm"
def test_conflicting_requirements():
    e = E(SDV, {"certifications": ["SDVOSB"]}, "This acquisition is set aside for HUBZone firms.")["setaside"]; assert e["state"] == "conflict" and not e["can_confirm"] and "contracting officer" in e["next"]
    assert E("", {}, "This is a full and open competition.")["setaside"]["state"] == "open" and E(SB, {"small_business": True}, "This procurement is a 100% small business set-aside.")["setaside"]["state"] == "contractor"
    assert E(SB, {}, "This requirement is competed as full and open, unrestricted.")["setaside"]["state"] == "conflict" and E(SDV, {}, "This is a small business set-aside for SDVOSB concerns.")["setaside"]["state"] == "missing"
def test_the_profile_api_cannot_write_a_verification():
    h, c = acct(); client.put("/api/company", headers=h, json={"verified": {"source": "SAM.gov entity record", "checked_on": T.isoformat(), "uei": "X"}, "uei": "ABCDEF123456"}); assert not client.get("/api/company", headers=h).json().get("verified")

# ---------------------------------------------------------------- 2C: nothing unsourced in the real files
def _word(b):
    from docx import Document
    d = Document(io.BytesIO(b)); out = []
    for el in d.element.body.iterchildren():
        if el.tag.endswith("}p"): out.append("".join(t.text or "" for t in el.iter() if t.tag.endswith("}t")))
        elif el.tag.endswith("}tbl"):
            for tc in el.iter():
                if tc.tag.endswith("}tc"): out.append("\n".join("".join(t.text or "" for t in p.iter() if t.tag.endswith("}t")) for p in tc.iter() if p.tag.endswith("}p")))
    return "\n".join(out)
def _print(t): t = re.sub(r"<style.*?</style>|<title.*?</title>|<div class=.?noprint.?.*?</div>", "", t, flags=re.S); return html.unescape(re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"</(p|li|td|th|h\d|div|section|tr)>", "\n", t))))

from four_scenarios_data import CASES   # the four fictional jobs, with the answers their contractors gave
@pytest.mark.parametrize("name", list(CASES))
def test_every_sentence_in_the_finished_files_has_a_source(name):
    k = CASES[name]; h, c = acct(); client.put("/api/company", headers=h, json=k["company"]).raise_for_status(); oid = opp(c, k["opp"], k["text"]); pid = client.post("/api/proposals", headers=h, json={"opportunity_id": oid}).json()["id"]
    pps = [client.post("/api/past-performance", headers=h, json=p).json()["id"] for p in k["pp"]]; g = get(h, pid)
    for s in g["sections"]: s["included"] = s["included"] or name != "quote"
    g = put(h, pid, sections=g["sections"], answers=k["answers"], price_lines=k["price"], picks={"past_performance": pps, "snippets": []}, acks={"amendments": [i["id"][6:] for i in g["req"]["items"] if i["id"].startswith("amend_")], "attachments_read": True, "eligibility": {x: True for x in ("setaside", "size", "sam", "reps")}})
    dr = {x["key"]: x["text"] for x in client.post(f"/api/proposals/{pid}/draft-all", headers=h).json()["sections"]}; own = " ".join([str(v) for v in k["answers"].values()] + [str(v) for p in k["pp"] for v in p.values()] + [str(v) for l in k["price"] for v in l.values()] + [str(v) for v in k["company"].values()] + ["Change Co (fictional)"])
    for s in g["sections"]:
        if s["key"] in dr: s["body"] = dr[s["key"]]
    g = put(h, pid, sections=g["sections"]); heads = {s["title"] for s in g["sections"]} | {"Approach", "Materials", "Equipment", "Protection of the building, occupants and work area", "Inspections and testing", "How it is provided"}
    files = {"Word": _word(client.get(f"/api/proposals/{pid}/export.docx", headers=h).content), "print": _print(client.get(f"/api/proposals/{pid}/print", headers=h).text)}
    Z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/proposals/{pid}/package.zip", headers=h).content)); files["ZIP"] = "\n".join(_word(Z.read(n)) for n in Z.namelist() if n.endswith(".docx"))
    notice = PR.agency_name(k["opp"]["agency"]) + " " + k["text"] + " " + " ".join(str(v) for v in k["opp"].values()) + " " + " ".join(f"{i['text']} {i['quote']}" for i in g["req"]["items"]); lost = {}
    for f, t in files.items():
        t = re.sub(r"ConstructBid draft note.*?(?=\n[A-Z][a-z]+ \d+, \d{4}\n|\Z)", "", t, flags=re.S) if f != "print" else re.sub(r"Working draft: \d+ item.*?(?=\n\s*[A-Z][a-z]+ \d+, \d{4})", "", t, flags=re.S)
        for s in PV.sentences(t):
            if re.search(r"WORKING DRAFT|ConstructBid|^\s*and \d+ more", s): continue
            if PV.trace(s, own, notice, heads)[0] is None: lost.setdefault(s, []).append(f)
    assert not lost, "\n".join(f"{v} {s}" for s, v in lost.items())

@pytest.mark.parametrize("s", ["Our bid bond has been approved by our surety.", "We are fully insured to $5 million.", "Our registration in SAM.gov is active and verified.", "The Government has approved our submittals.", "We comply with every requirement of the solicitation.", "We have a perfect safety record."])
def test_an_invented_sentence_is_caught(s): assert PV.trace(s, "remove the roof; install TPO", ROOF_RFP_TEXT) == (None, None)

def test_the_inventory_document_matches_the_rules():
    p = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "PROPOSAL_CLAIMS.md"); assert open(p).read() == PV.inventory()
    for r in PV.RULES: assert r["re"].search(r["example"]), r["example"]
