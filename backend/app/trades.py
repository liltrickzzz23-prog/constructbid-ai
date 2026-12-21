"""Trade matching: does the main work in a notice match the work the company says it does?

Rules (each is tested in tests/test_trades.py):
- The company's trades come only from what it listed: its services and its NAICS codes. Nothing else is assumed.
- The notice's main work (primary scope) comes from its title first, then its NAICS code. Trades that only appear
  further down the notice text are "also mentioned": parts of the job a subcontractor might do.
- A shared broad NAICS code (236220 commercial building, for example) never makes a high score on its own.
- Every score comes with the evidence behind it, worded so it never says the company does something it didn't list.
"""
import re

# trade -> (display name, phrases, NAICS codes that mean this trade)
TRADES = {
    "general":     ("general construction", [r"general construction", r"general contract\w*", r"construction", r"design[- ]build", r"macc", r"matoc", r"satoc"], {"236"}),
    "renovation":  ("renovation and alterations", [r"renovat\w*", r"alteration\w*", r"remodel\w*", r"rehabilitat\w*", r"modernization", r"repair (and|&) alteration\w*",
                     r"tenant improvement\w*", r"interior (renovation|finish\w*|upgrade\w*)"], set()),
    "newbuild":    ("new building construction", [r"new construction", r"construct (a|an|the) new", r"new (building|facility|facilities|barracks|hangar|warehouse|greenhouse|clinic|dormitor\w*)",
                     r"build[- ]?out", r"addition", r"expansion", r"greenhouse"], set()),
    "hvac":        ("HVAC", [r"hvac", r"heating", r"heaters?", r"ventilation", r"air[- ]condition\w*", r"air handl\w*", r"ahu", r"chiller\w*", r"boiler\w*", r"cooling tower\w*", r"duct\w*",
                     r"rooftop unit\w*", r"rtus?", r"heat pump\w*", r"fan coil\w*", r"vav", r"refrigeration", r"steam (line|distribution)", r"exhaust fan\w*", r"bas\b", r"building automation", r"controls upgrade"], set()),
    "plumbing":    ("plumbing", [r"plumbing", r"plumber", r"domestic water", r"water heater\w*", r"toilet\w*", r"sink\w*", r"lavator\w*", r"(?<!prefabricated )(?<!prefab )restroom\w*", r"backflow", r"sanitary (line|piping)"], set()),
    "mechanical":  ("mechanical (HVAC and plumbing)", [r"mechanical"], {"238220"}),
    "electrical":  ("electrical", [r"electrical", r"electric", r"lighting", r"wiring", r"switchgear", r"generator\w*", r"transformer\w*", r"power distribution",
                     r"panelboard\w*", r"ups system", r"low voltage", r"mass notification", r"substation\w*", r"ev charg\w*", r"photovoltaic", r"solar"], {"238210", "237130"}),
    "roofing":     ("roofing", [r"roof(?!\s?tops?\b)\w*", r"re-?roof\w*"], {"238160"}),
    "landscaping": ("landscaping and grounds", [r"landscap\w*", r"grounds maintenance", r"mowing", r"irrigation", r"tree (removal|trimming|planting|work|clearing|felling)", r"(powerline|right[- ]of[- ]way) clearing", r"turf", r"vegetation",
                     r"herbicide\w*", r"weed control", r"pesticide\w*", r"brush (clearing|removal)", r"seeding"], {"561730"}),
    "fencing":     ("fencing", [r"fenc\w*"], set()),
    "paving":      ("paving", [r"pav(e|ed|es|ing|ement|ements)", r"asphalt", r"parking lot\w*", r"sealcoat\w*", r"striping", r"taxiway\w*", r"runway\w*", r"airfield rubber"], set()),
    "concrete":    ("concrete", [r"concrete", r"foundation\w*", r"flatwork", r"sidewalk\w*", r"curb\w*", r"slab\w*"], {"238110"}),
    "sitework":    ("excavation and site work", [r"excavat\w*", r"grading", r"earthwork", r"site prep\w*", r"site work", r"sitework", r"(?<!tree )(?<!powerline )(?<!line )(?<!snow )(?<!vegetation )clearing", r"grubbing", r"soil",
                     r"trench\w*", r"stormwater", r"storm drain\w*", r"site drainage", r"erosion", r"culvert\w*", r"fill\b"], {"238910"}),
    "demolition":  ("demolition", [r"demoli\w*", r"tear[- ]down"], set()),
    "painting":    ("painting and coatings", [r"paint\w*", r"coating\w*", r"wallcovering\w*"], {"238320"}),
    "flooring":    ("flooring", [r"flooring", r"floor (covering|tile|replacement|finish\w*|repair\w*|coating\w*)", r"carpet\w*", r"vct", r"terrazzo", r"tile\w*", r"grout\w*"], {"238330"}),
    "masonry":     ("masonry", [r"masonry", r"brick\w*", r"cmu", r"tuck ?point\w*", r"stone ?work"], {"238140"}),
    "carpentry":   ("drywall and carpentry", [r"drywall", r"framing", r"carpentry", r"millwork", r"casework", r"acoustical", r"ceiling\w*"], {"238310", "238350", "238130"}),
    "glazing":     ("windows, doors and glazing", [r"window\w*", r"glazing", r"curtain wall\w*", r"storefront\w*", r"door\w*"], {"238150"}),
    "structural":  ("structural steel", [r"structural", r"steel erection", r"steel framing"], {"238120"}),
    "fireprot":    ("fire protection", [r"sprinkler\w*", r"fire suppression", r"fire protection"], set()),
    "firealarm":   ("fire alarm", [r"fire alarm\w*", r"mass notification"], set()),
    "abatement":   ("abatement and remediation", [r"asbestos", r"lead (based )?paint abatement", r"(?<!rodent )(?<!pest )(?<!weed )(?<!noise )(?<!odor )(?<!bird )abatement", r"mold", r"remediation", r"hazardous (materials?|waste) (removal|abatement|remediation)"], {"562910", "562211", "562998"}),
    "elevator":    ("elevators", [r"elevator\w*", r"escalator\w*"], {"238290"}),
    "roads":       ("roads and bridges", [r"highway\w*", r"bridge\w*", r"road\w*", r"street\w*"], {"237310"}),
    "water":       ("water and sewer lines", [r"water main\w*", r"water lines?", r"water well\w*", r"domestic well\w*", r"sewer\w*", r"water (distribution|treatment)", r"wastewater", r"lift station\w*", r"pump station\w*", r"pipeline\w*"], {"237110", "237120"}),
    "marine":      ("marine and dredging", [r"marine(?!\s+corps)", r"dredg\w*", r"pier\w*", r"wharf\w*", r"bulkhead\w*", r"seawall\w*", r"jett(y|ies)", r"breakwater\w*", r"shoreline"], {"237990"}),
    "dam":         ("dams and levees", [r"dam\b", r"dams\b", r"levee\w*", r"spillway\w*", r"lock and dam"], set()),
}
NAME = {k: v[0] for k, v in TRADES.items()}
# A company that lists HVAC or plumbing does "mechanical" work, and the reverse.
COVERS = {"general": {"general", "renovation", "newbuild"}, "renovation": {"renovation"}, "newbuild": {"newbuild"},
          "mechanical": {"mechanical", "hvac", "plumbing"}, "hvac": {"hvac", "mechanical"}, "plumbing": {"plumbing", "mechanical"},
          "sitework": {"sitework", "demolition"}, "demolition": {"demolition"}, "roads": {"roads", "paving"}, "paving": {"paving", "roads"},
          "electrical": {"electrical", "firealarm"}, "fireprot": {"fireprot", "firealarm"}}   # fire alarm work is done by electrical and fire protection firms
GENERAL_ONLY = {"construction"}   # "construction" alone in a title next to a trade name doesn't add general work
BUILDING = {"general", "renovation", "newbuild"}
RX = {k: re.compile(r"(?<![a-z])(" + "|".join(v[1]) + r")(?![a-z])", re.I) for k, v in TRADES.items()}

def naics_trade(code):
    code = str(code or "")
    if not code: return None
    for k, v in TRADES.items():
        for n in v[2]:
            if code.startswith(n) and (len(n) == 6 or k == "general"): return k
    return None

def trades_in(text, skip_general_words=False):
    """Trades named in a piece of text, with how many times each was named."""
    out = {}
    for k, rx in RX.items():
        hits = [m.group(1).lower() for m in rx.finditer(text or "")]
        if skip_general_words and k == "general": hits = [h for h in hits if h not in GENERAL_ONLY]
        if hits: out[k] = len(hits)
    # "mechanical" alone is the HVAC/plumbing trade; "electrical/mechanical" mentions both
    return out

NAICS_NAME = {"236": "building construction", "238220": "plumbing, heating and air-conditioning", "238210": "electrical", "238160": "roofing", "561730": "landscaping services",
              "238110": "concrete", "238910": "site preparation", "238320": "painting", "238330": "flooring", "238140": "masonry", "238310": "drywall", "238350": "finish carpentry",
              "238130": "framing", "238150": "glass and glazing", "562910": "remediation", "238290": "building equipment", "237310": "highway, street and bridge",
              "237110": "water and sewer line", "237120": "oil and gas pipeline", "237990": "other heavy civil", "237130": "power line"}

def company_trades(cd):
    """{trade: (source, evidence)} from what the company listed: services ("service") and NAICS codes ("naics")."""
    out = {}
    for s in cd.get("services") or []:
        found = trades_in(s, skip_general_words=False)
        if len(found) > 1 and "general" in found: found.pop("general")    # "marine construction" is marine work, not general building
        for k in found:
            out.setdefault(k, ("service", f'your listed service "{s.strip()}"'))
    for n in cd.get("naics") or []:
        k = naics_trade(n)
        if k == "general": continue          # 236xxx is too broad to say which building work a company does
        if k and k not in out:
            nm = NAICS_NAME.get(str(n)) or NAICS_NAME.get(str(n)[:3], "")
            out[k] = ("naics", f"your NAICS code {n}" + (f" ({nm})" if nm else ""))
    return out

def _covers(company, trade):
    if trade == "general" and "renovation" in company: return True     # a general construction contract includes renovation work
    return any(trade in COVERS.get(c, {c}) for c in company)

def notice_scope(o, text=""):
    """The notice's main work and the other trades it mentions."""
    title = re.sub(r"^[A-Z0-9]{1,4}\s*--\s*", "", o.get("title") or "")   # drop PSC prefixes like "Z2DA--"
    # "Demolition and installation" of a system = removing the old equipment, not demolition work
    title = re.sub(r"(?i)\b(demolition|removal|demo)\s+(and|&)\s+(installation|install|replacement|reinstallation)\b", r"\3", title)
    nt = naics_trade(o.get("naics"))
    def pick(txt):
        t = trades_in(txt)
        specific = {k for k in t if k not in BUILDING}
        bld = {k for k in t if k in BUILDING and k != "general"}
        if specific: return specific | bld
        if bld: return bld
        if "general" in t: return {"general"}
        return set()
    primary = pick(title); src = "the title"
    if primary and nt and nt not in BUILDING:
        if primary == {"renovation"}: primary = {nt}; src = f"the title and NAICS {o.get('naics')}"   # "Rehabilitation" filed under water-line work is water work
        elif primary == {"general"}: primary = {"general", nt}; src = f"the title and NAICS {o.get('naics')}"
    if not primary:
        lead = " ".join([o.get("scope") or "", text or ""])[:700]
        primary = pick(lead); src = "the start of the notice text"
        if primary == {"general"} and nt and nt != "general": primary = {nt}; src = f"NAICS {o.get('naics')}"
    if not primary and nt:
        primary, src = {nt}, f"NAICS {o.get('naics')}"
    body = trades_in(" ".join([o.get("scope") or "", text or ""]))
    also = {k for k in body if k not in primary and k not in BUILDING}
    return primary, also, src

def title_covers(ct, prim):
    """Does a title's main work include something the company lists (ct: the company's service trades)?"""
    if any(_covers(ct, k) for k in prim if k not in BUILDING): return True
    return bool(ct & BUILDING) and any(_covers(ct, k) for k in prim if k in BUILDING)

def _names(keys):
    keys = sorted(keys, key=lambda k: list(TRADES).index(k))
    n = [NAME[k] for k in keys]
    return n[0] if len(n) == 1 else ", ".join(n[:-1]) + " and " + n[-1] if n else ""

def match(o, cd, text=""):
    """Trade match for one notice and one company: score 0-100, role, and evidence sentences."""
    comp = company_trades(cd)
    primary, also, src = notice_scope(o, text)
    naics = str(o.get("naics") or ""); cn = [str(x) for x in cd.get("naics") or []]
    exact = bool(naics) and naics in cn
    ev = []
    svc_list = [str(x).strip() for x in cd.get("services") or [] if str(x).strip()]
    if not comp:
        s = 55 if exact else 20
        ev.append(("verify", "Your profile lists no services, so the match rests on NAICS codes alone. Add your services for an accurate match."))
        if exact: ev.append(("good", f"NAICS {naics} is one of your codes"))
        return {"score": s, "role": "unknown", "label": _label(s), "primary": sorted(primary), "also": sorted(also), "evidence": ev, "summary": ev[0][1],
                "naics": f"NAICS {naics} is one of your codes" if exact else "", "keywords": ""}
    pm = {k for k in primary if _covers(comp, k)}
    pm_svc = {k for k in primary if _covers({c for c, v in comp.items() if v[0] == "service"}, k)}
    am = {k for k in also if _covers(comp, k)}
    main_txt = f"Main work (from {src}): {_names(primary)}" if primary else "The notice doesn't say what the main work is"
    if primary and pm == primary:
        s = 95 if not primary <= {"general"} else 85
        role = "prime"
        if primary == {"general"} and "general" not in comp:
            s = 70; ev.append(("good", f"{main_txt}. You list renovation ({_why(comp, {'renovation'})}), which is usually part of a general construction contract."))
        else:
            ev.append(("good", f"{main_txt}. That matches {_why(comp, pm)}."))
        if pm_svc != pm:
            s -= 15
            ev.append(("verify", f"{_names(pm - pm_svc)} comes from your NAICS code, not your listed services. Confirm you do this work, or add it to your services."))
    elif pm:
        share = len(pm) / len(primary)
        s = 80 if share >= 0.5 else 65
        role = "prime" if share >= 0.5 else "partial"
        if pm_svc != pm: s -= 10
        ev.append(("good", f"{main_txt}. Part of it matches {_why(comp, pm)}."))
        ev.append(("concern", f"You don't list {_names(primary - pm)}, so you would need subcontractors for that part."))
    elif am:
        s = 50; role = "sub"
        ev.append(("concern", f"{main_txt}, which you don't list."))
        ev.append(("good", f"The notice also mentions {_names(am)}, which matches {_why(comp, am)}. This may be a subcontracting opportunity under the prime contractor."))
    elif (comp.keys() & BUILDING) and primary and not (primary & {"marine", "dam", "roads", "water", "landscaping", "abatement"}):
        s = 40; role = "partial"
        ev.append(("concern", f"{main_txt}. You list {_names(comp.keys() & BUILDING)} but not {_names(primary)}. A general contractor could prime it with specialty subcontractors."))
    else:
        s = 20 if exact else 10; role = "none"
        ev.append(("concern", f"{main_txt}. None of this is among your services ({', '.join(svc_list) or 'none listed'})."))
    if exact:
        if role in ("prime", "partial") and s >= 45: s = min(100, s + 5)
        ev.append(("good" if role == "prime" else "info", f"NAICS {naics} is one of your codes" + ("" if role == "prime" else ", but a shared code alone doesn't show the work matches")))
    return {"score": s, "role": role, "label": _label(s), "primary": sorted(primary), "also": sorted(also), "evidence": ev,
            "summary": ev[0][1], "naics": f"NAICS {naics} is one of your codes" if exact else "", "keywords": ""}

def _why(comp, keys):
    seen = []
    for k in sorted(keys, key=lambda k: list(TRADES).index(k)):
        e = next((comp[c][1] for c in comp if k in COVERS.get(c, {c}) and comp[c][0] == "service"), None) or next((comp[c][1] for c in comp if k in COVERS.get(c, {c})), None)
        if e and e not in seen: seen.append(e)
    return "; ".join(seen)

def _label(s):
    return "Strong trade match" if s >= 75 else "Partial trade match" if s >= 45 else "Weak trade match"
