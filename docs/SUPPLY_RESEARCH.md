# State and local supply research (Dec 25, 2026)

Desk research from public web pages, plus one read-only staging measurement of two open datasets. No agency or
vendor was contacted, nothing was registered for or bought, and no site's controls were bypassed. "Accessible" means
anyone can read it. "Reusable" means the publisher explicitly allows republishing it in a commercial product. Only a
published license counts as reusable; a page being public does not.

## What each area uses

| Area | Where notices are posted | Notifications | Reusable? |
|---|---|---|---|
| Virginia (statewide) | eVA, the Commonwealth's portal, used by most cities, counties and school divisions below | Free eVA vendor registration with commodity alerts | Not established. No open license found |
| Hampton | eVA | eVA alerts | Not established |
| Newport News (city) | OpenGov Procurement portal | Free "Subscribe" on the portal | Not established |
| Newport News Public Schools | eVA and PDFs on its own site | eVA alerts | Not established |
| Norfolk | City website, OpenGov and eVA; no registration or fee needed to respond | OpenGov or eVA alerts | Not established |
| Norfolk Airport Authority | Its own website | None found | Not established |
| Virginia Beach (city) | City supplier portal (registration required) | Through the supplier portal | Not established |
| Virginia Beach City Public Schools | Beacon Bid only (free) | Beacon Bid alerts | Not established |
| Chesapeake | DemandStar (registration optional) | DemandStar email alerts | Not established |
| Suffolk (city) | City bid search page and eVA | eVA alerts | Not established |
| Suffolk Public Schools | eVA | eVA alerts | Not established |
| Portsmouth (city and schools) | eVA | eVA alerts | Not established |
| Richmond | OpenGov for electronic bids, eVA for the rest; a projected-opportunities list | OpenGov or eVA alerts | Contract data on the Richmond Open Data Portal (contracts, not open solicitations); license not checked |
| Fairfax County | Own site and eVA; electronic submission through Bonfire | eVA alerts | Not established |
| Fairfax County Public Schools | Bonfire (Euna Procurement) | Bonfire alerts | Not established |
| Fairfax City | Own site and eVA | eVA alerts | Not established |
| Arlington County | PRISM+ for formal bids, eVA for informal | Through PRISM+ | Not established |
| Loudoun County | Own site and iSupplier | Notices to registered vendors | Not established |
| Washington DC (OCP) | DC contracts portal; "Solicitations from PASS" on Open Data DC | Not checked | Yes: Creative Commons Attribution, with download and REST API |
| WMATA | Supplier portal (registration required) | Quarterly opportunities newsletter | Not established |
| MWAA (Reagan and Dulles airports) | Public "current opportunities" page and its contract system | Not checked | Not established |
| Montgomery County, MD | BidNet Maryland Purchasing Group; "Solicitations" dataset on dataMontgomery (daily, 7 years) | BidNet alerts (free account) | Public dataset with JSON and CSV download; the license field shown on data.gov is empty, so commercial reuse is not established |

Not yet covered: Prince William County and Alexandria, DC Public Schools and DGS separately, Prince George's,
Baltimore City and County, Anne Arundel and Howard counties, universities, housing authorities, Hampton Roads Transit,
GRTC, HRSD, WSSC, DC Water and state DOT lettings. These are the next searches.

## Measured volumes (staging probe, Dec 25 04:16 UTC, read only)
- Montgomery County, MD: 1,271 solicitations from 2019 on, about 165 to 225 a year. Between 37 and 51 a year match
  construction words, and the dataset also has its own construction flag. Fields: number, type, description,
  department, issuance and closing dates, status and a local small business indicator. No place of performance and
  no value.
- DC OCP PASS: the probe stopped at 20,000 rows. Rows are per commodity line, so one solicitation can appear several
  times, and the yearly counts after 2022 are probably cut off by that limit. These numbers don't show DC's real
  volume. A proper count needs a query filtered by date on the API.

## Top 3 lawful routes
1. Contractor-forwarded alerts. The contractor signs up for free eVA, OpenGov, Bonfire, BidNet or DemandStar alerts
   in their own name and forwards them to ConstructBid. This covers almost every area above and doesn't depend on
   anyone's reuse terms, because the contractor is passing on mail sent to them. It needs the email intake feature
   (R8, blocked on sample emails and a receiving address).
2. Contractor CSV imports. Already built, with formula stripping and the source file recorded. It works today for
   any portal that lets a vendor export results.
3. Open-licensed datasets. DC's PASS data is CC BY and has an API, so it could be loaded with attribution. Montgomery
   County's data is easy to read, but reuse needs written confirmation of its license first.

## What wasn't done, and why
- No prototype was built. Only DC is clearly licensed, and the probe shows its open-solicitation volume needs a
  better measurement before it's worth building for.
- The terms of use of eVA, OpenGov, Bonfire, BidNet and DemandStar were not read in full. No automated collection
  from those portals should be built without that review.
- No state or local coverage is advertised anywhere.

# Update, Dec 29, 2026: the areas that were left

Public pages only. Nothing was registered for, contacted, bought or scraped. "Reusable" keeps the meaning above: a published
license. Where I read only a search excerpt and not the full terms, the row says so.

| Buyer | Where construction bids are posted | See bids without an account? | Feed or export | Commercial reuse | Cost to a vendor |
|---|---|---|---|---|---|
| North Carolina (state agencies, universities, community colleges, schools, some local governments) | eVP, evp.nc.gov. Construction is entered like everything else | Yes. An account is needed only to respond | None documented. Nightly emails to registered vendors | Its terms don't mention scraping, copying or commercial use either way; guidelines posted elsewhere are included by reference and weren't found. Not a license | Free |
| NCDOT | Monthly central letting pages and division lettings | Yes, documents download | PDFs | Not established | Free; bidders must prequalify and join the interested parties list |
| Maryland (state) | eMMA. Everything over $15,000 must be posted there | Yes, public solicitations page | Old bid files for fiscal 2012 to 2019 only, on opendata.maryland.gov, with no license stated | Not established | Free |
| Maryland DOT SHA, MTA, MDTA | eMMA, with SHA bids submitted on Bid Express. MDTA also publishes an upcoming list (PDF) | Partly. SHA's page says eMMA login is needed to browse its contracts | SHA advertisement schedule page | Not established | Bid Express charges vendors; the amount wasn't checked |
| Virginia open data (eVA) | data.virginia.gov yearly files | Yes | CSV | Not checked. They hold **purchase orders, not open bids**, so they help award history only | Free |
| Virginia public universities (Virginia Tech, GMU, VCU, UVA) | Virginia Tech and GMU point to eVA. VCU uses eVA plus an e-Builder portal. UVA also posts its own advertisements as Word files | Yes | None | Not established | Free |
| Washington DC | Open Data DC, "Solicitations from PASS" | Yes | CSV, GeoJSON and a query API | **Yes, Creative Commons Attribution 4.0** | Free |
| DC General Services, DC Public Schools | Their own pages, separate from the dataset above | Yes | None found | Not established | Free |
| DC Water | Oracle vendor portal, a public solicitations list and a forecast page | List yes; its instructions say to register to view details | None | Not established | Free |
| WSSC Water | Supplier portal. A public projected list gives type, date and dollar value | Summary only; full documents need registration | HTML and PDF projected list | Not established | Free |
| Baltimore City | Workday for most purchases. Construction and public works bid books are bought from the city | No | None | Not established | Bid books cost money |
| Baltimore County | OpenGov portal; public works has its own list | Yes | OpenGov subscription emails | OpenGov terms not read | Free |
| Howard County | County page and PlanetBids | Yes | None | PlanetBids terms not read | Free |
| Prince George's, Anne Arundel | Their own purchasing pages | Not verified this time | None found | Not established | Not checked |
| Norfolk Redevelopment and Housing Authority | Bonfire portal | Registration for alerts | Bonfire alerts | Not established | Free |
| Raleigh Housing Authority | Its bid status page. Real trade work: HVAC replacement, unit turns, electrical grounding, flooring | Yes | PDFs | Not established | Free |
| GRTC (Richmond transit) | Beacon Bid | Yes, free form to download | Beacon alerts | Not established | Free |
| Hampton Roads Transit | Its own procurement portal | Not verified | None found | Not established | Not checked |

Still not covered: Prince William County, Alexandria, HRSD, Baltimore and Richmond housing authorities, VDOT letting terms.

## DC, measured
Read Dec 29 from the open dataset (`backend/scripts/dc_volume.py`, counts only, nothing stored): 1,507 separate solicitations opened
from January 2025 to December 2026, about 63 a month. Between 2 and 14 a month use construction words, 6 on average, and some of
those are false (a tools and supplies order, for example). Records with no open date were left out, and at least some DDOT
construction bids have none, so this is a low count. DC General Services and Public Schools aren't in it.

## What is practical, in order
1. **DC open dataset.** Legal today with a credit line. Roughly two days of work: a daily read, a mapping of DC's commodity codes to trades,
   and its own label so it is never mixed up with SAM.gov. Worth about 6 bids a month across all trades, so it proves the
   machinery more than it fills a list.
2. **Alerts the contractor forwards** from eVA, eVP, OpenGov, Bonfire and Beacon. Covers far more. The intake code exists; it needs
   a receiving address (small cost, your approval) and ten or so real sample emails.
3. **Ask for permission in writing**: Virginia DGS for eVA, North Carolina for eVP, Maryland for eMMA, Montgomery County for its dataset.
   One letter each. These four would cover most of the Mid-Atlantic. Not sent; you'd have to approve contacting them.
4. **Not worth it now**: portals that need a login or sell documents (Baltimore City, WSSC, Bid Express), and any scraping of commercial portals.

No state or local coverage exists in the product and none is advertised.

Pages read: eprocurement.nc.gov (terms of use, vendor training), connect.ncdot.gov, procurement.maryland.gov, roads.maryland.gov, mdta.maryland.gov,
catalog.data.gov (eMaryland Marketplace, Solicitations from PASS), eva.virginia.gov and data.virginia.gov, facilities.vt.edu, facilities.gmu.edu,
procurement.vcu.edu, fm.virginia.edu, wsscwater.com, dcwater.com, baltimorecity.gov, baltimorecountymd.gov, howardcountymd.gov, nrha.us, rhanc.gov, ridegrtc.com.
