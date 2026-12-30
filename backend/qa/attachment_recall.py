"""How much of a realistic (fictional) solicitation the attachment reader finds. 30 facts are planted in a 6-page PDF in ordinary
government wording, then the reader is asked for them. Prints found and missed, with the page it gave. No file leaves this machine."""
import io, os, sys, re, json
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]; os.environ["ATTACHMENTS_PROTOTYPE"] = "1"
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, PageBreak, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from app import attach as AT
P = [  # page: [(what a careful reader would write down, the wording in the file, words that must come back)]
 [("Scope", "The Contractor shall replace the fire alarm system throughout Building 402, including control panel, devices, wiring and testing.", "fire alarm system"),
  ("Period of performance", "Work shall be completed within 150 calendar days after issuance of the notice to proceed.", "150 calendar days"),
  ("Occupied building", "Building 402 will be occupied for the duration of the project.", "occupied for the duration"),
  ("Working hours", "Normal duty hours are 0700 to 1600, Monday through Friday, excluding Federal holidays.", "0700 to 1600"),
  ("Outage notice", "Any interruption of fire alarm coverage requires ten working days advance written notice and an approved fire watch plan.", "fire watch plan")],
 [("Offer deadline", "Offers are due no later than 2:00 p.m. local time on March 16, 2027.", "March 16, 2027"),
  ("Submission method", "Offers shall be submitted electronically through the PIEE Solicitation Module. Emailed offers will not be accepted.", "PIEE"),
  ("Question deadline", "All questions shall be submitted in writing not later than February 26, 2027.", "February 26, 2027"),
  ("Site visit", "An organized site visit has been scheduled for February 18, 2027 at 9:00 a.m. Offerors are urged and expected to attend.", "February 18, 2027"),
  ("Site visit registration", "Offerors must register for the site visit by February 12, 2027.", "February 12, 2027"),
  ("Page limit", "Volume I shall not exceed 20 pages, excluding resumes.", "20 pages")],
 [("Bid guarantee", "Offerors shall furnish a bid guarantee in an amount equal to 20 percent of the bid price or $3 million, whichever is less.", "20 percent"),
  ("Performance and payment bonds", "Performance and payment bonds in the penal amount of 100 percent of the contract price are required within 10 days after award.", "100 percent"),
  ("Liability insurance", "The Contractor shall maintain comprehensive general liability insurance of at least $500,000 per occurrence.", "$500,000 per occurrence"),
  ("Vehicle insurance", "Automobile liability insurance of $200,000 per person and $500,000 per occurrence is also required.", "Automobile liability"),
  ("Workers compensation", "Workers' compensation and employer's liability coverage shall be carried as required by State law.", "compensation")],
 [("Form", "The offeror shall complete Blocks 14 through 20c of Standard Form 1442.", "1442"),
  ("Amendments", "Acknowledge each amendment on the SF 1442 or by returning a signed SF 30.", "SF 30"),
  ("Representations", "Offerors shall complete the annual representations and certifications in SAM.gov.", "representations and certifications"),
  ("Subcontracting plan", "Other than small businesses shall submit a small business subcontracting plan.", "subcontracting plan"),
  ("Wage rates", "Davis-Bacon wage rates in General Decision VA20270043 apply to this project.", "Davis-Bacon")],
 [("Evaluation: technical", "Factor 1, Technical Approach, is more important than Factor 2, Past Performance.", "more important than"),
  ("Evaluation: price", "When combined, all non-price factors are approximately equal to price.", "approximately equal to price"),
  ("Past performance count", "Submit no more than three projects completed within the past six years that are similar in size and scope.", "three projects"),
  ("Key person", "The proposed fire alarm designer shall hold NICET Level III certification or higher.", "NICET Level III"),
  ("Superintendent", "The Contractor shall have a competent superintendent on the site at all times during working hours.", "superintendent")],
 [("Submittals", "Shop drawings and battery calculations shall be submitted within 21 days after notice to proceed.", "battery calculations"),
  ("Warranty", "All work shall be guaranteed for one year from the date of final acceptance.", "one year"),
  ("Safety plan", "An Accident Prevention Plan that meets EM 385-1-1 must be accepted before work begins.", "Accident Prevention Plan"),
  ("Liquidated damages", "Liquidated damages of $742 per calendar day will be assessed for late completion.", "$742")]]
# A second document in different words, written after the patterns and used once to see whether they carry over.
P2 = [
 [("Scope", "Provide all labor, equipment and materials to replace 22 storefront doors and associated hardware at the Regional Service Center.", "22 storefront doors"),
  ("Performance time", "The successful offeror will have 95 days from the notice to proceed to finish the job.", "95 days"),
  ("Hours", "The center is open to the public from 8:00 a.m. to 5:00 p.m.; doors may be removed only before opening or after closing.", "before opening"),
  ("Badging", "Each worker needs a visitor badge, which takes five business days to issue.", "visitor badge"),
  ("Deliveries", "Large deliveries come through the rear dock and must be booked two days ahead.", "rear dock")],
 [("Due date", "Quotes must reach the Contract Specialist by April 8, 2027, 11:00 AM ET.", "April 8, 2027"),
  ("Send to", "Send one PDF to quotes.rsc@example.gov with the solicitation number in the subject line.", "quotes.rsc@example.gov"),
  ("Questions", "Email questions by COB March 24, 2027. Phone calls will not be returned.", "March 24, 2027"),
  ("Walk-through", "A walk-through will take place March 17, 2027, 10 AM; it is mandatory.", "March 17, 2027"),
  ("Validity", "Your price must hold for 90 days.", "hold for 90 days")],
 [("Insurance", "Before starting, send a certificate of insurance naming the Government as additional insured with $1,000,000 in general liability coverage.", "additional insured"),
  ("Bonds", "Because the work is expected to exceed $150,000, a payment bond and performance bond will be needed.", "payment bond"),
  ("Payroll", "Certified payrolls are due every week.", "Certified payrolls"),
  ("Domestic products", "All steel and aluminum must comply with the Buy American statute.", "Buy American"),
  ("Late work", "The Government will deduct $310 for each day the work runs late.", "$310")],
 [("Selection", "The award goes to the lowest quote that meets the specifications.", "lowest quote"),
  ("Experience", "Show us two jobs like this one finished since 2022, with a phone number for each.", "two jobs"),
  ("Installer", "Installers must be certified by the door manufacturer.", "certified by the door manufacturer"),
  ("Warranty", "Hardware carries a five-year warranty; labor, two years.", "five-year warranty"),
  ("Close-out", "Hand over keys, record drawings and maintenance instructions at the final inspection.", "record drawings")]]
FILL = "This section describes conditions that apply to the project. Terms used here have the meaning given in the contract clauses. "
def pdf(P=P):
    b = io.BytesIO(); S = getSampleStyleSheet(); d = SimpleDocTemplate(b, pagesize=letter); f = []
    for n, pg in enumerate(P):
        f.append(Paragraph(f"SECTION {'CLLHMF'[n]} (FICTIONAL)", S["Heading2"]))
        for _, t, _ in pg: f += [Paragraph(FILL, S["BodyText"]), Paragraph(t, S["BodyText"]), Spacer(1, 6)]
        f.append(PageBreak())
    d.build(f); return b.getvalue()
def main(P=P):
    o = {"title": "Replace Fire Alarm System, Building 402 (fictional)", "naics": "238210", "pop_state": "VA", "due_date": "2027-03-10", "response_deadline_raw": "2027-03-10T14:00:00-05:00"}
    r = AT.analyze("Solicitation 402.pdf", "pdf", pdf(P), o, "Replace the fire alarm system in Building 402. Offers are due March 10, 2027 at 2:00 p.m. The period of performance is 120 calendar days after notice to proceed."); found = missed = 0; wrong = []; miss = []
    for n, pg in enumerate(P, 1):
        for what, t, key in pg:
            k = key.lower(); hit = [f for f in r["findings"] if k in f["quote"].lower()] or [e for e in r["events"] if k in (e.get("quote") or "").lower() or k in str(e)]
            if hit: found += 1; hit[0].get("page") != n and wrong.append((what, hit[0].get("page"), n))
            else: missed += 1; miss.append(what)
    print(json.dumps({"planted": found + missed, "found": found, "missed": miss, "wrong page": wrong, "conflicts with the notice": [(c["label"], c["notice"], c["document"]) for c in r["conflicts"]], "extra findings": len(r["findings"]), "dates": [(e["label"], e["date"], e["page"]) for e in r["events"]], "status": r["status"]}, indent=1)); return miss
if __name__ == "__main__": main(); main(P2)
