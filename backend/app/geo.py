"""Geographic scope for what customers see and get alerted about. Filtering only: Fit Scores are not changed.

Scopes a company can pick (saved per company):
  area           My service area only
  area_adjacent  My service area and neighboring states (default for regional companies)
  nationwide     Nationwide (default when the company chose nationwide coverage or set no regions)
  outside        Outside my service area (to browse what the default view hides)
Each opportunity is classed as in_area, adjacent, outside or unknown (no place of performance listed).
Unknown locations are shown in every view except "outside", labeled "Location not listed".
Opportunities a customer has already acted on (any status other than new) are always shown.
"""
STATE_ADJ={"AL":["FL","GA","MS","TN"],"AK":[],"AZ":["CA","CO","NV","NM","UT"],"AR":["LA","MS","MO","OK","TN","TX"],
"CA":["AZ","NV","OR"],"CO":["AZ","KS","NE","NM","OK","UT","WY"],"CT":["MA","NY","RI"],"DE":["MD","NJ","PA"],
"DC":["MD","VA"],"FL":["AL","GA"],"GA":["AL","FL","NC","SC","TN"],"HI":[],"ID":["MT","NV","OR","UT","WA","WY"],
"IL":["IN","IA","KY","MO","WI"],"IN":["IL","KY","MI","OH"],"IA":["IL","MN","MO","NE","SD","WI"],"KS":["CO","MO","NE","OK"],
"KY":["IL","IN","MO","OH","TN","VA","WV"],"LA":["AR","MS","TX"],"ME":["NH"],"MD":["DE","PA","VA","WV","DC"],
"MA":["CT","NH","NY","RI","VT"],"MI":["IN","OH","WI"],"MN":["IA","ND","SD","WI"],"MS":["AL","AR","LA","TN"],
"MO":["AR","IL","IA","KS","KY","NE","OK","TN"],"MT":["ID","ND","SD","WY"],"NE":["CO","IA","KS","MO","SD","WY"],
"NV":["AZ","CA","ID","OR","UT"],"NH":["ME","MA","VT"],"NJ":["DE","NY","PA"],"NM":["AZ","CO","OK","TX","UT"],
"NY":["CT","MA","NJ","PA","VT"],"NC":["GA","SC","TN","VA"],"ND":["MN","MT","SD"],"OH":["IN","KY","MI","PA","WV"],
"OK":["AR","CO","KS","MO","NM","TX"],"OR":["CA","ID","NV","WA"],"PA":["DE","MD","NJ","NY","OH","WV"],"RI":["CT","MA"],
"SC":["GA","NC"],"SD":["IA","MN","MT","NE","ND","WY"],"TN":["AL","AR","GA","KY","MS","MO","NC","VA"],
"TX":["AR","LA","NM","OK"],"UT":["AZ","CO","ID","NV","NM","WY"],"VT":["MA","NH","NY"],"VA":["KY","MD","NC","TN","WV","DC"],
"WA":["ID","OR"],"WV":["KY","MD","OH","PA","VA"],"WI":["IL","IA","MI","MN"],"WY":["CO","ID","MT","NE","SD","UT"]}

NATIONWIDE_REGIONS={"USA","US","UNITED STATES","NATIONWIDE","ALL","ALL STATES","CONUS"}
SCOPES=("area","area_adjacent","nationwide","outside")
SCOPE_LABELS={"area":"My service area only","area_adjacent":"My service area and neighboring states","nationwide":"Nationwide","outside":"Outside my service area"}
US_CODES={"USA","US","UNITED STATES",""}

def regions(cd):
    return [str(r).strip().upper() for r in (cd.get("regions") or []) if str(r).strip()]

def is_nationwide(cd):
    rs=regions(cd)
    return not rs or any(r in NATIONWIDE_REGIONS for r in rs)

def default_scope(cd):
    return "nationwide" if is_nationwide(cd) else "area_adjacent"

def geo_class(state, cd, country=""):
    """in_area | adjacent | outside | unknown, relative to the company's regions."""
    country=(country or "").strip().upper()
    if country and country not in US_CODES: return "outside"
    st=(state or "").strip().upper()
    if not st or len(st)!=2: return "unknown"
    if is_nationwide(cd): return "in_area"
    rs=regions(cd)
    if st in rs: return "in_area"
    if any(st in STATE_ADJ.get(r,[]) for r in rs): return "adjacent"
    return "outside"

def visible(scope, cls, status="new"):
    if status and status!="new": return not (scope=="outside" and cls!="outside")
    if scope=="nationwide": return True
    if scope=="outside": return cls=="outside"
    if scope=="area": return cls in ("in_area","unknown")
    return cls in ("in_area","adjacent","unknown")   # area_adjacent
