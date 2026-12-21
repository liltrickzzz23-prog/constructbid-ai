"""One recommendation per opportunity, used by every screen and every email.

Two separate questions:
1. Trade match: is this the kind of work the company does? (NAICS code and the company's own trade words.)
2. Bid suitability: can this company practically bid it? (eligibility, geography, bonding, deadline, stage, and
   requirements read from the notice text.)

Every reason carries its evidence and where it came from:
  verified    published by SAM.gov in the notice's fields
  calculated  worked out from the company's profile against those fields
  ai          read from the notice text by AI, with a quote that the code found word for word in the source
  missing     not published, so it has to be checked before bidding

Rules that keep this honest:
- "Not eligible" only on clear evidence: a set-aside SAM.gov published that the profile does not list, or a notice
  that is closed. A small-business set-aside never makes a company ineligible here (size depends on revenue we don't have).
- Missing information never counts against a company; it is listed to verify and keeps a match from being called strong.
- AI-read requirements count only with a verified quote, and they raise a "potential blocker", never "not eligible".
- A contract vehicle's total ceiling (an IDIQ, MATOC or BOA) is never treated as the size of one job.
"""
import re
from datetime import date, datetime
from app import geo as GEO
from app import trades as TR

ZIP3 = [(5,5,"NY"),(6,9,"PR"),(10,27,"MA"),(28,29,"RI"),(30,38,"NH"),(39,49,"ME"),(50,54,"VT"),(55,55,"MA"),(56,59,"VT"),(60,69,"CT"),(70,89,"NJ"),
        (100,149,"NY"),(150,196,"PA"),(197,199,"DE"),(200,200,"DC"),(201,201,"VA"),(202,205,"DC"),(206,219,"MD"),(220,246,"VA"),(247,268,"WV"),(270,289,"NC"),
        (290,299,"SC"),(300,319,"GA"),(320,339,"FL"),(341,349,"FL"),(350,369,"AL"),(370,385,"TN"),(386,397,"MS"),(398,399,"GA"),(400,427,"KY"),(430,459,"OH"),
        (460,479,"IN"),(480,499,"MI"),(500,528,"IA"),(530,549,"WI"),(550,567,"MN"),(569,569,"DC"),(570,577,"SD"),(580,588,"ND"),(590,599,"MT"),(600,629,"IL"),
        (630,658,"MO"),(660,679,"KS"),(680,693,"NE"),(700,714,"LA"),(716,729,"AR"),(730,749,"OK"),(750,799,"TX"),(800,816,"CO"),(820,831,"WY"),(832,838,"ID"),
        (840,847,"UT"),(850,865,"AZ"),(870,884,"NM"),(885,885,"TX"),(889,898,"NV"),(900,961,"CA"),(967,968,"HI"),(969,969,"GU"),(970,979,"OR"),(980,994,"WA"),(995,999,"AK")]
def zip_state(z):
    m = re.match(r"\s*(\d{3})\d{2}", str(z or ""))
    if not m: return None
    n = int(m.group(1))
    return next((st for a, b, st in ZIP3 if a <= n <= b), None)

LABELS = {"strong": "Strong fit", "review": "Worth reviewing", "blocker": "Potential blocker", "outside": "Outside service area",
          "ineligible": "Not eligible", "watch": "Watch for future solicitation", "sub": "Subcontract lead", "weak": "Weak match", "noloc": "Location not stated", "closed": "Closed"}
TONE = {"strong": "good", "review": "info", "blocker": "warn", "outside": "muted", "ineligible": "bad", "watch": "info", "sub": "info", "weak": "muted", "noloc": "info", "closed": "muted"}
ORDER = ["strong", "review", "watch", "blocker", "sub", "noloc", "weak", "outside", "ineligible", "closed"]   # list order, best first

COUNTRY = {"ITA": "Italy", "DEU": "Germany", "JPN": "Japan", "KOR": "South Korea", "GBR": "the United Kingdom", "ESP": "Spain", "BEL": "Belgium",
           "BHR": "Bahrain", "QAT": "Qatar", "KWT": "Kuwait", "TUR": "Turkey", "GRC": "Greece", "PRT": "Portugal", "POL": "Poland",
           "ROU": "Romania", "HND": "Honduras", "DJI": "Djibouti", "AUS": "Australia", "PHL": "the Philippines", "CUB": "Cuba (Guantanamo Bay)",
           "DNK": "Denmark", "NOR": "Norway", "NLD": "the Netherlands", "FIN": "Finland", "SWE": "Sweden", "EST": "Estonia", "LVA": "Latvia", "LTU": "Lithuania",
           "HUN": "Hungary", "BGR": "Bulgaria", "SVK": "Slovakia", "CZE": "Czechia", "HRV": "Croatia", "ISR": "Israel", "JOR": "Jordan", "ARE": "the United Arab Emirates",
           "SAU": "Saudi Arabia", "OMN": "Oman", "EGY": "Egypt", "KEN": "Kenya", "SGP": "Singapore", "THA": "Thailand", "IDN": "Indonesia", "NZL": "New Zealand",
           "CAN": "Canada", "MEX": "Mexico", "PAN": "Panama", "COL": "Colombia", "PER": "Peru", "BRA": "Brazil", "CHL": "Chile", "SLV": "El Salvador",
           "GTM": "Guatemala", "ISL": "Iceland", "IRL": "Ireland", "FRA": "France", "CHE": "Switzerland", "AUT": "Austria", "IND": "India", "VNM": "Vietnam",
           "TWN": "Taiwan", "FSM": "Micronesia", "PLW": "Palau", "MHL": "the Marshall Islands", "MAR": "Morocco", "TUN": "Tunisia", "GB": "the United Kingdom", "KR": "South Korea", "JP": "Japan", "DE": "Germany", "IT": "Italy", "ES": "Spain"}
OVERSEAS_OFFICE = re.compile(r"\b(EUROPE|EURAFCENT|FAR EAST|JAPAN|KOREA|MIDDLE EAST|SOUTHWEST ASIA|ITALY|GERMANY|SPAIN|BAHRAIN|KUWAIT|QATAR|"
                             r"NAVFAC FE|AFRICA|GUANTANAMO|ROTA|SIGONELLA|NAPLES|RAMSTEIN|KAISERSLAUTERN|OKINAWA|YOKOSUKA|SASEBO)\b", re.I)
FOREIGN_COUNTRY = {"okinawa": "Japan", "england": "the United Kingdom", "guantanamo": "Cuba"}
FOREIGN_WORDS = re.compile(r"(?<!new )\b(italy|germany|japan|okinawa|korea|united kingdom|england|spain|belgium|bahrain|qatar|kuwait|turkey|greece|"
                           r"portugal|poland|romania|honduras|djibouti|guantanamo|norway|denmark|netherlands|finland|sweden|estonia|latvia|lithuania|"
                           r"hungary|bulgaria|israel|jordan|egypt|kenya|singapore|australia|philippines)\b", re.I)
# Sites named in titles that pin down the state: National Park Service unit codes and common military installations.
# Used only when SAM.gov's place of performance is blank, and shown as inferred.
SITE_STATE = {"YELL": "WY", "GRCA": "AZ", "DENA": "AK", "MORA": "WA", "AZRU": "NM", "SACN": "WI", "DRTO": "FL", "YOSE": "CA", "GRSM": "TN", "ZION": "UT", "ROMO": "CO",
              "OLYM": "WA", "GLAC": "MT", "ACAD": "ME", "SHEN": "VA", "BLRI": "VA", "EVER": "FL", "GRTE": "WY", "SEKI": "CA", "JOTR": "CA", "BIBE": "TX", "CAVE": "NM",
              "MACA": "KY", "INDE": "PA", "NACE": "DC", "NAMA": "DC", "GWMP": "VA", "CHOH": "MD", "LAKE": "NV", "GOGA": "CA", "HAVO": "HI", "CUVA": "OH", "INDU": "IN",
              "ISRO": "MI", "VOYA": "MN", "BADL": "SD", "WICA": "SD", "THRO": "ND", "CRLA": "OR", "NOCA": "WA", "LAVO": "CA", "PEFO": "AZ", "MEVE": "CO", "ARCH": "UT",
              "CANY": "UT", "BRCA": "UT", "CARE": "UT", "GRBA": "NV", "DEVA": "CA", "KEFJ": "AK", "WRST": "AK", "GLBA": "AK", "SAGU": "AZ", "WHSA": "NM", "HOSP": "AR",
              "BUFF": "AR", "OZAR": "MO", "JEFF": "MO", "SLBE": "MI", "APIS": "WI", "PIRO": "MI", "CACO": "MA", "FIIS": "NY", "STLI": "NY", "GATE": "NY", "ASIS": "MD",
              "CAHA": "NC", "CALO": "NC", "CUIS": "GA", "BISC": "FL", "CANA": "FL", "GUIS": "FL", "PAIS": "TX", "VIIS": "VI", "SARP": "PR"}
US_BASES = {"altus afb": "OK", "tinker afb": "OK", "fort sill": "OK", "fort gibson": "OK", "tenkiller": "OK", "fort bragg": "NC", "fort liberty": "NC", "camp lejeune": "NC",
            "cherry point": "NC", "seymour johnson": "NC", "parris island": "SC", "fort jackson": "SC", "shaw afb": "SC", "fort stewart": "GA", "fort benning": "GA",
            "fort moore": "GA", "robins afb": "GA", "kings bay": "GA", "eglin": "FL", "tyndall": "FL", "macdill": "FL", "patrick afb": "FL", "patrick sfb": "FL",
            "fort hood": "TX", "fort cavazos": "TX", "fort bliss": "TX", "lackland": "TX", "randolph afb": "TX", "dyess": "TX", "fort leonard wood": "MO", "whiteman afb": "MO",
            "fort riley": "KS", "fort leavenworth": "KS", "mcconnell": "KS", "offutt": "NE", "fort carson": "CO", "peterson": "CO", "schriever": "CO", "buckley": "CO",
            "hill afb": "UT", "nellis": "NV", "creech": "NV", "fort huachuca": "AZ", "luke afb": "AZ", "davis-monthan": "AZ", "kirtland": "NM", "holloman": "NM",
            "cannon afb": "NM", "fort irwin": "CA", "camp pendleton": "CA", "edwards afb": "CA", "vandenberg": "CA", "travis afb": "CA", "china lake": "CA",
            "joint base lewis": "WA", "fort lewis": "WA", "fairchild": "WA", "keyport": "WA", "bremerton": "WA", "whidbey": "WA", "mountain home": "ID",
            "malmstrom": "MT", "minot": "ND", "grand forks afb": "ND", "ellsworth": "SD", "fort mccoy": "WI", "fort drum": "NY", "west point": "NY", "fort dix": "NJ",
            "mcguire": "NJ", "picatinny": "NJ", "fort meade": "MD", "aberdeen proving": "MD", "patuxent river": "MD", "andrews": "MD", "fort detrick": "MD",
            "quantico": "VA", "fort belvoir": "VA", "fort eustis": "VA", "langley": "VA", "norfolk": "VA", "oceana": "VA", "dahlgren": "VA", "fort lee": "VA",
            "fort gregg-adams": "VA", "fort knox": "KY", "fort campbell": "KY", "wright-patterson": "OH", "scott afb": "IL", "naval station great lakes": "IL", "fort polk": "LA",
            "fort johnson": "LA", "barksdale": "LA", "keesler": "MS", "columbus afb": "MS", "maxwell afb": "AL", "redstone": "AL", "fort rucker": "AL", "fort novosel": "AL",
            "little rock afb": "AR", "pine bluff arsenal": "AR", "dover afb": "DE", "hanscom": "MA", "newport, ri": "RI", "groton": "CT", "portsmouth naval": "ME",
            "pearl harbor": "HI", "schofield": "HI", "kaneohe": "HI", "eielson": "AK", "elmendorf": "AK", "fort wainwright": "AK", "national elk refuge": "WY"}
US_BASES.update({"nas meridian": "MS", "arnold air force base": "TN", "arnold engineering development complex": "TN", "aedc": "TN", "fort worth": "TX",
    "air force academy": "CO", "yuma proving ground": "AZ", "vandenberg": "CA", "jeb little creek": "VA", "little creek": "VA", "naval station norfolk": "VA",
    "kaneohe bay": "HI", "joint base pearl harbor": "HI", "fort mccoy": "WI", "fort drum": "NY", "fort bragg": "NC", "naval support activity bethesda": "MD",
    "walter reed": "MD", "jeb fort story": "VA", "dam neck": "VA", "naval weapons station earle": "NJ", "naval air station whidbey": "WA", "naval base kitsap": "WA",
    "naval base san diego": "CA", "naval base ventura": "CA", "point mugu": "CA", "port hueneme": "CA", "twentynine palms": "CA", "camp lejeune": "NC",
    "marine corps logistics base albany": "GA", "mcas beaufort": "SC", "mcas yuma": "AZ", "mcas miramar": "CA", "camp blaz": "GU", "andersen afb": "GU",
    "joint base andrews": "MD", "joint base anacostia": "DC", "joint base myer": "VA", "joint base mcguire": "NJ", "joint base charleston": "SC",
    "joint base san antonio": "TX", "joint base elmendorf": "AK", "joint base langley": "VA", "white sands": "NM", "dugway": "UT", "tooele": "UT",
    "hanford": "WA", "los alamos": "NM", "oak ridge": "TN", "savannah river site": "SC", "idaho national laboratory": "ID", "paducah": "KY", "portsmouth gaseous": "OH",
    "thimble shoal": "VA", "big river mine": "MO", "rosebud agency": "SD", "whitney lake": "TX", "philpott": "VA", "tenkiller": "OK", "lake sonoma": "CA",
    "lake mendocino": "CA", "john day dam": "OR", "summersville lake": "WV", "pea island": "NC"})
# VA medical centers name their projects by station number ("Z2DA--537-24-106"). The station decides the state.
VA_STATION = {"402": "ME", "405": "VT", "518": "MA", "523": "MA", "608": "NH", "631": "MA", "650": "RI", "689": "CT", "528": "NY", "526": "NY", "561": "NJ",
              "620": "NY", "630": "NY", "632": "NY", "460": "DE", "503": "PA", "529": "PA", "542": "PA", "562": "PA", "595": "PA", "642": "PA", "646": "PA",
              "693": "PA", "512": "MD", "613": "WV", "688": "DC", "517": "WV", "540": "WV", "581": "WV", "590": "VA", "637": "NC", "652": "VA", "658": "VA",
              "565": "NC", "558": "NC", "659": "NC", "508": "GA", "509": "GA", "534": "SC", "544": "SC", "557": "GA", "516": "FL", "546": "FL", "548": "FL",
              "672": "PR", "573": "FL", "673": "FL", "675": "FL", "619": "AL", "521": "AL", "679": "AL", "520": "MS", "586": "MS", "614": "TN", "621": "TN",
              "626": "TN", "596": "KY", "603": "KY", "538": "OH", "539": "OH", "541": "OH", "552": "OH", "757": "OH", "515": "MI", "553": "MI", "506": "MI",
              "655": "MI", "585": "MI", "583": "IN", "610": "IN", "537": "IL", "556": "IL", "578": "IL", "550": "IL", "657": "MO", "589": "MO", "607": "WI",
              "676": "WI", "695": "WI", "618": "MN", "656": "MN", "437": "ND", "438": "SD", "568": "SD", "636": "NE", "502": "LA", "629": "LA", "667": "LA",
              "564": "AR", "598": "AR", "623": "OK", "635": "OK", "549": "TX", "519": "TX", "504": "TX", "580": "TX", "671": "TX", "674": "TX", "740": "TX",
              "756": "TX", "501": "NM", "644": "AZ", "649": "AZ", "678": "AZ", "554": "CO", "575": "CO", "660": "UT", "666": "WY", "442": "WY", "436": "MT",
              "531": "ID", "648": "OR", "653": "OR", "692": "OR", "663": "WA", "668": "WA", "687": "WA", "463": "AK", "459": "HI", "593": "NV", "654": "NV",
              "570": "CA", "612": "CA", "640": "CA", "662": "CA", "605": "CA", "600": "CA", "664": "CA", "691": "CA"}
_PLACES = None
def _places():
    """US place names that belong to one state only (public US cities list), minus names that are common English words."""
    global _PLACES
    if _PLACES is None:
        import json, os
        try: _PLACES = json.load(open(os.path.join(os.path.dirname(__file__), "data", "us_places.json")))
        except Exception: _PLACES = {}
    return _PLACES
NOT_A_STATE = re.compile(r"^\s+(city|river|valley|basin|sound|bay|gulf|avenue|ave|street|st\b|hall|building|bldg|road|rd\b|drive|dr\b|district)", re.I)
SITE_RE = re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(US_BASES, key=len, reverse=True)) + r")\b", re.I)
FOREIGN_BASES = {"kunsan": "South Korea", "osan": "South Korea", "camp humphreys": "South Korea", "camp walker": "South Korea", "yongsan": "South Korea", "camp casey": "South Korea",
                 "aviano": "Italy", "vicenza": "Italy", "sigonella": "Italy", "ramstein": "Germany", "spangdahlem": "Germany", "grafenwoehr": "Germany", "kaiserslautern": "Germany",
                 "wiesbaden": "Germany", "landstuhl": "Germany", "baumholder": "Germany", "vilseck": "Germany", "ansbach": "Germany", "rota": "Spain", "moron air base": "Spain",
                 "lakenheath": "the United Kingdom", "mildenhall": "the United Kingdom", "croughton": "the United Kingdom", "fairford": "the United Kingdom",
                 "yokota": "Japan", "kadena": "Japan", "misawa": "Japan", "yokosuka": "Japan", "sasebo": "Japan", "iwakuni": "Japan", "camp zama": "Japan", "atsugi": "Japan",
                 "incirlik": "Turkey", "souda bay": "Greece", "rygge": "Norway", "karup": "Denmark", "pituffik": "Greenland", "thule": "Greenland", "diego garcia": "Diego Garcia",
                 "camp lemonnier": "Djibouti", "soto cano": "Honduras", "chievres": "Belgium", "lajes": "Portugal", "keflavik": "Iceland", "al udeid": "Qatar", "isa air base": "Bahrain"}
BASE_RE = re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(FOREIGN_BASES, key=len, reverse=True)) + r")\b", re.I)
HOLDERS_ONLY = re.compile(r"(restricted to|open (only )?to|limited to|only)\s+(the\s+)?(current\s+|existing\s+)?(general\s+)?(mac|macc|matoc|satoc|idiq|ida/iq|joc|contract|bpa|boa)[\w\s/()-]{0,60}?(holders|awardees|contractors|vendors)\b"
                          r"|\b(matoc|macc|satoc|mac|idiq|work[- ]plan|joc)\s+(contractors|vendors|holders|awardees)\s+only\b|\bonly\s+(general\s+)?macc\s+contractors\b"
                          r"|\b(?:set aside|reserved|restricted|limited|available) (?:exclusively |only )?(?:for|to) [^.]{0,80}?\b(?:contract holders|holders of)\b"
                          r"|\bthis (?:solicitation|task order|requirement|rfp|fopr) is for [^.]{0,60}?\b(?:mac|macc|matoc|satoc|idiq|joc)s? (?:holders |awardees |contractors )?only\b"
                          r"|\bonly (?:the )?[^.]{0,250}?\b(?:mac|macc|matoc|satoc|idiq)\b[^.]{0,250}?\bcontract (?:numbers?|nos?\.?)\s*[A-Z0-9]{6,}[^.]{0,200}?\b(?:can|may) (?:provide|submit|respond)", re.I)
STATE_RE = re.compile(r",\s*([A-Z]{2})\b(?:\s+\d{5})?")
WATCH_STAGES = {"presolicitation", "sources_sought", "rfi", "special"}

def _money(v):
    v = float(v or 0)
    if v >= 1e9: return f"${v/1e9:.1f}B".replace(".0B", "B")
    if v >= 1e6: return f"${v/1e6:.1f}M".replace(".0M", "M")
    if v >= 1e3: return f"${v/1e3:.0f}K"
    return f"${v:,.0f}"

AMT = re.compile(r"\$\s?([\d,]+(?:\.\d+)?)\s*(billion|million|thousand|[bmk])?\b", re.I)
def amounts(text):
    out = []
    for m in AMT.finditer(text or ""):
        try: n = float(m.group(1).replace(",", ""))
        except ValueError: continue
        u = (m.group(2) or "").lower()
        n *= 1e9 if u in ("billion", "b") else 1e6 if u in ("million", "m") else 1e3 if u in ("thousand", "k") else 1
        if n >= 1000: out.append(n)
    return out

def value_info(o, pub=None):
    """What is known about the money, kept apart by kind. Never turns a vehicle ceiling into a job size."""
    facts = []
    if float(o.get("value") or 0) > 0:
        facts.append({"kind": "listed", "low": float(o["value"]), "high": float(o["value"]), "text": _money(o["value"]) + " listed on SAM.gov", "source": "verified"})
    title = (o.get("title") or "").lower()
    vehicle = bool(re.search(r"\b(idiq|matoc|satoc|macc|boa|bpa|basic ordering|multiple[- ]award|indefinite[- ]delivery|task order contract)\b", title))
    for r in ((pub or {}).get("requirements") or []):
        if r.get("category") != "magnitude": continue
        txt = f"{r.get('text') or ''} {r.get('quote') or ''}"; low_t = txt.lower(); amts = amounts(r.get("quote") or "") or amounts(r.get("text") or "")
        if not amts: continue
        if re.search(r"guaranteed minimum|minimum guarantee", low_t): continue
        if re.search(r"individual (task )?order|each (task )?order|per (task )?order|single (task )?order|task orders? (will|shall) (not exceed|range)|any one (task )?order", low_t):
            kind = "task_order_ceiling"
        elif re.search(r"aggregate|cumulative|all (\w+ )?(task )?orders|all \w* ?contracts|total,? maximum|contract ceiling|program value|shared capacity|ordering period|over (the|an?) .*years?", low_t):
            kind = "vehicle_ceiling"
        elif len(amts) >= 2 and re.search(r"between|range|from .* to|\bto\b|–|-", low_t):
            kind = "range"
        elif re.search(r"ceiling|not (to )?exceed|maximum", low_t):
            kind = "vehicle_ceiling" if vehicle else "estimate"
        else:
            kind = "estimate"
        lo, hi = (min(amts), max(amts)) if kind == "range" else (amts[0], amts[0])
        facts.append({"kind": kind, "low": lo, "high": hi, "quote": r.get("quote") or "", "source": "ai",
                      "text": {"range": f"{_money(lo)} to {_money(hi)} estimated", "estimate": f"About {_money(lo)} estimated",
                               "task_order_ceiling": f"Task orders up to {_money(hi)} each", "vehicle_ceiling": f"{_money(hi)} total ceiling for the whole contract vehicle"}[kind]})
    order = ["listed", "range", "estimate", "task_order_ceiling", "vehicle_ceiling"]
    facts.sort(key=lambda f: order.index(f["kind"]))
    job = next((f for f in facts if f["kind"] in ("listed", "range", "estimate")), None)
    if job:
        head = {"kind": job["kind"], "text": job["text"].replace(" listed on SAM.gov", "").replace(" estimated", "").replace("About ", "About "), "source": job["source"],
                "label": {"listed": "Contract value", "range": "Estimated value range", "estimate": "Estimated value"}[job["kind"]], "low": job["low"], "high": job["high"]}
    elif facts:
        f = facts[0]
        head = {"kind": f["kind"], "text": f["text"], "source": f["source"], "low": None, "high": None,
                "label": "Task order ceiling" if f["kind"] == "task_order_ceiling" else "Contract vehicle ceiling"}
    else:
        head = {"kind": "unknown", "text": "Not published", "source": "missing", "low": None, "high": None, "label": "Estimated value"}
    if vehicle and head["kind"] in ("vehicle_ceiling", "task_order_ceiling", "unknown"):
        head["note"] = "This is a contract vehicle: each job is a separate task order, priced when it is issued."
    return {"head": head, "facts": facts, "vehicle": vehicle}

def deadline_info(o, stage_key, days, pub=None):
    """Is the date a bid deadline, a response date for a pre-bid notice, or not published?"""
    if not o.get("due_date"):
        return {"kind": "none", "label": "Bid deadline", "text": "Not published"}
    if stage_key in WATCH_STAGES:
        lbl = {"presolicitation": "Presolicitation response date", "sources_sought": "Sources sought responses due", "rfi": "RFI responses due"}.get(stage_key, "Response date")
        return {"kind": "response", "label": lbl, "text": o["due_date"], "note": "This is not a bid deadline. Bids are due after the solicitation is posted."}
    return {"kind": "bid", "label": "Bids due", "text": o["due_date"]}

def trade_match(reasons):
    naics = kw = 0; naics_txt = kw_txt = ""
    for r in reasons or []:
        t = re.sub(r"^[✓◐○△✗⚠]\s*", "", str(r))
        m = re.match(r"NAICS (\S*) — (exact match|related|same group|outside)", t)
        if m:
            naics = {"exact match": 60, "related": 45, "same group": 25, "outside": 0}[m.group(2)]
            naics_txt = {"exact match": f"NAICS {m.group(1)} is one of your codes", "related": f"NAICS {m.group(1)} is in the same industry as one of your codes",
                         "same group": f"NAICS {m.group(1)} is only in the same sector as your codes", "outside": f"NAICS {m.group(1) or '(not listed)'} is outside your codes"}[m.group(2)]
        m = re.match(r"(Strong|Good|Partial|Weak): (.+)", t)
        if m: kw = {"Strong": 40, "Good": 35, "Partial": 25, "Weak": 12}[m.group(1)]; kw_txt = "Mentions your trade: " + m.group(2)
        if t.startswith("Only general terms"): kw = 5; kw_txt = "Only general construction words match"
        if t.startswith("NAICS relevant"): kw = max(kw, 15)
    s = min(100, naics + kw)
    return {"score": s, "label": "Strong trade match" if s >= 75 else "Partial trade match" if s >= 50 else "Weak trade match", "naics": naics_txt, "keywords": kw_txt}

LOOSE_ST = re.compile(r"\b[A-Z][A-Za-z]{2,}\s+([A-Z]{2})(?=\s+\d|\s*$|\s*[,.;)\]-])")
def _state_from_ai(pub):
    """The place named in the AI reading of the notice text: the earliest US state (code or name) or a foreign country."""
    w = (((pub or {}).get("summary") or {}).get("where") or "")
    hits = []
    fm = FOREIGN_WORDS.search(w)
    if fm: hits.append((fm.start(), None, FOREIGN_COUNTRY.get(fm.group(1).lower(), fm.group(1).title())))
    for m in STATE_RE.finditer(w):
        if m.group(1) in GEO.STATE_ADJ or m.group(1) == "DC": hits.append((m.start(), m.group(1), None)); break
    from app.fit import STATES
    for code, name in STATES.items():
        if code in ("DC", "WA") or len(code) != 2: continue
        for m in re.finditer(r"\b" + re.escape(name) + r"\b", w, re.I if (w.isupper() or re.search(re.escape(name.upper()), w)) else 0):
            if NOT_A_STATE.match(w[m.end():]) and not re.match(r"^\s+city,\s*[A-Z]{2}\b", w[m.end():], re.I): continue
            if code == "VA" and (re.match(r"^\s+(medical|health|hospital|vamc|hcs)", w[m.end():], re.I) or re.search(r"west\s+$", w[:m.start()], re.I)): continue
            hits.append((m.start(), code, None)); break
    if re.search(r"\bWashington,? D\.?C\.?\b", w): hits.append((w.find("Washington"), "DC", None))
    if not hits:
        for m in LOOSE_ST.finditer(w):
            if m.group(1) in GEO.STATE_ADJ and m.group(1) not in ("IN", "OR", "ME", "OK", "HI", "DE", "AS", "VA"): hits.append((m.start(1), m.group(1), None)); break
    if not hits: return None, None
    _, st, foreign = min(hits, key=lambda h: h[0])
    return st, foreign

def states_named(w):
    """Every distinct US state a piece of text names (codes after a comma, or full names), in order."""
    out = []
    for m in STATE_RE.finditer(w or ""):
        if (m.group(1) in GEO.STATE_ADJ or m.group(1) == "DC") and m.group(1) not in out: out.append(m.group(1))
    from app.fit import STATES
    for code, name in STATES.items():
        if code in ("DC", "WA") or len(code) != 2 or code in out: continue
        for m in re.finditer(r"\b" + re.escape(name) + r"\b", w or "", re.I if ((w or "").isupper() or re.search(re.escape(name.upper()), w or "")) else 0):
            if NOT_A_STATE.match(w[m.end():]): continue
            if code == "VA" and (re.match(r"^\s+(medical|health|hospital|vamc|hcs)", w[m.end():], re.I) or re.search(r"west\s+$", w[:m.start()], re.I)): continue
            out.append(code); break
    return out

def gazetteer_state(w):
    """A place name (one, two or three words) that exists in only one state."""
    P = _places()
    toks = re.findall(r"[A-Za-z][A-Za-z'.-]+", w or "")
    for n in (3, 2, 1):
        for i in range(len(toks) - n + 1):
            g = toks[i:i + n]
            if not all(t[0].isupper() for t in g): continue      # proper nouns only
            k = " ".join(g).lower().strip(".")
            if k not in P: continue
            nxt = toks[i + n].lower() if i + n < len(toks) else ""; prv = toks[i - 1] if i else ""
            if nxt in ("memorial", "hall", "building", "bldg", "street", "avenue", "road", "drive", "school", "elementary", "house", "center", "centre", "loop") or re.fullmatch(r"[A-Z]\.?", prv): continue   # a person's or building's name
            return P[k], " ".join(g)
    return None, None

def locate(o, text="", pub=None):
    """Where the work is: (state, foreign country, source, every state named). Sources in order of trust:
    SAM.gov place of performance, its ZIP code, the notice title, the notice text, the AI reading, then inferred
    from a named site, VA station number or a single-state place name. The contracting office is never used."""
    country = (o.get("pop_country") or "").upper()
    st = (o.get("pop_state") or o.get("location") or "").strip().upper()
    src = "verified"; foreign = None; many = []
    if country and country not in GEO.US_CODES: foreign = COUNTRY.get(country, country)
    if not st and not foreign and zip_state(o.get("pop_zip")):
        st = zip_state(o.get("pop_zip")); src = "zip"
    title_ = re.sub(r"^[A-Z0-9]{1,4}\s*--\s*", "", o.get("title") or "")
    if not st and not foreign:   # the title often names the place ("..., North Carolina", "Karup, Denmark", "WA-TURNBULL NWR", "NC PEA ISLAND NWR")
        bm = BASE_RE.search(title_)
        pm = re.match(r"^([A-Z]{2})(?:\s*-\s*|\s+)(?=[A-Z]{2,})", title_)
        named = states_named(title_)
        t_st, t_foreign = _state_from_ai({"summary": {"where": title_}})
        if bm: foreign = FOREIGN_BASES[bm.group(1).lower()]; src = "title"
        elif t_foreign: foreign = t_foreign; src = "title"
        elif len(named) >= 2: many = named; st = named[0]; src = "title"
        elif t_st: st = t_st; src = "title"
        elif pm and pm.group(1) in GEO.STATE_ADJ: st = pm.group(1); src = "title"
    if not st and not foreign and text:   # a place the notice text states for the work, never the contracting office's address
        lead = re.sub(r"(?i)(contracting\s+office|issuing\s+office|office\s+address|submit[^.;\n]{0,40}\s+to|point of contact|mailing address|offeror'?s? address|vendor|contractor:|inc\.?,|llc,|organization (?:is )?located|headquartered|requirement for:|contracting office's)[^.;\n]{0,160}", " ", text[:2000])
        bm = BASE_RE.search(lead)
        x_st = x_f = None; x_src = "text"
        for m in re.finditer(r"(?:project location|place of performance|location|located (?:in|at|on|within)|site (?:is |location)|work (?:is|will be) (?:performed|located) (?:at|in)|\b(?:at|for|in|near))\s*:?\s*([^.;\n]{3,90})", lead, re.I):
            frag = m.group(1); many_ = states_named(frag)
            if len(many_) >= 2: many = many_; x_st = many_[0]; break
            x_st, x_f = _state_from_ai({"summary": {"where": frag}})
            if x_st or x_f: break
        if not (x_st or x_f):
            for m in re.finditer(r"(?:project location|place of performance|located (?:in|at|on|within)|\b(?:at|in|near))\s*:?\s*([^.;\n]{3,90})", lead[:900], re.I):
                g_st, _ = gazetteer_state(m.group(1))
                if g_st: x_st = g_st; x_src = "inferred"; break
        if bm: foreign = FOREIGN_BASES[bm.group(1).lower()]; src = "text"
        elif x_f: foreign = x_f; src = "text"
        elif x_st: st = x_st; src = x_src
    if not st and not foreign:
        ai_st, ai_foreign = _state_from_ai(pub)
        if ai_foreign: foreign = ai_foreign; src = "ai"
        elif ai_st: st = ai_st; src = "ai"
    if not st and not foreign:   # inferred: a known site, a VA station number, or a place name found in only one state
        t = o.get("title") or ""
        code = next((c for c in re.findall(r"\b([A-Z]{4})\b", t) if c in SITE_STATE), None)
        sm = SITE_RE.search(t) or SITE_RE.search((text or "")[:600])
        VAX = r"(?<![\d.$])(\d{3})(?:[A-Z]\d{0,2})?(?:-(?:[A-Z]{2,4}-)?\d{2,3}(?:-\d{2,3})?\b|/\d{3})"
        vm = re.search(VAX, t) or re.search(r"\b(\d{3})\s*$", t.strip()) or re.search(VAX, (text or "")[:1500])
        g_st, _ = gazetteer_state(title_)
        if sm: st = US_BASES[sm.group(1).lower()]; src = "inferred"
        elif code: st = SITE_STATE[code]; src = "inferred"
        elif vm and vm.group(1) in VA_STATION and re.search(r"veterans affairs", o.get("agency") or "", re.I): st = VA_STATION[vm.group(1)]; src = "inferred"
        elif g_st: st = g_st; src = "inferred"
    return st, foreign, src, many

def _has_cert(certs, key):
    c = [str(x).upper().replace("(", "").replace(")", "") for x in certs or []]
    k = key.upper().replace("(", "").replace(")", "")
    if k == "VOSB": return any("VOSB" in x for x in c)
    if k == "WOSB": return any("WOSB" in x for x in c)
    return any(k == x or k in x for x in c)

def required_cert(set_aside):
    sa = (set_aside or "").upper()
    for key in ("SDVOSB", "EDWOSB", "WOSB", "HUBZONE", "8(A)", "8A", "VOSB", "ISBEE", "INDIAN"):
        if key in sa: return {"8A": "8(a)", "8(A)": "8(a)", "HUBZONE": "HUBZone", "ISBEE": "Indian Small Business Economic Enterprise", "INDIAN": "Indian Small Business Economic Enterprise"}.get(key, key)
    return None

def recommend(o, cd, pub=None, company_ai=None, today=None, text=None):
    """o: the opportunity as the app sends it (o2d plus score reasons and stage). cd: the company profile.
    pub: the shared AI reading of the notice text (optional). company_ai: the per-company AI review (optional)."""
    today = today or date.today()
    if text is None: text = o.get("_text") or ""
    if pub and (pub.get("summary") or {}).get("what"): text = (pub["summary"]["what"] + " " + text)
    ev = []          # evidence: {kind: good|blocker|concern|verify|info, text, source, quote?}
    def add(kind, text, source, quote=""): ev.append({"kind": kind, "text": text, "source": source, **({"quote": quote} if quote else {})})
    stage = o.get("stage") or {}
    if not stage:
        from app import ingest as ING
        k_ = ING.stage_key(o.get("sam_type"), o.get("title")); st_ = ING.STAGES[k_]
        stage = {"key": k_, "label": st_["label"], "means": st_["means"], "accepting": st_["accepting"], "open": None,
                 "cancelled": bool(re.search(r"\bcancel+ed\b|\bcancellation\b", o.get("title") or "", re.I))}
    sk = stage.get("key") or ""
    days = None
    try:
        if o.get("due_date"): days = (datetime.strptime(o["due_date"][:10], "%Y-%m-%d").date() - today).days
    except ValueError: pass
    tm = TR.match(o, cd, text or "")
    for k_, t_ in tm["evidence"]: add(k_, t_[0].upper() + t_[1:], "calculated")

    # ---- closed
    awarded = sk == "award" or bool(re.search(r"\baward notice\b", o.get("sam_type") or "", re.I))
    not_open = sk in ("justification", "sale")
    lead_ = (text or "")[:400]
    sole = bool(re.search(r"\bintent(?:ion)? to (?:award |negotiate |issue )?(?:a )?sole[- ]source|\bnotice of intent to (?:award|negotiate|sole)|\bsole[- ]source (?:intent|justification)\b|\bJOFOC\b|\bbrand name justification\b|\bother than full and open competition\b|\bon an other[- ]than[- ]full[- ]and[- ]open\b", (o.get("title") or "") + " " + lead_[:400], re.I))
    text_cancel = bool(re.search(r"\bcancel+ed in its entirety|\bhas been cancel+ed\b|\bis (?:hereby )?cancel+ed\b|\bcancel notice\b|purpose of this (?:amendment|modification) is to cancel\b|\bnotice of cancell?ation\b|\bsolicitation (?:is|has been) cancell?ed\b", lead_, re.I))
    psc_ = (o.get("psc_code") or o.get("psc") or "").strip()
    supply = bool(re.match(r"^\d{4}$", psc_)) and not re.search(r"\b(install\w*|replac\w*|repair\w*|renovat\w*|construct\w*|upgrad\w*|maint\w*|rehabilitat\w*|modif\w*|retrofit\w*)\b", o.get("title") or "", re.I)
    stale = None
    try:
        pd_ = datetime.strptime((o.get("sam_posted_date") or "")[:10], "%Y-%m-%d").date()
        if not o.get("due_date") and (today - pd_).days > 548: stale = pd_.year
    except ValueError: pass
    closed = awarded or not_open or sole or bool(stage.get("cancelled")) or text_cancel or bool(stale) or (days is not None and days < 0) or (stage.get("open") is False and stage.get("accepting"))
    if closed: add("blocker", "Already awarded: this is an award notice, not an open opportunity" if awarded else "Not open for bids: this notice explains a purchase made without full competition" if sk == "justification" else "Not open for bids: this is a sale, not a contract" if sk == "sale" else "Cancelled on SAM.gov" if stage.get("cancelled") else "Not open for bids: the agency intends to award this to one named company" if sole else "Cancelled: the notice text says this was cancelled" if text_cancel else f"Old notice: posted in {stale} with no response date, so it is very likely no longer active" if stale else "The response deadline has passed" if days is not None and days < 0 else "SAM.gov shows this notice as inactive", "verified")

    # ---- eligibility: confirmed, to verify, or confirmed not eligible
    certs = cd.get("certifications") or []
    rc = required_cert(o.get("set_aside"))
    if not rc:
        tm_ = re.search(r"(?<!\w)(8\(a\)|SDVOSB|HUBZone|WOSB|EDWOSB)(?!\w)[^.]{0,40}\bset[- ]?aside", o.get("title") or "", re.I)
        if tm_: rc = required_cert(tm_.group(1))
    ineligible = False; cert_blocker = False
    if rc:
        if _has_cert(certs, rc):
            elig = {"state": "confirmed", "text": f"Set aside for {rc} businesses. Your profile lists {rc}."}
            add("good", elig["text"], "calculated"); add("verify", f"Confirm your {rc} status is current in SAM.gov", "calculated")
        elif cd.get("certs_confirmed"):
            ineligible = True
            elig = {"state": "ineligible", "text": f"Only {rc} businesses can bid. You confirmed your certification list, and it doesn't include {rc}."}
            add("blocker", elig["text"], "calculated")
        else:
            cert_blocker = True
            elig = {"state": "verify", "text": f"Only {rc} businesses can bid. Your profile doesn't list {rc}. If you hold it, add it to your profile; if you don't, you can't bid."}
            add("blocker", elig["text"], "verified")
    elif re.search(r"small", (o.get("set_aside") or ""), re.I):
        elig = {"state": "verify", "text": f"Set aside for small businesses. Confirm you meet the size standard{' for NAICS ' + o['naics'] if o.get('naics') else ''}. Small business status is based on size, not a certification."}
        add("info", "Small business set-aside", "verified"); add("verify", f"Confirm you meet the small business size standard{' for NAICS ' + o['naics'] if o.get('naics') else ''}", "calculated")
    elif (o.get("set_aside") or "").strip() and not re.search(r"full|open|none|n/a", o.get("set_aside") or "", re.I):
        elig = {"state": "verify", "text": f"Set-aside: {o.get('set_aside')}. Check who can bid in the notice."}
        add("verify", elig["text"], "verified")
    else:
        elig = {"state": "open", "text": "Open to all businesses (no set-aside)."}
        add("info", "No set-aside: open to all businesses, so expect more competition", "verified")

    # ---- geography: SAM.gov place of performance, then its ZIP code, then the notice title, then the notice text.
    # The contracting office's address is never used as the place of the work.
    st, foreign, geo_src, many = locate(o, text, pub)
    office_overseas = not st and not foreign and bool(OVERSEAS_OFFICE.search(o.get("agency") or ""))
    if foreign: cls = "foreign"
    elif many:   # several places: the best of them for this company
        order = {"in_area": 0, "adjacent": 1, "outside": 2, "unknown": 3}
        st = min(many, key=lambda x: order.get(GEO.geo_class(x, cd), 3)); cls = GEO.geo_class(st, cd)
    else: cls = GEO.geo_class(st, cd)
    geo_note = {"verified": "", "zip": " (from the ZIP code)", "title": " (named in the notice title)", "text": " (stated in the notice text)", "inferred": " (inferred from a site or place named in the title)", "ai": " (read from the notice text)"}.get(geo_src, "")
    place = GEO_STATE(st) if not many else ", ".join(GEO_STATE(x) for x in many[:4]) + (" (several locations)" if len(many) > 1 else "")
    if cls == "foreign": add("blocker", f"The work is in {foreign}" + (", outside the United States" if not foreign.startswith("an overseas") else ". Check the notice for the exact site"), geo_src)
    elif cls == "in_area": add("good", f"In your service area ({place}{geo_note})" if not GEO.is_nationwide(cd) else f"In {place}{geo_note}; you serve nationwide", geo_src)
    elif cls == "adjacent": add("concern", f"{place}{geo_note} borders your service area. Make sure you can staff and mobilize there.", geo_src)
    elif cls == "outside": add("blocker", f"{place}{geo_note} is outside your service area", geo_src)
    elif office_overseas: add("verify", "Place of performance isn't published, and the contracting office is overseas, so the work may be outside the United States. Check the notice for the site.", "missing")
    else: add("verify", "Place of performance isn't published. Check the notice for the site." if GEO.is_nationwide(cd) else "Place of performance isn't published, so it may not be in your area. Check the site before spending time on it.", "missing")

    # ---- money and bonding
    vi = value_info(o, pub); bond = float(cd.get("bonding_capacity") or 0); h = vi["head"]
    bonding_blocker = False
    if bond <= 0: add("verify", "Add your bonding capacity to your profile so jobs can be checked against it", "missing")
    elif h["kind"] in ("listed", "estimate", "range") and h["low"]:
        if h["low"] > bond: bonding_blocker = True; add("blocker", f"{h['label']} of {h['text']} is above your {_money(bond)} bonding capacity", h["source"])
        elif (h["high"] or 0) > bond: add("concern", f"The top of the {h['text']} range is above your {_money(bond)} bonding capacity", h["source"])
        else: add("good", f"{h['label']} of {h['text']} is within your {_money(bond)} bonding capacity", h["source"])
    elif h["kind"] == "unknown" and sk not in WATCH_STAGES and not closed:
        add("verify", "No value is published, so the job size can't be checked against your bonding", "missing")
    for f in vi["facts"]:
        if f["kind"] in ("vehicle_ceiling", "task_order_ceiling"): add("info", f["text"] + ". This is not the size of one job.", "ai", f.get("quote", ""))
    # bonding amounts the notice text requires
    bond_reqs = [(min(amounts(r.get("quote") or "") or amounts(r.get("text") or "")), r) for r in ((pub or {}).get("requirements") or [])
                 if r.get("category") == "bonding" and (amounts(r.get("quote") or "") or amounts(r.get("text") or ""))
                 and not re.search(r"\baggregate\b", (r.get("text") or "").lower())]
    if bond_reqs and bond > 0:
        need, r = min(bond_reqs, key=lambda t: t[0])          # the most lenient path the notice offers (e.g. a small business reserve)
        if need > bond:
            bonding_blocker = True
            add("blocker", f"The notice asks for single-project bonding of at least {_money(need)}" + (" (its lowest tier)" if len(bond_reqs) > 1 else "") + f"; your capacity is {_money(bond)}", "ai", r.get("quote", ""))
        else:
            add("good", f"The notice's bonding requirement ({_money(need)}) is within your {_money(bond)} capacity", "ai", r.get("quote", ""))
    for r in ((pub or {}).get("requirements") or []):
        if r.get("category") == "certifications": add("verify", r.get("text") or "", "ai", r.get("quote", ""))
    # AI review concerns that the rules above didn't establish stay visible, as items to check, never as a verdict
    if company_ai and company_ai.get("verdict") == "Probably not a fit" and not bonding_blocker and not ineligible and cls not in ("foreign", "outside"):
        add("verify", "The AI review raised concerns: " + (company_ai.get("headline") or ""), "ai")

    # ---- only holders of an existing contract may respond
    holders = HOLDERS_ONLY.search((o.get("title") or "") + " " + (text or "")[:3000])
    if holders and not closed:
        add("blocker", "Only holders of an existing contract can respond (the notice says \"" + holders.group(0).strip()[:80] + "\"). Unless you hold that contract, you can't bid as the prime.", "verified" if holders.group(0).lower() in (o.get("title") or "").lower() else "text")

    # ---- mandatory site visits (from the notice text)
    site_note = None
    kd = (pub or {}).get("key_dates") or []
    reqs_ = (pub or {}).get("requirements") or []
    mand_txt = " ".join((r.get("text") or "") + " " + (r.get("quote") or "") for r in reqs_ if r.get("category") == "site_visit").lower()
    visits = [k for k in kd if re.search(r"site visit|bid walk|walk[- ]?through|pre-?bid|pre-?proposal", (k.get("label") or ""), re.I)
              and not re.search(r"respon|regist|confirm|rsvp|deadline|request", (k.get("label") or ""), re.I)]
    regs = [k for k in kd if re.search(r"site visit|bid walk|walk[- ]?through|pre-?bid", (k.get("label") or "") + " " + (k.get("date") or ""), re.I)
            and re.search(r"respon|regist|confirm|rsvp|request", (k.get("label") or ""), re.I)]
    mandatory = "mandatory" in mand_txt or any("mandatory" in (k.get("label") or "").lower() for k in visits)
    def _d(t):
        m = re.search(r"([A-Z][a-z]+)\.? (\d{1,2}),? (\d{4})", t or "") or re.search(r"(\d{4})-(\d{2})-(\d{2})", t or "")
        if not m: return None
        try: return datetime.strptime(m.group(0).replace(".", "").replace(",", ""), "%B %d %Y").date() if not m.group(0)[0].isdigit() else datetime.strptime(m.group(0), "%Y-%m-%d").date()
        except ValueError:
            try: return datetime.strptime(m.group(0).replace(".", "").replace(",", ""), "%b %d %Y").date()
            except ValueError: return None
    if mandatory and visits and not closed:
        vd = [(_d(k.get("date")), k) for k in visits]; vd = [t for t in vd if t[0]]
        future = sorted([t for t in vd if t[0] >= today], key=lambda t: t[0]); past = [t for t in vd if t[0] < today]
        reg_past = [k for k in regs if _d(k.get("date")) and _d(k.get("date")) < today]
        if future:
            d0, k = future[0]; when = d0.strftime("%b %-d"); dd = (d0 - today).days
            if reg_past:
                site_note = ("blocker", f"A mandatory site visit is on {when}, and registration for it closed {_d(reg_past[0].get('date')).strftime('%b %-d')}. If you didn't register, you may not be able to bid.", reg_past[0].get("quote", ""))
            else:
                site_note = ("concern", f"Mandatory site visit on {when} ({'tomorrow' if dd == 1 else 'today' if dd == 0 else str(dd) + ' days away'}). You must attend to bid.", k.get("quote", ""))
        elif past:
            site_note = ("blocker", f"The mandatory site visit was on {past[-1][0].strftime('%b %-d')}. If you didn't attend, you may not be able to bid.", past[-1][1].get("quote", ""))
    if site_note: add(site_note[0], site_note[1], "ai", site_note[2])
    site_blocker = bool(site_note and site_note[0] == "blocker")

    # ---- deadline and stage
    dl = deadline_info(o, sk, days, pub)
    if not closed:
        if sk in WATCH_STAGES: add("info", stage.get("means") or "Not taking bids yet", "verified")
        elif days is not None and days <= 2: add("concern", "Due today" if days == 0 else f"Due in {days} day{'s' if days != 1 else ''}, which may not leave time to prepare", "verified")
        elif days is None and stage.get("accepting"): add("verify", "No response deadline is published", "missing")

    # ---- the one recommendation
    verify = [e for e in ev if e["kind"] == "verify"]
    if closed: key = "closed"
    elif ineligible: key = "ineligible"
    elif cls in ("foreign", "outside"): key = "outside"
    elif supply: key = "weak"                                   # buying equipment or supplies, not construction work
    elif tm["score"] < 45: key = "weak"
    elif tm["role"] == "sub": key = "sub"
    elif holders and not (bonding_blocker or site_blocker or cert_blocker): key = "sub"      # only existing holders can bid as prime
    elif (bonding_blocker or site_blocker or cert_blocker) and cls != "in_area" and not GEO.is_nationwide(cd): key = "weak"   # a blocker and not local: not worth a look
    elif bonding_blocker or site_blocker or cert_blocker or (holders and not closed): key = "blocker"
    elif sk in WATCH_STAGES and cls != "in_area" and not GEO.is_nationwide(cd): key = "weak"   # an early notice away from your area is not a lead
    elif cls == "adjacent" and not GEO.is_nationwide(cd): key = "outside"                    # next to your area is still outside it
    elif cls == "unknown" and not GEO.is_nationwide(cd) and sk not in WATCH_STAGES: key = "noloc"   # kept apart from local matches
    elif sk in WATCH_STAGES: key = "watch"
    elif tm["score"] >= 75 and tm["role"] == "prime" and cls == "in_area" and not any("from your NAICS code, not your listed services" in t for _, t in tm["evidence"]) and elig["state"] in ("confirmed", "open", "verify") and not any(e["kind"] == "concern" for e in ev) and not any(e["source"] == "missing" and ("Place of performance" in e["text"] or "deadline" in e["text"]) for e in verify):
        key = "strong"
    else: key = "review"
    blockers = [e for e in ev if e["kind"] == "blocker"]
    concerns = [e for e in ev if e["kind"] == "concern"]
    top = (blockers or concerns or [e for e in verify if e["source"] == "missing"] or [None])[0]
    goods = [e["text"] for e in ev if e["kind"] == "good"]
    headline = {
        "closed": "Already awarded. Keep it for reference." if awarded else "Closed. Keep it for reference.",
        "ineligible": top["text"] if top else "Not eligible",
        "outside": top["text"] if top else "Outside your service area",
        "blocker": top["text"] if top else "A requirement may rule you out",
        "watch": "Not taking bids yet." + (f" {goods[0]}." if goods else ""),
        "weak": "A purchase of equipment or supplies, not construction work." if supply else (top["text"].rstrip(".") + ", and " + ("the place isn't published." if cls == "unknown" else "it isn't in your listed states.")) if (bonding_blocker or site_blocker or cert_blocker) and top and tm["score"] >= 45
                 else ("Early notice, not taking bids, and " + ("the place isn't published." if cls == "unknown" else "not in your listed states.")) if sk in WATCH_STAGES and tm["score"] >= 45
                else (f"Not work you list: the main work is {TR._names(tm['primary'])}." if tm["primary"] else tm["summary"]),
        "sub": (top["text"] if holders and top else tm["evidence"][1][1] if len(tm["evidence"]) > 1 else tm["summary"]),
        "noloc": "The notice doesn't say where the work is. " + (goods[0] + "." if goods else "Check the site before spending time on it."),
        "review": goods[0] if goods else "Some signals match your profile",
        "strong": goods[0] if goods else "Matches your trade, area and eligibility",
    }[key]
    if key in ("review", "strong") and headline and not headline.endswith("."): headline += "."
    next_action = {
        "closed": "Pass, or keep it to track the award.",
        "ineligible": "Pass, unless your certifications have changed.",
        "outside": "Pass, unless you can perform the work there.",
        "blocker": ("Pass unless you hold the existing contract. If you want the work, contact the contract holders about subcontracting." if holders and not cert_blocker and not bonding_blocker and not site_blocker
                    else f"Confirm whether you hold {rc}. If you don't, pass." if cert_blocker and not bonding_blocker and not site_blocker else "Confirm you registered for or attended the mandatory site visit. If not, ask the contracting officer before spending more time." if site_blocker and not bonding_blocker
                    else "Call your surety about the bonding requirement before spending time on this." if bonding_blocker else "Resolve the blocker before spending time on this."),
        "watch": "Save it. You'll see the solicitation when it's posted.",
        "weak": "Pass unless you plan to work there." if sk in WATCH_STAGES and tm["score"] >= 45 else "Pass unless the scope is work you do.",
        "sub": "Only existing contract holders can bid. If you want the work, contact them about subcontracting." if holders else "If you want subcontract work, note the prime contractors who bid and reach out after award.",
        "noloc": "Open the notice and find the site. If it's in your area, it's worth a look.",
        "review": "Read the notice and confirm the items to check, then decide.",
        "strong": "Download the solicitation package from SAM.gov and decide whether to pursue.",
    }[key]
    if site_note and site_note[0] == "concern" and key in ("review", "strong"): next_action = "Attend the mandatory site visit: " + site_note[1].split(" (")[0].replace("Mandatory site visit on ", "") + ". Then download the solicitation package."
    if key == "strong" and days is not None and days <= 7: next_action = f"Decide now: {'due today' if days == 0 else str(days) + ' days left'}. Then download the solicitation package."
    label = LABELS[key]
    if key == "outside" and cls == "adjacent": headline = f"{place}{geo_note} is next to your service area, not in it. Add the state to your profile if you work there."
    return {"key": key, "label": label, "tone": TONE[key], "rank": ORDER.index(key), "trade": tm, "headline": headline,
            "blocker": top, "next": next_action, "evidence": ev, "value": vi["head"], "value_facts": vi["facts"], "deadline": dl,
            "geo": {"class": cls, "state": st or None, "country": foreign, "source": geo_src, "states": many or None}, "eligibility": elig}

def GEO_STATE(st):
    from app.fit import state_name
    return state_name(st) if st else "the place of performance"

def sort_key(o):
    r = o.get("rec") or {}
    d = o.get("due_date") or "9999-12-31"
    g = {"in_area": 0, "adjacent": 1, "unknown": 2}.get(((r.get("geo") or {}).get("class")) or "unknown", 3)   # your own states first
    rk = r.get("rank", 9)
    if r.get("key") == "review" and g == 2: rk = ORDER.index("watch")   # place unknown: after confirmed local and nearby leads, kept apart from them
    return (rk, g, -((r.get("trade") or {}).get("score") or 0), d)
