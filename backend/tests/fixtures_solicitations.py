"""Fictional solicitations for tests and demonstrations. Agencies, numbers, places and people are invented.
No holdout notice is used anywhere."""

ROOF_RFP = {
    "title": "Building 70 Roof Replacement, Fort Example (fictional)",
    "agency": "DEPT OF DEFENSE.DEPT OF THE ARMY.W2SD ENDIST BALTIMORE",
    "naics": "238160", "psc_code": "Z2JZ", "set_aside": "Total Small Business Set-Aside (FAR 19.5)",
    "sam_type": "Solicitation", "sam_sol_number": "W912DR27R9001", "sam_notice_id": "fict-roof-0001",
    "due_date": "2027-03-04", "response_deadline_raw": "2027-03-04T14:00:00-05:00",
    "pop_city": "Fort Example", "pop_state": "MD", "value": 0,
}
ROOF_RFP_TEXT = """This is a Request for Proposals (RFP) for the replacement of the roof on Building 70, Fort Example, Maryland. This acquisition is a total small business set-aside.
The Contractor shall remove the existing built-up roof system down to the structural deck, replace all wet or damaged insulation, and install a new 60-mil fully adhered TPO membrane roof system with tapered insulation.
The Contractor shall replace all roof drains, flashings, curbs and coping, and install new walkway pads at the rooftop mechanical units.
The building will remain occupied during construction and work shall be performed between 7:00 a.m. and 5:00 p.m., Monday through Friday.
All contractor personnel must obtain installation access through the visitor center and comply with DBIDS requirements.
The period of performance is 120 calendar days after notice to proceed.
The contractor shall submit an Accident Prevention Plan in accordance with EM 385-1-1 before starting work.
Asbestos-containing roofing mastic may be present at the existing curbs and shall be abated by a licensed abatement contractor.
A site visit will be held on February 10, 2027 at 10:00 a.m.; attendance is strongly encouraged but not mandatory.
Questions must be submitted by email no later than February 17, 2027 at 2:00 p.m. Eastern time.
Award will be made on a best value trade-off basis; technical approach and past performance, when combined, are approximately equal to price.
Offerors shall provide three (3) similar projects completed within the past five (5) years for the past performance evaluation.
The technical volume shall not exceed 15 pages. Proposals shall use 12-point Times New Roman font with one-inch margins.
Proposals shall be submitted by email to roofing.bids@example.mil no later than the response date.
Volume I - Technical Approach; Volume II - Past Performance; Volume III - Price.
Offerors shall complete and sign the SF 1442 and acknowledge Amendment 0001 and Amendment 0002.
A bid guarantee of 20 percent of the bid price is required. Performance and payment bonds will be required after award.
This project is subject to the Davis-Bacon Act; pricing shall use the attached wage determination MD20270001.
Offers received after the deadline will not be considered. See attached Statement of Work and drawings."""

HVAC_RFQ = {
    "title": "Replace Rooftop HVAC Unit, Example VA Clinic (fictional)",
    "agency": "VETERANS AFFAIRS, DEPARTMENT OF.VETERANS AFFAIRS, DEPARTMENT OF.NETWORK CONTRACT OFFICE 6 (36C246)",
    "naics": "238220", "psc_code": "J041", "set_aside": "Total Small Business Set-Aside (FAR 19.5)",
    "sam_type": "Combined Synopsis/Solicitation", "sam_sol_number": "36C24627Q9002", "sam_notice_id": "fict-hvac-0002",
    "due_date": "2027-02-19", "response_deadline_raw": "2027-02-19T15:00:00-05:00",
    "pop_city": "Example", "pop_state": "VA", "value": 0,
}
HVAC_RFQ_TEXT = """This is a combined synopsis/solicitation for commercial services prepared in accordance with FAR Part 13. Quotes are being requested and a written solicitation will not be issued.
The contractor shall remove and dispose of one existing 10-ton rooftop packaged HVAC unit and furnish and install one new 10-ton unit, including curb adapter, electrical reconnection, startup and testing.
Award will be made to the lowest price technically acceptable quote. Technical acceptability will be determined from a brief description of the equipment offered.
Quoters shall complete the SF 1449 and the price schedule. Quotes shall be emailed to clinic.contracting@example.va.gov.
Pricing shall use the attached wage determination. Quotes received after the due date will not be considered."""


# Dec 29 assignment: a technical and price proposal, and a solicitation that is amended after the proposal is finished.
ELEC_RFP = {
    "title": "Replace Main Electrical Switchgear, Building 12, Example Research Center (fictional)",
    "agency": "NATIONAL AERONAUTICS AND SPACE ADMINISTRATION.EXAMPLE RESEARCH CENTER", "naics": "238210", "psc_code": "Z2AA", "set_aside": "Total Small Business Set-Aside (FAR 19.5)",
    "sam_type": "Solicitation", "sam_sol_number": "80EXRC27R9003", "sam_notice_id": "fict-elec-0003", "due_date": "2027-02-25", "response_deadline_raw": "2027-02-25T16:00:00-05:00", "pop_city": "Example", "pop_state": "VA", "value": 0,
}
ELEC_RFP_TEXT = """This is a Request for Proposals (RFP) for replacement of the main electrical switchgear in Building 12, Example Research Center, Virginia.
The Contractor shall remove the existing 1960s switchgear and furnish and install new 480-volt, 2,000-amp switchgear with metering, reusing the existing conduit where the drawings allow.
The Contractor shall perform acceptance testing and commissioning of the new switchgear before turnover and provide operation and maintenance manuals.
The building will remain occupied. Each power outage shall be limited to one weekend and requires 14 days written notice to the Facilities Manager.
The Contractor shall provide a full-time superintendent on site at all times while work is in progress.
The period of performance is 210 calendar days after notice to proceed.
The Government will review submittals within 14 calendar days of receipt.
Offerors shall submit a technical proposal and a price proposal. The technical proposal shall not exceed 10 pages, using 11-point Arial font and one-inch margins, with pages numbered.
Award will be made to the lowest price technically acceptable offeror. Technical acceptability will be based on the technical approach, the schedule and the qualifications of the superintendent.
Offerors may include product literature with the technical proposal.
Offerors shall complete and sign the SF 1442. A bid guarantee of 20 percent of the bid price is required.
Pricing shall be firm-fixed-price and shall use the attached wage determination.
Proposals shall be submitted by email to switchgear@example.nasa.gov. Late proposals will not be considered."""
BOILER_RFP = {
    "title": "Boiler Plant Replacement, Example Community College (fictional)", "agency": "Example Community College (fictional)", "naics": "238220", "psc_code": "", "set_aside": "",
    "sam_type": "", "sam_sol_number": "ECC-2027-014", "sam_notice_id": "", "due_date": "2027-02-12", "response_deadline_raw": "2027-02-12T14:00:00-05:00", "pop_city": "Example", "pop_state": "VA", "value": 0,
}
BOILER_RFP_TEXT = """Request for Proposals for replacement of the boiler plant in the Student Center at Example Community College.
The Contractor shall remove two existing cast-iron boilers and furnish and install two new condensing boilers, pumps, venting and controls.
The Contractor shall start up, test and balance the new system and train college maintenance staff.
Work shall be completed during the summer break and the building will remain open on the first floor.
The period of performance is 90 calendar days after notice to proceed.
Offerors shall submit a technical proposal and a price proposal by email to purchasing@example-cc.edu.
Award will be made on a best value basis considering technical approach, past performance and price.
Offerors shall provide two (2) similar projects completed within the past five (5) years.
The price proposal shall be a lump sum price.
Offerors shall submit a bid bond of 5 percent of the bid price.
Proposals received after the deadline will not be accepted."""
BOILER_AMENDMENT = {"amendment_no": "0001", "due_date": "2027-02-19", "due_time": "16:00", "due_zone": "ET",
    "add_text": "The proposal due date is extended to February 19, 2027 at 4:00 p.m. Eastern time. Offerors shall also submit a certificate of insurance showing general liability coverage. "
                "The price proposal shall include unit prices for additional gas piping. The technical proposal shall not exceed 8 pages. The Contractor shall also replace the existing gas regulator serving the boilers."}


# Cycle 6: a small roofing job in one document, a general renovation, and a solicitation that contradicts itself.
SROOF_RFP = {
    "title": "Replace Roof, Building 9 Maintenance Shop, Camp Example (fictional)", "agency": "DEPT OF DEFENSE.DEPT OF THE ARMY.CAMP EXAMPLE", "naics": "238160", "psc_code": "Z2JZ", "set_aside": "Total Small Business Set-Aside (FAR 19.5)",
    "sam_type": "Solicitation", "sam_sol_number": "W912EX27R9010", "sam_notice_id": "fict-sroof-0010", "due_date": "2027-02-18", "response_deadline_raw": "2027-02-18T14:00:00-05:00", "pop_city": "Example", "pop_state": "VA", "value": 0,
}
SROOF_RFP_TEXT = """This is a Request for Proposals (RFP) to replace the roof of Building 9, a maintenance shop at Camp Example, Virginia.
The Contractor shall remove 12,400 square feet of existing modified bitumen roofing and wet insulation down to the metal deck.
The Contractor shall furnish and install new polyisocyanurate insulation and a 60-mil fully adhered TPO membrane, with new flashings, edge metal and two walkway pads.
The shop will remain in operation during the work. Working hours are 7:00 a.m. to 4:30 p.m., Monday through Friday.
The Contractor shall provide a 20-year manufacturer warranty.
The period of performance is 75 calendar days after notice to proceed.
Offerors shall submit a technical proposal and a price proposal by email to roof9@example.mil.
Award will be made on a best value basis. Technical approach, schedule and past performance, when combined, are significantly more important than price.
Offerors shall provide two (2) similar projects completed within the past five (5) years.
Offerors shall complete and sign the SF 1442. A bid guarantee of 20 percent of the bid price is required.
Pricing shall be firm-fixed-price and shall use the attached wage determination."""
RENO_RFP = {
    "title": "Renovate Second Floor Offices, Building 31, Example Federal Center (fictional)", "agency": "GENERAL SERVICES ADMINISTRATION.EXAMPLE REGION", "naics": "236220", "psc_code": "Z2AA", "set_aside": "Total Small Business Set-Aside (FAR 19.5)",
    "sam_type": "Solicitation", "sam_sol_number": "47EXAM27R9022", "sam_notice_id": "fict-reno-0022", "due_date": "2027-03-04", "response_deadline_raw": "2027-03-04T15:00:00-05:00", "pop_city": "Example", "pop_state": "MD", "value": 0,
}
RENO_RFP_TEXT = """This is a Request for Proposals (RFP) to renovate the second floor offices of Building 31, Example Federal Center, Maryland.
The Contractor shall demolish interior partitions, ceilings and flooring in 8,600 square feet of office space.
The Contractor shall construct new partitions, acoustical ceilings, carpet tile, paint and 14 doors, and modify the existing ductwork, sprinkler heads, lighting and power to suit the new layout.
The first and third floors will remain occupied. Noisy work shall be performed after 6:00 p.m. or on weekends.
Escort is required for all workers without a security clearance.
The work shall be performed in two phases so that half of the second floor remains available for storage.
The Contractor shall submit a safety plan before work begins.
The period of performance is 180 calendar days after notice to proceed.
Offerors shall submit a technical proposal and a price proposal by email to building31@example.gov. The technical proposal shall not exceed 15 pages, using 11-point Arial font.
Award will be made on a best value basis considering technical approach, management plan, key personnel, past performance and price.
Offerors shall provide two (2) similar projects completed within the past five (5) years.
Offerors shall complete and sign the SF 1442. A bid guarantee of 20 percent of the bid price is required.
Pricing shall be firm-fixed-price and shall use the attached wage determination."""
CONFLICT_RFP = {
    "title": "Replace Chilled Water Pumps, Building 5, Example Laboratory (fictional)", "agency": "NATIONAL INSTITUTES OF EXAMPLE (fictional)", "naics": "238220", "psc_code": "Z2DA", "set_aside": "Total Small Business Set-Aside (FAR 19.5)",
    "sam_type": "Solicitation", "sam_sol_number": "75EXAM27R9031", "sam_notice_id": "fict-conf-0031", "due_date": "2027-02-24", "response_deadline_raw": "2027-02-24T14:00:00-05:00", "pop_city": "Example", "pop_state": "MD", "value": 0,
}
CONFLICT_RFP_TEXT = """This is a Request for Proposals (RFP) to replace the chilled water pumps in Building 5, Example Laboratory, Maryland.
The Contractor shall remove three existing chilled water pumps and furnish and install three new 40-horsepower pumps with variable speed drives.
The laboratory will remain occupied and chilled water shall not be interrupted for more than four hours at a time.
The period of performance is 120 calendar days after notice to proceed.
All work, including final cleaning, shall be complete within 90 calendar days after notice to proceed.
Offerors shall submit a technical proposal and a price proposal by email to pumps@example.gov.
The technical proposal shall not exceed 10 pages. The technical proposal shall be limited to 6 pages including resumes.
Award will be made to the lowest price technically acceptable offeror.
Offers shall remain valid for 60 calendar days. The offer acceptance period shall be valid for not less than 120 calendar days.
Pricing shall be firm-fixed-price and shall use the attached wage determination."""
