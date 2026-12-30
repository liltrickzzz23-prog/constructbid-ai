"""Ten made-up bid emails of the kinds a contractor forwards, with the right answers written down before the reader is run.
Every agency, number, person and link is invented. python3 qa/email_samples.py prints one line per email."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date
from email.message import EmailMessage
from app import intake as I
R = date(2027, 1, 4)
S = [  # subject, body, html?, {field: right answer}
 ("Fwd: New solicitation posted", "Solicitation Title: Boiler Replacement, Example Middle School\nIssuing Agency: Example County Public Schools\nSolicitation Number: IFB 27-014\nLocation: Exampleville, VA\nQuestions due: 01/15/2027\nPre-bid meeting date: 01/12/2027\nClosing Date: 01/29/2027 2:00 PM", 0, dict(title="Boiler Replacement, Example Middle School", num="IFB 27-014", due="2027-01-29", state="VA")),
 ("FW: Addendum 2 - IFB 27-014", "Solicitation Number: IFB 27-014\nIssuing Agency: Example County Public Schools\nOriginal closing date: 01/29/2027\nNew closing date: 02/05/2027", 0, dict(num="IFB 27-014", due="2027-02-05", amend=True)),
 ("Fwd: Bid opportunity: Roof Repair Fire Station 9", "<p>Town of Sampleton invites bids.</p><table><tr><td>Bid Title: Roof Repair, Fire Station 9</td></tr><tr><td>Bid Number: RFQ-2027-09</td></tr><tr><td>Location: Sampleton, MD</td></tr><tr><td>Bids due by: January 22, 2027 at 3 PM</td></tr></table><script>steal()</script>", 1, dict(title="Roof Repair, Fire Station 9", num="RFQ-2027-09", due="2027-01-22", state="MD")),
 ("Fwd: You have been invited to bid", "Good morning,\nOur firm is bidding the Example Library renovation and we'd like your electrical number.\nPlease get it to us by Friday at noon.\nThanks, Pat at Sample Builders", 0, dict(due="")),
 ("Fwd: Solicitation RFP 2027-0031 HVAC maintenance", "Agency: Example State University\nProject Name: HVAC Maintenance, North Campus\nProposal due date: 2027-02-10\nLocation: Example City, North Carolina", 0, dict(title="HVAC Maintenance, North Campus", num="RFP 2027-0031", due="2027-02-10", state="NC")),
 ("Fwd: Reminder: bids open soon", "Bid Title: Sidewalk Replacement, Phase 3\nOwner: City of Demoton\nBid Number: ITB 27-88\nProject Location: Demoton, VA\nSubmission deadline: Jan 20, 2027\nBid opening: Jan 21, 2027", 0, dict(title="Sidewalk Replacement, Phase 3", num="ITB 27-88", due="2027-01-20", state="VA")),
 ("Fwd: Cancelled: IFB 27-020", "Solicitation Title: Parking Lot Paving\nSolicitation Number: IFB 27-020\nStatus: Cancelled\nClosing Date: 01/19/2027\nIssuing Agency: Example County", 0, dict(title="Parking Lot Paving", num="IFB 27-020", cancel=True)),
 ("Fwd: Daily bid digest (3 new)", "1) Gym Floor Replacement, Example High, due 01/25/2027\n2) Painting, Sample Courthouse, due 01/27/2027\n3) Generator Service, Demo Clinic, due 02/02/2027", 0, dict(many=True)),
 ("Fwd: Bid notice", "Project Title: Window Replacement, Sample Hall\nDept: Example Housing Authority\nRef No. EHA-2027-5\nResponses must be received no later than 02/12/2027 10:00 AM.\nWork location: Sampleville, VA 00000", 0, dict(title="Window Replacement, Sample Hall", num="EHA-2027-5", due="2027-02-12", state="VA")),
 ("Fwd: Plumbing repairs quote request", "Project Name: Restroom Plumbing Repairs\nOrganization: Example Parks Department\nQuote due: 1/14/27\nLocation: Exampleton, VA", 0, dict(title="Restroom Plumbing Repairs", due="2027-01-14", state="VA")),
]
def raw(s, b, h):
    m = EmailMessage(); m["Subject"] = s; m["From"] = "owner@contractor.example"; m["To"] = "in@x"
    m.set_content(b, subtype="html") if h else m.set_content(b); return bytes(m)
def run():
    out = []
    for s, b, h, want in S:
        f = I.parse(raw(s, b, h), R); got = dict(title=f["title"], num=f["solicitation_number"], due=f["deadline"], state=I.state_of(f["location"]) or I.state_of(f["agency"]), amend=f["amendment"], cancel=f.get("cancelled", False), many=f.get("several", False))
        out.append((s, {k: (got[k] == v, v, got[k]) for k, v in want.items()}, f["deadline_note"]))
    return out
if __name__ == "__main__":
    t = [x for _, r, _ in run() for x in r.values()]
    for s, r, n in run(): print("OK  " if all(x[0] for x in r.values()) else "MISS", s, {k: x[1:] for k, x in r.items() if not x[0]}, "|", n)
    print(sum(x[0] for x in t), "of", len(t), "details right;", sum(1 for _, r, _ in run() if any(k == "due" and not x[0] and x[2] for k, x in r.items())), "wrong dates stated")
