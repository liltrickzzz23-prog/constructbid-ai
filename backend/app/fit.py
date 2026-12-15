"""Plain-language fit assessment for customer emails. Same rules as the redesigned dashboard's interpret():
technical fit (the score), practical fit (eligibility, geography, bonding) and what still needs checking are kept apart.

Everything said here comes from the opportunity as SAM.gov reported it and the company's own profile. Nothing is inferred
beyond that: a set-aside is described as matching what the profile lists, never as confirmed eligibility."""
import re
from app import geo as GEO

STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado", "CT": "Connecticut",
          "DE": "Delaware", "DC": "Washington, DC", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
          "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
          "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
          "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
          "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
          "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
          "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
          "PR": "Puerto Rico", "GU": "Guam", "VI": "U.S. Virgin Islands"}

SET_ASIDE_NAMES = {"SDVOSB": "service-disabled veteran-owned small businesses (SDVOSB)", "VOSB": "veteran-owned small businesses (VOSB)",
                   "8(A)": "8(a) program participants", "HUBZONE": "HUBZone small businesses", "WOSB": "women-owned small businesses (WOSB)",
                   "EDWOSB": "economically disadvantaged women-owned small businesses (EDWOSB)"}

# Short labels for the email's fit badge, from the dashboard's full labels.
SHORT = {"Strong fit": "Strong fit", "Strong technical match": "Check details", "Good match, bonding risk": "Bonding risk",
         "Good match, outside your area": "Outside area", "Moderate fit": "Moderate", "Weak fit": "Weak fit",
         "Not eligible": "Not eligible", "Closed": "Closed"}

def state_name(c): return STATES.get((c or "").upper(), c or "")

def _money(v):
    return f"${v/1e6:.1f}M" if v >= 1e6 else f"${v/1e3:.0f}K" if v >= 1e3 else f"${v:,.0f}"

def _join(items):
    items = [i for i in items if i]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""

def services_mentioned(o, company, limit=3):
    """The company's own listed services that appear, as whole words, in the notice title or description."""
    text = ((o.get("title") or "") + " " + (o.get("scope") or "")).lower()
    hits = []
    for sv in company.get("services") or []:
        s = str(sv).strip()
        if len(s) < 3: continue
        if re.search(r"(?<![a-z])" + re.escape(s.lower()) + r"(?![a-z])", text): hits.append(s)
        if len(hits) >= limit: break
    return hits

def assess(o, company):
    reasons = o.get("reasons") or []
    flags = {"outside": False, "bonding": False, "disq": False, "expired": False}
    naics_exact = naics_related = None; sa_kind = None; sa_required = None
    for r in reasons:
        r = str(r)
        if "DISQUALIFIED" in r: flags["disq"] = True
        if "EXPIRED" in r: flags["expired"] = True
        t = re.sub(r"^[✓◐○△✗⚠]\s*", "", r)
        m = re.match(r"NAICS (\S+) — exact match", t)
        if m: naics_exact = m.group(1)
        m = re.match(r"NAICS (\S+) — related", t)
        if m: naics_related = m.group(1)
        if "SDVOSB matches" in t: sa_kind = "SDVOSB"
        if "SDVOSB required" in t: sa_required = "SDVOSB"
        if t.startswith("Small business"): sa_kind = "SMALL"
        if t.startswith("Full & open"): sa_kind = "OPEN"
        if re.match(r"\$(.+) exceeds bonding", t): flags["bonding"] = True
    # Set-asides the score doesn't name in a reason (8(a), HUBZone, VOSB): read the notice directly.
    sa = (o.get("set_aside") or "").upper()
    certs = [str(c).upper() for c in company.get("certifications") or []]
    for key in ("8(A)", "HUBZONE", "EDWOSB", "WOSB", "VOSB"):
        if key in sa and not sa_kind and not sa_required:
            have = any(key.replace("(", "").replace(")", "") in c.replace("(", "").replace(")", "") for c in certs)
            if key == "VOSB": have = have or any("SDVOSB" in c for c in certs)
            sa_kind, sa_required = (key, None) if have else (None, key)
            if not have: flags["disq"] = True
            break
    loc = (o.get("location") or "").strip().upper()
    cls = GEO.geo_class(loc, company, o.get("pop_country") or "")
    if cls == "outside": flags["outside"] = True
    value = float(o.get("value") or 0); bonding = float(company.get("bonding_capacity") or 0)

    why, watch, check = [], [], []
    # Sentence 1: what the work is (NAICS code and the company's own services the notice mentions)
    svc = services_mentioned(o, company); first = []
    if naics_exact: first.append(f"it's classified under NAICS {naics_exact}, one of your codes")
    elif naics_related: first.append(f"its NAICS code {naics_related} is in the same industry group as one of yours")
    if svc: first.append(f"{'it ' if not first else ''}mentions {_join(svc)}, {'services' if len(svc) > 1 else 'a service'} you list")
    if first: why.append(", and ".join(first) if len(first) > 1 else first[0])
    # Sentence 2: who can bid
    if sa_kind == "SDVOSB": why.append("it's set aside for SDVOSBs, and your profile lists SDVOSB certification"); check.append("confirm your SDVOSB certification is current in SAM.gov")
    elif sa_kind == "SMALL": why.append("it's a small business set-aside"); check.append(f"confirm you meet the size standard{' for NAICS ' + o['naics'] if o.get('naics') else ''}")
    elif sa_kind in SET_ASIDE_NAMES: why.append(f"it's set aside for {SET_ASIDE_NAMES[sa_kind]}, and your profile lists that certification"); check.append("confirm your certification is current in SAM.gov")
    elif sa_kind == "OPEN": watch.append("there's no set-aside, so expect more competition")
    if sa_required: watch.insert(0, f"it's restricted to {SET_ASIDE_NAMES.get(sa_required, sa_required)}, which your profile doesn't list")
    # Sentence 3: where, and whether it fits your bonding
    third = []
    if cls == "in_area": third.append(f"the work is in {state_name(loc)}" + ("" if GEO.is_nationwide(company) else ", inside your service area"))
    elif cls == "adjacent": watch.append(f"{state_name(loc)} borders your service area")
    elif cls == "outside": watch.append(f"{state_name(loc) or 'the place of performance'} is outside your service area")
    else: check.append("the place of performance isn't listed in the SAM.gov notice")
    if value > 0 and bonding > 0 and value <= bonding: third.append(f"{'its' if third else 'its'} listed value of {_money(value)} is within your {_money(bonding)} bonding capacity")
    elif flags["bonding"]: watch.insert(0, f"its listed value of {_money(value)} is above your {_money(bonding)} bonding capacity")
    elif value <= 0: check.append("no value is listed yet, so bonding can't be checked")
    if third: why.append(", and ".join(third))
    if not o.get("due_date"): check.append("no response deadline is listed")

    sc = int(o.get("score") or 0)
    unknown = [c for c in check if c.startswith(("the place", "no value", "no response"))]
    if flags["expired"]: label = "Closed"
    elif flags["disq"]: label = "Not eligible"
    elif sc >= 75 and (flags["outside"] or flags["bonding"]): label = "Good match, bonding risk" if flags["bonding"] else "Good match, outside your area"
    elif sc >= 75 and unknown: label = "Strong technical match"
    elif sc >= 75: label = "Strong fit"
    elif sc >= 55: label = "Moderate fit"
    else: label = "Weak fit"
    practical = sc >= 75 and not any(flags.values())
    tone = "good" if label == "Strong fit" else "good_check" if label == "Strong technical match" else "warn" if label in (
        "Good match, bonding risk", "Good match, outside your area", "Moderate fit") else "muted"
    return {"label": label, "short": SHORT[label], "tone": tone, "practical": practical, "flags": flags, "score": sc,
            "why": why[:3], "watch": watch[:2], "check": check[:3]}

def sentence(parts):
    """Why-it-fits points read best as short separate sentences; to-check items as one list."""
    return " ".join(p[0].upper() + p[1:] + "." for p in parts if p)

def as_list(parts):
    if not parts: return ""
    s = "; ".join(p for p in parts if p)
    return s[0].upper() + s[1:] + "."

def email_order(opps, company):
    """Practical fits first, then by score. Opportunities that aren't eligible or have closed never go in an email."""
    rows = []
    for o in opps:
        a = assess(o, company)
        if a["flags"]["disq"] or a["flags"]["expired"]: continue
        rows.append((not a["practical"], -a["score"], o))
    return [o for _, _, o in sorted(rows, key=lambda t: (t[0], t[1]))]
