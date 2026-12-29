"""Cycle 5, Phase 3: what a contracting officer would trip over in the finished files."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "qa")); sys.path.insert(0, os.path.dirname(__file__))
import io, re
from app import propgen as G, proposal as PR, schedule as SC

SEC = lambda k, t, b, **x: {"key": k, "title": t, "body": b, "included": True, **x}
def it(i, cat, text, quote, level="required"): return {"id": i, "cat": cat, "text": text, "quote": quote, "level": level, "source": "notice"}
LONG = "The building will remain occupied during construction and work shall be performed between 7:00 a.m. and 5:00 p.m., Monday through Friday."

def test_a_requirement_is_listed_once_and_never_cut_off_with_dots():
    req = {"items": [it("constraint_occ", "technical", "Occupied building", LONG), it("constraint_hours", "technical", "Working hours", LONG)]}
    m = G.matrix(req, [SEC("understanding", "Understanding of the project", LONG)])
    assert len(m) == 1 and "\u2026" not in m[0][0] and m[0][0].endswith("Monday through Friday")

def test_bonds_after_award_are_not_said_to_be_in_the_forms_section():
    req = {"items": [it("pp_bonds", "bonding", "Performance and payment bonds", "Performance and payment bonds will be required after award.")]}
    ov = SEC("overview", "Company overview", "Our single-project bonding capacity is $2 million.")
    assert "Company overview" in G.matrix(req, [ov, SEC("acknowledgments", "Forms", "x")])[0][2] and G.matrix(req, [SEC("acknowledgments", "Forms", "x")])[0][2] == "applies after award"

def test_a_requirement_points_to_the_section_that_answers_it():
    q = "Perform acceptance testing and commissioning of the new switchgear before turnover and provide operation and maintenance manuals."
    req = {"items": [it("duty_1", "format", "Testing", q)]}
    s = [SEC("quality", "Quality control", "The foreman checks each day's work before turnover."), SEC("technical", "Technical approach", "Acceptance testing by an independent firm. Energize and commission the switchgear. Turn over operation and maintenance manuals.")]
    assert "Technical approach" in G.matrix(req, s)[0][2]

def test_the_requirements_list_becomes_a_table_in_word_and_print_and_stays_a_list_if_a_line_is_odd():
    body = "Lead.\n\n- Firm-fixed price: see \u201cPrice\u201d.\n- Set-aside: Total Small Business: The offeror states that it is small under NAICS 238210\n- Bid guarantee (SF 24): see the table of forms and documents."
    rest, rows = PR.req_rows(body); assert "Lead." in rest and rows[1] == ["Set-aside: Total Small Business", "The offeror states that it is small under NAICS 238210"] and rows[2][1] == "See the table of forms and documents"
    assert PR.req_rows(body + "\n- something the contractor typed") is None
    from docx import Document
    p = {"kind": "proposal", "sections": [SEC("compliance", "Compliance matrix", body)], "answers": {}}; rv = {"req": {"items": []}, "title": "T", "sol_number": "S1", "agency": "A"}
    t = Document(io.BytesIO(PR.to_docx(p, rv, {"name": "Co"}))).tables; assert any(x.rows[0].cells[1].text == "Where it is addressed" and len(x.rows) == 4 for x in t)
    assert "Where it is addressed" in PR.to_print_html(p, rv, {"name": "Co"})

def test_a_full_time_superintendent_is_only_promised_when_the_contractor_says_so():
    req = {"items": [it("duty_2", "format", "Superintendent", "Provide a full-time superintendent on site at all times while work is in progress.")]}; A = {"super_name": "Tom Weller, 14 years"}
    t = G.draft("staffing", "Staffing", req, {"name": "Co"}, A, {})[0]; assert "[[CONFIRM: a superintendent will be on site full time" in t and "will be on site at all times" not in t
    t = G.draft("staffing", "Staffing", req, {"name": "Co"}, {**A, "super_full": "yes"}, {})[0]; assert "The superintendent will be on site at all times while work is in progress." in t and "[[CONFIRM: a super" not in t
    assert "at all times" not in G.draft("staffing", "Staffing", {"items": []}, {"name": "Co"}, A, {})[0]

def test_a_quote_says_its_price_once_in_the_letter_and_once_in_the_table():
    L = [{"clin": "0001", "description": "Unit", "qty": 1, "unit": "LS", "unit_price": 48250}]; rv = {"_sections": [SEC("quote_letter", "Quotation letter", "x")], "sol_number": "S", "title": "T"}; req = {"items": [it("wd", "pricing", "Pricing must use the attached wage determination", "x")]}
    assert "Our total price" not in G.draft("pricing", "Price", req, {"name": "Co"}, {"wd_used": "yes"}, {}, rv, L)[0]
    t = G.draft("quote_letter", "Quotation letter", req, {"name": "Co"}, {}, {}, rv, L)[0]; assert "Our total quoted price is $48,250.00." in t and "pleased" not in t

def test_an_outage_plan_counts_as_mentioning_outages():
    assert "utility outages" not in SC.uncovered({"phases": "work 10 days", "before_work": "approved outage plan"}, "Each power outage shall be limited to one weekend.")

def test_the_company_comes_after_the_approach():
    import inspect; s = inspect.getsource(G); assert s.index('"understanding", "schedule", "staffing"') and '"subcontracting", "overview")' in s

def test_a_requirement_about_insurance_is_not_taken_for_a_claim_about_the_company():
    q = "Offerors shall also submit a certificate of insurance showing general liability coverage"; kw = dict(cd={"name": "Co"}, answers={}, notice_text=q + ".")
    import inspect; f = G.check_claims if hasattr(G, "check_claims") else next(v for k, v in vars(G).items() if callable(v) and k.startswith("claim"))
    n = inspect.signature(f).parameters; a = {k: v for k, v in kw.items() if k in n}
    assert not [x for x in f(f"- {q}: see \u201cForms\u201d.", **a) if x["kind"] == "insurance"] and [x for x in f("We carry general liability coverage of $5,000,000.", **a) if not x["supported"]]

def test_a_calendar_limit_must_be_answered_and_a_full_schedule_is_pointed_out():
    A = {"phases": "submittals, 20 days; boiler installation, 70 days"}; T = "Work shall be completed during the summer break. The period of performance is 90 calendar days after notice to proceed."
    k = {f["kind"]: f for f in SC.analyze(A, T)["findings"]}; assert k["calendar"]["level"] == "open" and "summer break" in k["calendar"]["text"] and k["noslack"]["level"] == "note"
    assert "calendar" not in {f["kind"] for f in SC.analyze({**A, "before_work": "notice to proceed timed for the summer break"}, T)["findings"]}
    assert not {"calendar", "noslack"} & {f["kind"] for f in SC.analyze({"phases": "submittals, 20 days; roof, 40 days"}, "120 calendar days after notice to proceed. Submit the summer training report.")["findings"]}
