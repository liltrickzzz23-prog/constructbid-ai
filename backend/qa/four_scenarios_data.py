"""The fictional companies, records, answers and prices behind the four proposal scenarios. No person, company, contract or reference here is real."""
from fixtures_solicitations import ROOF_RFP, ROOF_RFP_TEXT, HVAC_RFQ, HVAC_RFQ_TEXT, ELEC_RFP, ELEC_RFP_TEXT, BOILER_RFP, BOILER_RFP_TEXT

ATLANTIC = {"name": "Atlantic Mechanical & Construction (fictional)", "naics": ["236220", "238220", "238160"], "services": ["HVAC", "commercial renovation", "roofing"],
            "regions": ["VA", "MD", "DC"], "bonding_capacity": 2_000_000, "aggregate_bonding": 6_000_000, "uei": "ATLMC4K7Q2N8", "cage_code": "9ZX41",
            "role_pref": "prime", "small_business": True, "website": "atlanticmc.example", "business_zip": "23502"}
HARBOR = {"name": "Harbor Point Builders (fictional)", "naics": ["236220"], "services": ["general construction"], "regions": ["MD"]}
PP = [
    {"project_name": "Building 214 Roof Replacement, Joint Base Example (fictional)", "customer": "U.S. Army Corps of Engineers, Norfolk District (fictional contract)",
     "location": "Joint Base Example, VA", "contract_number": "W91236-24-C-9001 (fictional)", "contract_value": 1180000, "start_date": "2024-04", "end_date": "2024-10",
     "scope": "Removal of 32,000 square feet of built-up roofing and installation of a 60-mil fully adhered TPO system with tapered polyiso insulation on an occupied administrative building.",
     "work_performed": "Self-performed tear-off, insulation and membrane work; subcontracted sheet metal coping.",
     "outcome": "Completed nine days before the contract completion date; final inspection closed with no deficiencies.",
     "reference_name": "Jordan Ellis, Contracting Officer's Representative (fictional)", "reference_contact": "jordan.ellis@example.mil, 757-555-0110"},
    {"project_name": "Central Library Roof and HVAC Renewal, City of Example (fictional)", "customer": "City of Example Public Works (fictional)", "location": "Example, MD",
     "contract_value": 860000, "start_date": "2023-02", "end_date": "2023-09",
     "scope": "Replacement of a 21,000 square foot modified bitumen roof with TPO and replacement of four rooftop HVAC units while the library stayed open.",
     "work_performed": "General contractor; self-performed roofing and HVAC installation.", "outcome": "Completed on schedule within the original contract value.",
     "reference_name": "Morgan Hale, Project Manager (fictional)", "reference_contact": "mhale@example.gov, 410-555-0177"},
    {"project_name": "Clinic Rooftop Unit Replacements, Example Health System (fictional)", "customer": "Example Health System (fictional)", "location": "Example, VA",
     "contract_value": 410000, "start_date": "2025-03", "end_date": "2025-06",
     "scope": "Replacement of three 10-ton and two 15-ton packaged rooftop units, curb adapters and controls at an operating outpatient clinic.",
     "work_performed": "Self-performed mechanical and roofing tie-ins; subcontracted controls programming.", "outcome": "Completed with no unplanned outages to clinic operations.",
     "reference_name": "Casey Morgan, Facilities Director (fictional)", "reference_contact": "cmorgan@example.org, 757-555-0190"},
]
ROOF_ANSWERS = {
    "signer": "Dana Reyes, President", "poc": "Dana Reyes, President, 757-555-0142, dana.reyes@atlanticmc.example", "validity_days": "90",
    "years": "14", "employees": "38",
    "strengths": "self-perform roofing and HVAC crews; most work on occupied government and municipal buildings; in-house safety manager",
    "site_known": "building is a two-story administrative building with rooftop units over the east wing; only crane access is the north parking lot",
    "site_visit_done": "yes",
    "approach": ("mobilize and set up staging in north lot w/ approved crane plan; remove existing BUR down to deck in sections we can dry-in the same day; "
                 "survey deck and replace damaged deck only as directed by the COR; replace wet insulation identified by infrared survey; "
                 "install tapered polyiso and 60-mil fully adhered TPO per specs; replace drains, flashings, curbs and coping; install walkway pads at RTUs; "
                 "final inspection w/ COR and manufacturer"),
    "materials": "60-mil fully adhered TPO membrane and tapered polyiso insulation as specified; manufacturer to be selected from the specification's approved list",
    "equipment": "rent a 40-ton crane for loading; own two roof hoists and material carts",
    "protection": "keep building watertight every night; protect HVAC intakes from fumes and dust; barricade drop zones; keep egress routes open",
    "inspections": "daily foreman inspection of seams; manufacturer inspection at 50% and final; infrared survey before closing each section",
    "duration": "95", "phases": "submittals, material order and mobilization, 35 days; east wing roof, 25 days; west wing roof, 25 days; closeout, 10 days",
    "long_lead": "TPO membrane and tapered insulation, about 4 weeks after submittal approval",
    "safety_lead": "Luis Ortega, Safety Manager (fictional)",
    "hazards": "fall hazards at roof edges, controlled with guardrail and warning lines; crane lifts under a lift plan; asbestos mastic at curbs abated by a licensed subcontractor before our work",
    "lead_plan": "submit TPO and insulation product data in the first week after notice to proceed; order material the day submittals are approved; complete curb abatement and the deck survey while material is on order",
    "subs": "licensed asbestos abatement at the curbs; sheet metal coping",
    "wd_used": "yes", "qc": "foreman checklist each day; QC manager reviews submittals; punch list walk before final",
}
ROOF_PRICE = [{"clin": "0001", "description": "Building 70 roof replacement, complete, per the Statement of Work", "qty": "1", "unit": "LS", "unit_price": "1486500"},
              {"clin": "0002", "description": "Replace wet insulation beyond base quantity (unit price)", "qty": "2000", "unit": "SF", "unit_price": "6.75"}]
QUOTE_ANSWERS = {"signer": "Dana Reyes, President", "poc": "Dana Reyes, President, 757-555-0142, dana.reyes@atlanticmc.example", "validity_days": "60",
                 "approach": ("remove and dispose of existing 10-ton packaged rooftop unit; furnish and install one new 10-ton packaged unit with curb adapter; "
                              "reconnect power and controls; start up, test and balance; train facility staff"), "wd_used": "yes"}
QUOTE_PRICE = [{"clin": "0001", "description": "Remove and replace one 10-ton rooftop packaged HVAC unit, complete", "qty": "1", "unit": "LS", "unit_price": "48250"}]

VOLT = {"name": "Volt and Panel Electric (fictional)", "naics": ["238210"], "services": ["electrical"], "regions": ["VA"], "bonding_capacity": 1_500_000, "aggregate_bonding": 3_000_000, "uei": "VLTPNL8K2Q41", "cage_code": "8VP27", "role_pref": "prime", "small_business": True, "business_zip": "23220"}
ELEC_ANS = {"signer": "Priya Shah, Owner", "poc": "Priya Shah, Owner, 804-555-0128, priya@voltpanel.example", "validity_days": "90", "years": "11", "employees": "16", "strengths": "licensed master electrician on every job; switchgear and service work in occupied buildings",
    "approach": "field verify existing gear and conduit; submit switchgear shop drawings and product data; build temporary power for critical loads; remove existing switchgear during the approved weekend outage; set and terminate new switchgear; acceptance testing by an independent testing firm; energize and commission; turn over O&M manuals and train staff",
    "materials": "480-volt, 2,000-amp switchgear with metering as specified", "materials_status": "quoted", "equipment": "rent a 200 kW temporary generator; own gear dollies and hoists", "protection": "keep temporary power on critical loads; barricade the electrical room; 14 days written notice before every outage",
    "inspections": "torque check of every termination; insulation resistance test; primary injection test of main breaker", "pm_name": "Priya Shah, 18 years in commercial electrical construction", "super_name": "Tom Weller, 14 years running electrical service work, including two switchgear replacements in occupied buildings",
    "quals": "Tom Weller holds an OSHA 30 card dated 2025; Priya Shah holds a Virginia master electrician license", "super_full": "yes", "staff_status": "employed", "crew": "6", "duration": "210", "before_work": "approved outage plan; submittal approval; base access for the crew",
    "phases": "submittals and engineering, 30 days; switchgear procurement and temporary power preparation, 130 days; switchgear installation, 25 days; testing and commissioning, 15 days; closeout and O&M manuals, 10 days",
    "long_lead": "switchgear, 16 weeks after submittal approval", "submittal_day": "14", "review_days": "14", "subs": "independent acceptance testing firm", "subs_status": "requested", "self_perform": "all electrical removal and installation", "sub_coord": "superintendent walks the test plan with the testing firm a week before the outage",
    "qc": "foreman checks each day's work against the drawings", "qc_who": "Tom Weller, who can stop the work", "qc_points": "before the outage; before energizing; before turnover", "safety_lead": "Tom Weller", "hazards": "arc flash, controlled by working de-energized under lockout; lifting heavy gear with rated hoists", "safety_docs": "outage plan and lockout plan before each shutdown; daily huddle", "wd_used": "yes",
    "site_known": "electrical room has one 42-inch door, so gear must be split for delivery", "pm": "Priya Shah runs the job and is the government's one point of contact", "reporting": "weekly email with a three-week look-ahead", "changes": "written question the same day; no extra work until the contracting officer approves it"}
ELEC_PP = [{"project_name": "Service and Switchgear Replacement, Example Medical Tower (fictional)", "customer": "Example Health System (fictional)", "location": "Example, VA", "contract_value": 610000, "start_date": "2024-01", "end_date": "2024-08", "scope": "Replacement of a 480-volt, 1,600-amp main switchgear lineup in an occupied medical office building.", "work_performed": "Self-performed removal, installation and temporary power.", "outcome": "Two weekend outages, both restored on time."}]
BOIL_ANS = {**ROOF_ANSWERS, "site_known": "boilers sit in a ground-floor mechanical room with an areaway hatch", "site_visit_done": "", "approach": "isolate and drain the old system; remove two cast-iron boilers in sections; set two condensing boilers on existing pads; install pumps, venting and controls; start up; test and balance; train maintenance staff",
    "materials": "two condensing boilers, pumps, stainless venting and controls as specified", "materials_status": "requested", "equipment": "rent a chain fall and gantry; own pipe threading equipment", "protection": "keep the first floor open; dust barrier at the mechanical room; hot work permits", "inspections": "pressure test of new piping; combustion analysis at start-up; test and balance report",
    "duration": "88", "phases": "submittals, 20 days; demolition of boilers, 10 days; boiler installation, 40 days; start-up, testing and balance, 12 days; closeout, 6 days", "long_lead": "condensing boilers, 2 weeks after submittal approval", "submittal_day": "2", "review_days": "10", "lead_plan": "", "before_work": "notice to proceed dated so that work inside the building falls within the summer break; hot work permit from the college",
    "hazards": "hot work, controlled by permit and fire watch; heavy lifts with rated rigging; confined areaway", "safety_lead": "Luis Ortega, Safety Manager (fictional)", "subs": "test and balance; controls programming", "subs_status": "planned"}
ROOF_FINAL = {**ROOF_ANSWERS, "materials_status": "quoted", "subs_status": "requested", "site_visit_done": "", "before_work": "installation access for the crew through the visitor center; accident prevention plan accepted"}
BOIL_PRICE = [{"clin": "0001", "description": "Boiler plant replacement, complete, lump sum", "qty": "1", "unit": "LS", "unit_price": "684000"}]
ELEC_PRICE = [{"clin": "0001", "description": "Replace main switchgear, Building 12, complete", "qty": "1", "unit": "LS", "unit_price": "548700"}]
CASES = {"quote": {"company": ATLANTIC, "opp": HVAC_RFQ, "text": HVAC_RFQ_TEXT, "answers": QUOTE_ANSWERS, "price": QUOTE_PRICE, "pp": []},
         "two_part": {"company": VOLT, "opp": ELEC_RFP, "text": ELEC_RFP_TEXT, "answers": ELEC_ANS, "price": ELEC_PRICE, "pp": ELEC_PP},
         "volumes": {"company": ATLANTIC, "opp": ROOF_RFP, "text": ROOF_RFP_TEXT, "answers": ROOF_FINAL, "price": ROOF_PRICE, "pp": PP},
         "boiler": {"company": ATLANTIC, "opp": BOILER_RFP, "text": BOILER_RFP_TEXT, "answers": BOIL_ANS, "price": BOIL_PRICE, "pp": PP}}
