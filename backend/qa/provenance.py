"""Where every sentence of a generated proposal comes from (Cycle 5, Phase 2C). Internal: used by the tests and to write
docs/PROPOSAL_CLAIMS.md. RULES holds every fixed sentence the generator can write, what it is about, the source of the
facts in it, and the condition under which it may stay in a final file. trace() reads a finished document and reports any
sentence that is neither one of these nor made of words the contractor or the solicitation supplied.

  python qa/provenance.py > ../docs/PROPOSAL_CLAIMS.md"""
import re

SOL, PROF, ANS, DOC, CALC, WORD, CONF = "Official solicitation", "Contractor profile", "Contractor's answers", "Documents recorded on the Package tab", "Calculated", "General wording", "Needs confirmation"
R = lambda topic, src, cond, pat, ex: {"topic": topic, "source": src, "condition": cond, "re": re.compile(pat, re.I), "example": ex}
AMT = r"\$[\d,]+(?:\.\d+)?(?: million)?"
RULES = [
    # letters
    R("Offer", f"{PROF}; {SOL}", "Always. States only that an offer is made", r"^.{2,160} submits this (offer|quotation) for the solicitation named above\.?$", "Example Co submits this offer for the solicitation named above."),
    R("Price total", CALC, "Only when every price line is filled in; the sum is rechecked against the table", rf"^Our total (quoted )?price is {AMT}(, itemized in the schedule above)?\.?$", "Our total quoted price is $48,250.00."),
    R("Price total", WORD, "Used when no total can be worked out; a marker asks for it", r"^Our (quoted )?price is itemized in the (price )?schedule( above)?\.?$", "Our price is itemized in the schedule above."),
    R("Amendments", f"{SOL}; {ANS}", "Clean only after the contractor marks every amendment acknowledged; otherwise carries a CONFIRM marker", r"^We acknowledge Amendments? [\d, and]+\.?$", "We acknowledge amendments 0001 and 0002."),
    R("Offer validity", ANS, "The number of days the contractor entered; otherwise an ADD marker", r"^This (offer|quotation) remains valid for \d+ calendar days from the due date\.?$", "This offer remains valid for 90 calendar days from the due date."),
    R("Contact", ANS, "The contact the contractor entered", r"^Please direct questions about this (offer|quotation) to .+", "Please direct questions about this offer to Dana Reyes, President."),
    R("Letter layout", WORD, "Address, subject, closing and signature lines. The app prints the name; it never signs", r"^(Contracting Officer|Subject: Solicitation .+|Sincerely,|[A-Z][a-z]+ \d{1,2}, \d{4})$", "Subject: Solicitation W912-27-R-0001, Replace Roof"),
    # company
    R("Company", PROF, "Services and states from the profile", r"^.{2,160} performs .+ work( in .+)?\.?$", "Example Co performs roofing and HVAC work in Virginia."),
    R("Years in business", ANS, "Only if the contractor entered a number", r"^The company has been in business for \d+ years( and employs \d+ people)?\.?$", "The company has been in business for 14 years and employs 38 people."),
    R("Employees", ANS, "Only if the contractor entered a number", r"^We employ \d+ people\.?$", "We employ 38 people."),
    R("Bonding capacity", f"{PROF}; {CONF}", "The amount from the profile, with a CONFIRM marker that the surety supports this job. Never says a bond is approved", rf"^Our single-project bonding capacity is {AMT}( and our aggregate capacity is {AMT})?\.?$", "Our single-project bonding capacity is $2 million."),
    R("Certifications", f"{PROF}; {CONF}", "Only certifications listed in the profile, with a CONFIRM marker to check SAM.gov", r"^.{2,160} holds the following certifications: .+", "Example Co holds the following certifications: HUBZone."),
    R("Small business", f"{PROF}; {CONF}", "Only if the contractor said yes, with a CONFIRM marker for this NAICS code", r"^.{2,160} is a small business\.?$", "Example Co is a small business."),
    R("Registration numbers", PROF, "The UEI and CAGE the contractor entered. Doesn't say the registration is active", r"^(Registration: )?UEI [A-Z0-9]{12}(,? ?(\u00b7 )?CAGE (code )?[A-Z0-9]{5})?\.?$", "Registration: UEI ABC123DEF456, CAGE code 1AB23."),
    # work
    R("Scope", SOL, "The solicitation's own scope sentences, shortened", r"^.{2,120} needs a contractor to:$", "The Example Agency needs a contractor to:"),
    R("Conditions", SOL, "Quoted from the notice", r"^These conditions shape how we plan the work:$", "These conditions shape how we plan the work:"),
    R("Conditions and plan", f"{SOL}; {ANS}", "Only when the contractor answered at least one condition. 'Our plan' is followed by their words", r"^These conditions shape the work, and this is how we will meet them:$|^Our plan:", "These conditions shape the work, and this is how we will meet them:"),
    R("Reasons", ANS, "Only when the contractor gave reasons. The list is their words, at most three", r"^(Why this offer fits the project|Our reason for this offer):$", "Why this offer fits the project:"),
    R("Risks", ANS, "Only when the contractor named risks", r"^The risks we see, and our answer to each:$", "The risks we see, and our answer to each:"),
    R("Site visit", f"{ANS}; {CONF}", "Only if the contractor answered yes, with a CONFIRM marker", r"^Our team attended the site visit\.?$", "Our team attended the site visit."),
    R("List leads", WORD, "Introduces what the contractor wrote. Makes no claim of its own", r"^(We will carry out the work in this order|What we know about the site|What the company brings to this project|Work included|Materials for this project|Equipment for this project|How we will protect them|Inspections and tests we will carry out|Licenses and training they hold|Work we will subcontract|Before work can start on site, (these|this) must be in place|Long-lead materials and what they depend on|How the schedule allows for them|Quality control on this project|Who is responsible|We stop and check the work at these points before going on|The main hazards on this job and how we will control them|Safety planning on this job|How we will manage the project|Reporting|Questions, changes and problems on site|Work our own crews will do|How we coordinate subcontractors|Our price includes|Our price is based on these assumptions|Phase|The work runs in \d+ phases)(:.*)?$", "We will carry out the work in this order:"),
    R("Material and subcontractor status", ANS, "Says exactly the status the contractor chose. 'Written confirmation' adds a CONFIRM marker", r"^We have (not yet requested quotes|requested (supplier|subcontractor) quotes|received (supplier|subcontractor) quotes|chosen a (supplier|subcontractor)) for .+|^No order or agreement has been placed\.?$|^The (order|agreement) has not been placed\.?$|^We hold written confirmation from the (supplier|subcontractor) for .+", "We have requested supplier quotes for these materials."),
    R("Key people", ANS, "Names the contractor entered. 'Proposed' unless they said the person works there or agreed in writing", r"^(Proposed )?(Project manager|Site superintendent): .+|^These people are proposed\.?$|^They have not yet agreed to the assignment\.?$|^They do not work for the company today\.?$|^They have agreed in writing to work on this project\.?$|^They are current employees\.?$|^This person is a current employee\.?$|^Peak crew size: \d+ workers\.?$", "Proposed project manager: Dana Reyes."),
    R("Key people", ANS, "Only if the contractor answered yes. If the solicitation requires it and there is no answer, a CONFIRM marker blocks the final", r"^(?:The|A) superintendent will be on site at all times while work is in progress\.?$", "The superintendent will be on site at all times while work is in progress."),
    R("Requirements table", WORD, "Column headings, and pointers to the section or form that handles a requirement", r"^(Requirement|Where it is addressed|See \u201c.+\u201d|See the table of forms and documents|Instruction for (sending the offer|the whole document)|Applies after award(\. Our bonding capacity is stated in \u201c.+\u201d)?)\.?$", "See the table of forms and documents"),
    R("Schedule", ANS, "The contractor's own duration", r"^We will complete the work within \d+ calendar days after notice to proceed\.?$", "We will complete the work within 95 calendar days after notice to proceed."),
    R("Schedule", f"{CALC}; {SOL}", "Comparison with the period of performance in the notice", r"^The solicitation allows \d+ days, \d+ more than we plan to use\.?$|^That matches the period of performance in the solicitation\.?$|^The solicitation states: .+", "The solicitation allows 120 days, 25 more than we plan to use."),
    R("Schedule", CALC, "Day numbers from the contractor's phases, only when they add up", r"^Days \d+ to \d+: .+ \(\d+ days\)\.?$|^.+: \d+ days( after [a-z ]+)?\.$|^Starting .+ on day \d+ depends on approval by about day \d+\.?$", "Days 1 to 35: Submittals and mobilization (35 days)."),
    R("Quality and safety lead", ANS, "The person the contractor named", r"^.+ is responsible for (quality control on this project|safety on site)\.?$", "Luis Ortega is responsible for safety on site."),
    R("Safety record", f"{ANS}; {CONF}", "Only numbers the contractor entered, with a CONFIRM marker", r"^Safety record: .+", "Safety record: EMR 0.82 (2025)."),
    R("Wage determination", f"{ANS}; {CONF}", "Only if the contractor answered yes, with a CONFIRM marker for county and construction type", r"^Our price uses the wage determination that applies to this solicitation\.?$", "Our price uses the wage determination that applies to this solicitation."),
    # past performance
    R("Past performance", "Contractor's past performance records", "Copied from records the contractor saved and selected. Missing parts are ADD markers", r"^(How it compares with this project|Customer|Location|Contract number|Contract value|Performance period|Scope of work|Work we performed|Outcome|Reference):( .+|$)", "Customer: Example Agency"),
    # requirements list and documents
    R("Requirements list", SOL, "Points to where a requirement is handled. Doesn't say it is met", r"^This table lists the requirements found in the solicitation notice and where this offer addresses each one\.?$|: see \u201c.+\u201d\.?$|: see the table of forms and documents\.?$|: instruction for (sending the offer|the whole document)\.?$", "Bid guarantee (bid bond, SF 24): see the table of forms and documents."),
    R("Eligibility", f"{PROF}; {CONF}", "'The offeror states...' only after the contractor confirms it for this offer. 'SAM.gov listed...' only from a stored lookup with its date", r"(: |^)The offeror states that (it|its) .+|(: |^)The offeror's SAM\.gov (record listed|registration was active) .+|(: |^)Open to any responsible firm; no set-aside applies\.?$", "Set-aside: HUBZone: The offeror states that it holds HUBZone status."),
    R("Documents", DOC, "Taken live from the Package tab at export", r"^These are the forms and documents for this offer and how each one reaches the agency\.?$", "These are the forms and documents for this offer and how each one reaches the agency."),
    R("Documents", DOC, "Enclosed: a real file goes in the ZIP", r"^Enclosed as a separate file$", "Enclosed as a separate file"),
    R("Bond and form delivery", DOC, "A plan always says so, with its date", r"^Scheduled for separate delivery.*\. Delivery not yet confirmed$", "Scheduled for separate delivery by courier, from our surety, on March 2, 2027. Delivery not yet confirmed"),
    R("Bond and form delivery", DOC, "Needs the date it was sent. 'Received' also needs the date it arrived", r"^Sent separately.*(Delivery not yet confirmed|received [A-Z][a-z]+ \d+, \d{4}.*)$", "Sent separately by courier on March 1, 2027. Delivery not yet confirmed"),
    R("Documents", DOC, "Contractor said it is done; no file is attached", r"^(Signed|Completed|Acknowledged) by the offeror\.?( No (signed )?copy is enclosed in this package)?$|^No (signed )?copy is enclosed in this package$|^Not applicable: .+", "Signed by the offeror. No copy is enclosed in this package"),
    # page furniture
    R("Page layout", WORD, "Cover page, headers, footers, table headings", r"^(Solicitation .+|Submitted by .+|Technical and price proposal|Document|How it is provided|Item|Description|Qty|Unit|Unit price|Amount|Total|Page( \d+)?( of( \d+)?)?.*|[\d,.$]+|LS|SF|LF|EA)$", "Technical and price proposal"),
]
NOT_CLAIMED = [("Insurance coverage", "Never generated. A sentence the contractor types is flagged unless something they entered supports it."), ("Government approvals", "Never generated. 'Approved' or 'delivered' materials are flagged."),
               ("Equipment ownership", "Only when the contractor wrote that they own it."), ("Compliance", "Never stated. The requirements list points to sections; it doesn't say a requirement is met."),
               ("Bond approval", "Never generated. The capacity is the profile's number; approval belongs to the surety."), ("Lowest price, guarantees, warranties", "Never generated. Flagged if typed.")]

_W = lambda t: [w[:6] for w in re.findall(r"[a-z0-9$][a-z0-9.,$-]*[a-z0-9]|\d+", (t or "").lower()) if len(w) > 2 or w.isdigit()]
SMALL = set(_W("the and will with for from this that are our any have has been into onto their there then each every not all its complete provide work before after days day"))


def trace(sentence, own="", notice="", heads=()):
    """(source, rule or None) for one sentence of a finished document; (None, None) when nothing accounts for it."""
    s = " ".join((sentence or "").split()).strip(" \u2022-")
    s = re.sub(r"^\d+[.)]\s+", "", s)
    if not s or s in heads: return WORD, None
    for r in RULES:
        if r["re"].search(s): return r["source"], r
    ws = [w for w in _W(s) if w not in SMALL]
    if not ws: return WORD, None
    for src, t in ((ANS, own), (SOL, notice), (f"{ANS}; {SOL}", own + " " + notice)):
        have = set(_W(t)); hit = sum(w in have for w in ws)
        if hit / len(ws) >= .75: return src, None
    return None, None


def sentences(text):
    for ln in (text or "").split("\n"):
        ln = re.sub(r"\[\[(?:ADD|CONFIRM):.*?\]\]", "", ln).strip()
        for s in re.split(r"(?<=[a-z0-9)\u201d][.!?])\s+(?=[A-Z\u201c])", ln):
            if s.strip(): yield s.strip()


def inventory():
    L = ["# What a generated proposal can say, and where each statement comes from", "", "Written by `backend/qa/provenance.py` from the same table the tests use. Internal.", "",
         "A test exports real Word, print and ZIP files and fails if any sentence in them is not in this table and is not made of the contractor's or the solicitation's own words.", "", "## Statements the app writes", "", "| About | Example | Where the facts come from | When it may stay in a final file |", "|---|---|---|---|"]
    L += [f"| {r['topic']} | {r['example']} | {r['source']} | {r['condition']} |" for r in RULES]
    L += ["", "Everything else in a proposal is the contractor's own notes, tidied into sentences, or words quoted from the solicitation.", "", "## Statements the app never writes on its own", "", "| About | Rule |", "|---|---|"] + [f"| {a} | {b} |" for a, b in NOT_CLAIMED]
    return "\n".join(L) + "\n"


if __name__ == "__main__": print(inventory(), end="")
