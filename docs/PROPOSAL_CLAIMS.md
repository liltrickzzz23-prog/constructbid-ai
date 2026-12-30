# What a generated proposal can say, and where each statement comes from

Written by `backend/qa/provenance.py` from the same table the tests use. Internal.

A test exports real Word, print and ZIP files and fails if any sentence in them is not in this table and is not made of the contractor's or the solicitation's own words.

## Statements the app writes

| About | Example | Where the facts come from | When it may stay in a final file |
|---|---|---|---|
| Offer | Example Co submits this offer for the solicitation named above. | Contractor profile; Official solicitation | Always. States only that an offer is made |
| Price total | Our total quoted price is $48,250.00. | Calculated | Only when every price line is filled in; the sum is rechecked against the table |
| Price total | Our price is itemized in the schedule above. | General wording | Used when no total can be worked out; a marker asks for it |
| Amendments | We acknowledge amendments 0001 and 0002. | Official solicitation; Contractor's answers | Clean only after the contractor marks every amendment acknowledged; otherwise carries a CONFIRM marker |
| Offer validity | This offer remains valid for 90 calendar days from the due date. | Contractor's answers | The number of days the contractor entered; otherwise an ADD marker |
| Contact | Please direct questions about this offer to Dana Reyes, President. | Contractor's answers | The contact the contractor entered |
| Letter layout | Subject: Solicitation W912-27-R-0001, Replace Roof | General wording | Address, subject, closing and signature lines. The app prints the name; it never signs |
| Company | Example Co performs roofing and HVAC work in Virginia. | Contractor profile | Services and states from the profile |
| Years in business | The company has been in business for 14 years and employs 38 people. | Contractor's answers | Only if the contractor entered a number |
| Employees | We employ 38 people. | Contractor's answers | Only if the contractor entered a number |
| Bonding capacity | Our single-project bonding capacity is $2 million. | Contractor profile; Needs confirmation | The amount from the profile, with a CONFIRM marker that the surety supports this job. Never says a bond is approved |
| Certifications | Example Co holds the following certifications: HUBZone. | Contractor profile; Needs confirmation | Only certifications listed in the profile, with a CONFIRM marker to check SAM.gov |
| Small business | Example Co is a small business. | Contractor profile; Needs confirmation | Only if the contractor said yes, with a CONFIRM marker for this NAICS code |
| Registration numbers | Registration: UEI ABC123DEF456, CAGE code 1AB23. | Contractor profile | The UEI and CAGE the contractor entered. Doesn't say the registration is active |
| Scope | The Example Agency needs a contractor to: | Official solicitation | The solicitation's own scope sentences, shortened |
| Conditions | These conditions shape how we plan the work: | Official solicitation | Quoted from the notice |
| Conditions and plan | These conditions shape the work, and this is how we will meet them: | Official solicitation; Contractor's answers | Only when the contractor answered at least one condition. 'Our plan' is followed by their words |
| Reasons | Why this offer fits the project: | Contractor's answers | Only when the contractor gave reasons. The list is their words, at most three |
| Risks | The risks we see, and our answer to each: | Contractor's answers | Only when the contractor named risks |
| Site visit | Our team attended the site visit. | Contractor's answers; Needs confirmation | Only if the contractor answered yes, with a CONFIRM marker |
| List leads | We will carry out the work in this order: | General wording | Introduces what the contractor wrote. Makes no claim of its own |
| Material and subcontractor status | We have requested supplier quotes for these materials. | Contractor's answers | Says exactly the status the contractor chose. 'Written confirmation' adds a CONFIRM marker |
| Key people | Proposed project manager: Dana Reyes. | Contractor's answers | Names the contractor entered. 'Proposed' unless they said the person works there or agreed in writing |
| Key people | The superintendent will be on site at all times while work is in progress. | Contractor's answers | Only if the contractor answered yes. If the solicitation requires it and there is no answer, a CONFIRM marker blocks the final |
| Requirements table | See the table of forms and documents | General wording | Column headings, and pointers to the section or form that handles a requirement |
| Schedule | We will complete the work within 95 calendar days after notice to proceed. | Contractor's answers | The contractor's own duration |
| Schedule | The solicitation allows 120 days, 25 more than we plan to use. | Calculated; Official solicitation | Comparison with the period of performance in the notice |
| Schedule | Days 1 to 35: Submittals and mobilization (35 days). | Calculated | Day numbers from the contractor's phases, only when they add up |
| Quality and safety lead | Luis Ortega is responsible for safety on site. | Contractor's answers | The person the contractor named |
| Safety record | Safety record: EMR 0.82 (2025). | Contractor's answers; Needs confirmation | Only numbers the contractor entered, with a CONFIRM marker |
| Wage determination | Our price uses the wage determination that applies to this solicitation. | Contractor's answers; Needs confirmation | Only if the contractor answered yes, with a CONFIRM marker for county and construction type |
| Past performance | Customer: Example Agency | Contractor's past performance records | Copied from records the contractor saved and selected. Missing parts are ADD markers |
| Requirements list | Bid guarantee (bid bond, SF 24): see the table of forms and documents. | Official solicitation | Points to where a requirement is handled. Doesn't say it is met |
| Eligibility | Set-aside: HUBZone: The offeror states that it holds HUBZone status. | Contractor profile; Needs confirmation | 'The offeror states...' only after the contractor confirms it for this offer. 'SAM.gov listed...' only from a stored lookup with its date |
| Documents | These are the forms and documents for this offer and how each one reaches the agency. | Documents recorded on the Package tab | Taken live from the Package tab at export |
| Documents | Enclosed as a separate file | Documents recorded on the Package tab | Enclosed: a real file goes in the ZIP |
| Bond and form delivery | Scheduled for separate delivery by courier, from our surety, on March 2, 2027. Delivery not yet confirmed | Documents recorded on the Package tab | A plan always says so, with its date |
| Bond and form delivery | Sent separately by courier on March 1, 2027. Delivery not yet confirmed | Documents recorded on the Package tab | Needs the date it was sent. 'Received' also needs the date it arrived |
| Documents | Signed by the offeror. No copy is enclosed in this package | Documents recorded on the Package tab | Contractor said it is done; no file is attached |
| Page layout | Technical and price proposal | General wording | Cover page, headers, footers, table headings |

Everything else in a proposal is the contractor's own notes, tidied into sentences, or words quoted from the solicitation.

## Statements the app never writes on its own

| About | Rule |
|---|---|
| Insurance coverage | Never generated. A sentence the contractor types is flagged unless something they entered supports it. |
| Government approvals | Never generated. 'Approved' or 'delivered' materials are flagged. |
| Equipment ownership | Only when the contractor wrote that they own it. |
| Compliance | Never stated. The requirements list points to sections; it doesn't say a requirement is met. |
| Bond approval | Never generated. The capacity is the profile's number; approval belongs to the surety. |
| Lowest price, guarantees, warranties | Never generated. Flagged if typed. |
