"""What the contractor wrote against what the solicitation asks for, and against the contractor's own answers. Called by crosscheck.review.
General ideas, not phrases: work that is required but refused; opposites; a number on the same topic; a time outside a limit; a person, phone, subcontractor,
bond or price given two ways; and terms of the contractor's own. Anything a person could read two ways is asked, never decided."""
import re
from app.consistency import W

NUMW = "|".join(W); N = rf"(\d[\d,]*(?:\.\d+)?|{NUMW})"
def num(x):
    x = x.lower().replace(",", ""); return float(x) if re.match(r"\d", x) else float(W[x]) if x in W else None
def sents(t): return [x.strip() for x in re.split(r"(?<=[.;!?])\s+(?=[A-Z\"\u201c(])", " ".join((t or "").split())) if x.strip()]
NEG = r"\b(?:no|not|never|without|isn't|aren't|won't|don't|doesn't)\b"

# ---- opposites: what the solicitation says | what would contradict it | how to name it
ROOFY = r"(?:membrane|roof(?:ing)?|system|sheets?|tpo|epdm|pvc)\b[^.;]{0,40}\b"
OPP = [(r"fully adhered", ROOFY + r"(?:mechanically (?:fastened|attached)|loose[- ]laid|ballasted)", "how the system is held down"), (r"mechanically (?:fastened|attached)", ROOFY + r"(?:fully adhered|loose[- ]laid|ballasted)", "how the system is held down"),
       (r"remain (?:\w+ )?(?:occupied|open|in (?:operation|use|service))|(?:occupied|operational) (?:during|throughout)", r"\b(?:building|center|floors?|school|clinic|shop|offices?|facility|laborator\w+|library|plant|site|wing|hospital|college)\b[^.;]{0,30}\b(?:is|are|be|stays?|will be|remains?) (?:\w+ )?(?:closed|vacant|vacated|empty|emptied|shut down)\b(?! to (?:the public|visitors|traffic))|\b(?:move|moves|clear|empty|vacate) (?:everyone|all (?:staff|occupants|tenants|students|employees))\b", "whether the building stays in use"),
       (r"\b(?:two|three|four|\d|multiple|several) phases\b|\bphased\b", r"\b(?:a |one )?single phase\b|\bone phase\b|\ball at once\b|\bin one go\b|\bwithout phas\w+", "phasing"),
       (r"full[- ]time (?:\w+ ){0,2}(?:superintendent|supervisor|safety|quality)|superintendent[^.]{0,40}at all times", r"\b(?:superintendent|supervisor|foreman)\b[^.]{0,60}\b(?:part[- ]time|half[- ](?:days?|time)|splits?|divides?|shares?|another (?:job|site|project)|two (?:jobs|sites|projects)|as needed)\b|\b(?:splits?|divides?|shares?) (?:his|her|their) time\b", "the superintendent's time on site"),
       (r"\bnew\b(?! (?:york|jersey|mexico|hampshire|orleans))", r"\b(?:used|refurbished|reconditioned|remanufactured|second[- ]hand|salvaged) (?:\w+ ){0,3}(?:units?|equipment|material|pumps?|boilers?|switchgear|panels?|gear|parts)\b", "new or used equipment"),
       (r"\bremove\b[^.]{0,80}\b(?:roof|floor|carpet|tile|paving|siding|membrane)", r"\b(?:over|on top of) the (?:existing|old|current)\b|\brecover\b|\boverlay\b", "taking out the old material"),
       (r"lump[- ]sum|firm[- ]fixed[- ]price", r"time[- ]and[- ]materials?|\bT&M\b|cost[- ]plus|\bhourly (?:basis|rate basis)\b|\bbill(?:ed)? by the hour\b", "the kind of price"),
       (r"buy american|domestic (?:construction )?material|american[- ]made|made in (?:the )?(?:usa|united states)", r"\bimported\b|\bforeign[- ]made\b|\bmade in (?!the u|u|america)", "where materials are made")]
# ---- work that is required, and words that say it won't be done
REFUSE = re.compile(r"\b(?:is|are|was)(?:n't| not) (?:part of|included in|in|covered by) (?:our|this|the) (?:offer|price|scope|work|proposal|bid|quote)\b|\bnot included\b|\b(?:stays?|remains?|left|leave|leaves|leaving)\b[^.]{0,30}\b(?:as (?:it is|they are|is|found)|in place|where (?:it is|they are)|untouched|on (?:the )?(?:roof|site))\b|\b(?:for|by) (?:your|the (?:owner|government|customer|agency|building|college|facility)(?:'s)?)(?: own)? (?:staff|crew|people|workers|forces|team)\b(?= to\b|[.;]|$)|\b(?:up to|responsibility of|handled by|done by) (?:the )?(?:owner|others|government|customer|agency|you)\b|\bby others\b|\b(?:we|our crew|our price|our offer) (?:will not|won't|do not|don't|does not|doesn't|cannot|can't) (?:be )?(?:replac\w+|remov\w+|provid\w+|install\w*|train\w*|test\w*|dispos\w+|furnish\w*|clean\w*|patch\w*|paint\w*|cover|handle|do)\b", re.I)
GEN = {"the", "and", "for", "our", "are", "was", "has", "have", "its", "not", "all", "any", "per", "but", "who", "can", "may", "own", "out", "off", "into", "over", "when", "than", "then", "more", "less", "also", "only", "licensed", "contractor", "shall", "existing", "work", "building", "system", "systems", "government", "provide", "furnish", "install", "remove", "replace", "complete", "project", "required", "offeror", "offerors", "site", "area", "areas", "floor", "roof", "room", "rooms", "price", "proposal", "before", "after", "during", "under", "their", "other", "with", "from", "that", "this", "each", "staff", "your", "crew", "people", "offer", "part", "stays", "stay", "where", "they", "will", "one", "two", "new", "old", "take", "away", "left", "place", "include", "including", "associated", "related", "necessary", "located", "period", "performance", "days", "calendar"}
def _st(w): return re.sub(r"(?:ings?|ers?|es|s|ed|al|ment)$", "", w)[:6] if len(w) > 4 else w
def nouns(t): return {_st(w) for w in re.findall(r"[a-z]{3,}", (t or "").lower()) if w not in GEN}
def required(notice):
    """Sentences that oblige the contractor to do something, with the things they name."""
    out = []
    for s in sents(notice):
        if re.search(r"\b(?:contractor|offeror|vendor|awardee)\b[^.]{0,30}\b(?:shall|must|will|is (?:required|responsible))\b|^(?:remove|replace|furnish|provide|install|repair|demolish)\b", s, re.I) and not re.search(r"\bshall not\b", s, re.I): out.append((s, nouns(s)))
    return out
def _cut(t, n=150): t = " ".join((t or "").split()); return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "\u2026"

# ---- a number on the same topic. want: 'least' the solicitation's number is the smallest allowed, 'most' the largest
TOPIC = [("notice", r"\bnotice\b(?! to proceed)", r"days?|weeks?|hours?|business days|working days", "least", "advance notice"), ("bond", r"\bbid (?:bond|guarantee|security)\b", r"%|percent", "least", "the bid guarantee"),
         ("valid", r"\b(?:valid|expires?|good for|held? firm|acceptance period|remain open)\b", r"days?", "least", "how long the offer stays good"), ("perf", r"\b(?:performance|payment) bonds?\b", r"%|percent", "least", "the performance and payment bonds"),
         ("outage", r"\b(?:outages?|shut ?downs?|interrupt\w*|out of service)\b", r"hours?|minutes?", "most", "how long a shutdown can last"), ("self", r"\b(?:self[- ]perform\w*|own (?:forces|employees|crews?))\b", r"%|percent", "least", "the share of work you do yourself"),
         ("liability", r"\b(?:general liability|per occurrence|aggregate|auto(?:mobile)? liability)\b", r"million", "least", "insurance limits")]
UN = {"week": 7, "weeks": 7, "hour": 1 / 24, "hours": 1 / 24, "minute": 1 / 1440, "minutes": 1 / 1440}
def topic_numbers(t, top, unit):
    o = []
    for s in sents(t):
        if not re.search(top, s, re.I): continue
        for m in re.finditer(rf"\b{N}\s*(?:\(\d+\)\s*)?[- ]?\s*(?:calendar |written |full )?({unit})(?!\w)", s, re.I):
            v = num(m.group(1)); near = re.search(top, s[max(0, m.start() - 70):m.end() + 70], re.I)
            if v is not None and near: o.append((v * UN.get(m.group(2).lower(), 1), m.group(0).strip(), s))
    return o
T1 = r"(\d{1,2})(?::(\d\d))?\s*([ap])\.?\s?m\b\.?"
def clock(m, i): h = int(m.group(i)) % 12 + (12 if m.group(i + 2).lower() == "p" else 0); return h * 60 + int(m.group(i + 1) or 0)
def hhmm(x): h, m = divmod(x, 60); return f"{h % 12 or 12}:{m:02d} {'p' if h % 24 >= 12 else 'a'}.m."
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def check(add, work, S, base, own, title, notice, A, cd, L, pps, notice_n, covers, price_go):
    """Adds findings through crosscheck's own add()."""
    from app.crosscheck import _norm
    talk = [k for k in own if base[k] != "past_performance"]; past = re.compile(r"\b(?:we|our crew|company)\b[^.]{0,25}\b(?:replaced|installed|completed|finished|renovated|have (?:done|installed|replaced|completed))\b", re.I)
    R = required(notice); every = [(k, s) for k in talk for s in S[k] if not past.search(s)]
    # 1. required, and refused
    for k, s in every:
        m = REFUSE.search(s)
        if not m or re.search(r"\b(?:until|unless|except|temporar|overnight)\b", s, re.I): continue
        me = nouns(s[:m.start()] + " " + s[m.end():] + " " + m.group(0)); q = max(((len(me & x), r) for r, x in R), default=(0, ""), key=lambda z: z[0])
        if q[0]: add("confirm", "refuse", (s,), "The solicitation asks for this work, and this reads as if you won't do it. Change the sentence, or confirm that it means something else.", (title[k], s), ("Solicitation", q[1]), work(k))
    # 2. opposites
    for k, s in every:
        for want, anti, what in OPP:
            m = re.search(anti, s, re.I); w = re.search(want, notice, re.I)
            if m and w and not re.search(anti, notice, re.I) and not re.search(NEG + r"[^.;,]{0,25}$", s[:m.start()], re.I): add("confirm", "opp", (s, what), f"This doesn't match the solicitation on {what}. Change it, or confirm that the buyer allows it.", (title[k], s), ("Solicitation", next((x for x in sents(notice) if re.search(want, x, re.I)), "")), work(k))
        m = re.search(r"\b(?:splits?|divides?|shares?|sharing|splitting|dividing)\b[^.;]{0,15}\btime\b|\b(?:part[- ]time|half[- ]time)\b|\b(?:another|other|two|several) (?:jobs?|sites?|projects?)\b", s, re.I); sn = A.get("super_name", "").split(",")[0]
        if m and A.get("super_full") == "yes" and (re.search(r"\bsuperintendent\b", s, re.I) or sn and sn.lower() in s.lower()) and re.search(r"\b(?:will|is|splits?|divides?|shares?|runs?|covers?)\b", s, re.I) and not past.search(s): add("contradiction", "part", (s,), "This has the superintendent on more than this job. Your answer says full time.", (title[k], s), ("Your answer", "Superintendent on site full time: yes"), work(k), work("staffing", "super_full"))
    # 3. a number on the same topic
    for key, top, unit, want, what in TOPIC:
        need = topic_numbers(notice, top, unit)
        if not need: continue
        lim = max(need) if want == "least" else min(need)
        for k in talk:
            for v, q, s in topic_numbers(" ".join(S[k]), top, unit):
                if past.search(s) or (v >= lim[0] - 1e-9 if want == "least" else v <= lim[0] + 1e-9): continue
                add("contradiction", "topic", (key, k, q), f"You say {q} for {what}. The solicitation says {lim[1]}.", (title[k], s), ("Solicitation", lim[2]), work(k))
    v_ = A.get("validity_days", "")
    if v_.isdigit():
        for k in talk:
            for v, q, s in topic_numbers(" ".join(S[k]), TOPIC[2][1], r"days?"):
                if re.search(r"\b(?:offer|quote|quotation|price|bid|proposal)\b", s, re.I) and int(v) != int(v_): add("contradiction", "valid2", (k, q), f"This says {q}. Your answer says the offer is good for {v_} days.", (title[k], s), ("Your answer", f"{v_} days"), work(k), work("cover", "validity_days"))
    # 4. clock times and days
    win = re.search(rf"\b(?:between|from|hours (?:are|of)[^.]{{0,20}}?)\s*{T1}\s*(?:to|and|-|\u2013|until|through)\s*{T1}", notice, re.I); aft = [(m, x) for x in sents(notice) for m in [re.search(rf"\b(?:after|no earlier than|not before)\s+{T1}", x, re.I)] if m]
    for k, s in every:
        m = re.search(rf"\b(?:from|between)\s+{T1}\s*(?:to|and|-|\u2013|until|through)\s*{T1}", s, re.I)
        if not m or base[k] in ("cover", "quote_letter") and re.search(r"\b(?:call|phone|office|answer)\b", s, re.I): continue
        a, b = clock(m, 1), clock(m, 4)
        if win and not aft and (a < clock(win, 1) or (b > clock(win, 4) and b > a)): add("confirm", "clock", (s,), f"These hours run outside the ones the solicitation gives ({hhmm(clock(win, 1))} to {hhmm(clock(win, 4))}). Confirm the buyer allows it, or change them.", (title[k], s), ("Solicitation", next((x for x in sents(notice) if win.group(0) in x), "")), work(k))
        for w, x in aft:
            if clock(w, 1) > 12 * 60 and a < clock(w, 1) and a >= 5 * 60 and (nouns(s) & nouns(x[:w.start()] + " ") or re.search(r"\b(?:nois\w+|loud|demolition|work)\b", s, re.I)) and not re.search(r"\bquiet\b", s, re.I): add("confirm", "after", (s,), f"The solicitation puts some work after {hhmm(clock(w, 1))}. These hours start at {hhmm(a)}. Change them, or confirm that this is different work.", (title[k], s), ("Solicitation", x), work(k))
    wk = next((x for x in sents(notice) if re.search(r"\b(?:outages?|shut ?downs?)\b[^.]{0,60}\bone weekend\b", x, re.I)), None)
    for k, s in every:
        m = re.search(rf"\b({'|'.join(DAYS)})\b[^.;]{{0,25}}\b(?:to|through|until|and ends)\b[^.;]{{0,15}}?\b({'|'.join(DAYS)})\b", s, re.I)
        if wk and m and re.search(r"\b(?:outages?|shut ?downs?|power)\b", s, re.I):
            i, j = DAYS.index(m.group(1).lower()), DAYS.index(m.group(2).lower()); span = [(i + n) % 7 for n in range((j - i) % 7 + 1)]
            if [d for d in span if d in (1, 2, 3)] or (0 in span and "morning" not in s.lower()): add("contradiction", "span", (s,), "This shutdown lasts longer than the one weekend the solicitation allows.", (title[k], s), ("Solicitation", wk), work(k))
    # 5. people
    for k, s in every:
        for role, f, nm in (("project manager", "pm_name", "project manager"), ("superintendent", "super_name", "superintendent")):
            m = re.search(rf"\b([A-Z][a-z]+ [A-Z][a-z]+)\s+(?:is|will be|serves as|acts as)\s+(?:the|our|your)\s+(?:\w+ )?{role}\b", s); who = A.get(f, "")
            if m and who and _norm(m.group(1)) not in _norm(who): add("contradiction", "who", (m.group(1), role), f"This makes {m.group(1)} the {nm}. Your answer names {_cut(who, 50)}.", (title[k], s), ("Your answer", who), work(k), work("staffing", f))
    # 6. who does the work
    subs = [x.strip() for x in re.split(r"[;\n]", A.get("subs", "")) if x.strip()]
    if subs:
        for k, s in every:
            if re.search(r"\b(?:no|without(?: any)?|not (?:use|hire|need) any|don't use|won't use(?: any)?) subcontract\w*|\b(?:all|every part) of the work\b[^.]{0,30}\bour own\b|\b(?:our own (?:crews?|people|employees|forces)) (?:do|does|perform|handle)s? (?:all|everything|every part)\b|\b100 ?(?:%|percent) (?:self[- ]perform|of the work)", s, re.I): add("contradiction", "nosub", (s,), "This says you won't subcontract, but your answers list subcontracted work.", (title[k], s), ("Your answer", "; ".join(subs)), work(k), work("staffing", "subs"))
            m = re.search(r"\b(?:our own|own) (?:crews?|people|employees|workers|\w+ians|forces)\b[^.;]{0,15}?\b(?:do|does|perform|performs|handle|handles|complete|completes|install|installs)\b(?P<x>[^.;]+)", s, re.I)
            if m:
                hit = next((b for b in subs if nouns(b) & nouns(m.group("x"))), None)
                if hit: add("contradiction", "ownsub", (s, hit), f"This gives the work to your own crew, but your answers list \u201c{_cut(hit, 60)}\u201d as subcontracted.", (title[k], s), ("Your answer", "; ".join(subs)), work(k), work("staffing", "subs"))
    # 7. a phone number or address that isn't yours
    known = re.sub(r"\D", "", " ".join(f"{k_} {v}" for k_, v in A.items()) + " " + str(cd.get("phone") or "")) + "|" + re.sub(r"\D", "", " ".join(str(p.get(x) or "") for p in pps or [] for x in ("poc_phone", "contact_phone", "reference", "reference_phone", "customer_phone"))) + "|" + re.sub(r"\D", "", notice)
    mails = (" ".join(str(v) for v in A.values()) + " " + str(cd.get("email") or "") + " " + " ".join(str(v) for p in pps or [] for v in p.values()) + " " + notice).lower()
    for k in talk:
        for s in S[k]:
            for m in re.finditer(r"(?<!\d)\(?(\d{3})\)?[ .-](\d{3})[ .-](\d{4})(?!\d)", s):
                if "".join(m.groups()) not in known and A.get("poc"): add("confirm", "phone", (m.group(0),), f"{m.group(0)} isn't the phone number in your answers or profile. Fix one, or confirm that it's right.", (title[k], s), ("Your answer", A.get("poc", "")), work(k))
            for m in re.finditer(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", s):
                if m.group(0).lower().rstrip(".") not in mails and A.get("poc"): add("confirm", "mail", (m.group(0),), f"{m.group(0)} isn't the email address in your answers or profile. Fix one, or confirm that it's right.", (title[k], s), ("Your answer", A.get("poc", "")), work(k))
    # 8. bonding
    for k, s in ((k, s) for k in talk for s in S[k]):
        m = re.search(r"\bbond(?:ing|ed)?\b[^.]{0,50}?\$\s?([\d,.]+)\s*(million|m\b|k\b)?", s, re.I)
        if m:
            try: v = float(m.group(1).replace(",", "").rstrip(".")) * {"million": 1e6, "m": 1e6, "k": 1e3}.get((m.group(2) or "").lower(), 1)
            except ValueError: continue
            have = [float(cd.get(x) or 0) for x in ("bonding_capacity", "aggregate_bonding")]; cap = have[1] if re.search(r"aggregate|total|all (?:jobs|projects)", s[max(0, m.start() - 40):m.end() + 30], re.I) and have[1] else have[0]
            if cap and v > cap * 1.001 and v not in have: add("contradiction", "bondcap", (v,), f"This claims {_money(v)} of bonding. Your company profile says {_money(cap)}.", (title[k], s), ("Company profile", _money(cap)), work(k), {"view": "company"})
    # 9. prices
    for k, s in ((k, s) for k in talk for s in S[k]):
        m = re.search(r"\$\s?([\d,]+(?:\.\d+)?)\s*(?:per|a|an|each|/)\s*(?:square|linear|cubic)?\s*(?:foot|feet|yard|sf|lf|cy|each|unit|ton|hour|door|opening|day)?", s, re.I)
        if m and not re.search(r"wage|insur|million", s, re.I):
            v = float(m.group(1).replace(",", "")); got = [l for l in L if l["by_unit"] and l["price"] and covers(s[:m.start()] + " unit price", l["desc"])[0] == "yes"]
            if got and all(abs(l["price"] - v) > .004 for l in got): add("contradiction", "uprice", (v, got[0]["desc"]), f"The text says {_money(v)}. Your price line \u201c{_cut(got[0]['desc'], 60)}\u201d says {_money(got[0]['price'])}.", (title[k], s), ("Price lines", f"{got[0]['desc']}, {_money(got[0]['price'])} per {got[0]['unit']}"), work(k), price_go)
    lump = [l for l in L if not l["by_unit"] and l["price"]]; big = max((l["price"] * (l["qty"] or 1) for l in lump), default=0)
    for l in L:
        if l["by_unit"] and l["price"] and l["qty"] and big and l["price"] * l["qty"] > big * .75 and len(lump) >= 1 and re.search(r"unit price|additional|extra|beyond|damaged|unforeseen|allowance", l["desc"], re.I): add("confirm", "slip", (l["desc"], l["price"]), f"\u201c{_cut(l['desc'], 60)}\u201d comes to {_money(l['price'] * l['qty'])}, close to or more than your main price of {_money(big)}. Check the decimal point and the quantity.", ("Price lines", f"{l['qty']:g} {l['unit']} at {_money(l['price'])}"), None, price_go)
    for l in L:                                                                          # a size in the price that the solicitation gives differently
        for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)[- ]?(mil|gauge|amp|volt|ton|kw|kva|horsepower|hp|gallon)s?\b", l["desc"], re.I):
            u = m.group(2).lower().replace("horsepower", "hp"); have = {float(x.group(1).replace(",", "")): x.group(0) for x in re.finditer(r"(\d[\d,]*(?:\.\d+)?)[- ]?(mil|gauge|amp|volt|ton|kw|kva|horsepower|hp|gallon)s?\b", notice, re.I) if x.group(2).lower().replace("horsepower", "hp") == u}
            if have and float(m.group(1).replace(",", "")) not in have: add("contradiction", "psize", (l["desc"], m.group(0)), f"Your price line says {m.group(0)}. The solicitation says {', '.join(list(have.values())[:3])}.", ("Price lines", l["desc"]), ("Solicitation", next((x for x in sents(notice) if next(iter(have.values())) in x), "")), price_go)
    ph = {}
    for l in L:
        m = re.search(rf"\b(phase|building|wing|area|option|zone)\s+(\d|one|two|three|four)\b", l["desc"], re.I)
        if m: ph.setdefault(m.group(1).lower(), set()).add(int(num(m.group(2))))
    for w, got in ph.items():
        m = re.search(rf"\b{N}\s+(?:\(\d\)\s*)?{w}s\b", notice, re.I); n = int(num(m.group(1)) or 0) if m else 0; named = {int(x) for x in re.findall(rf"\b{w}\s+(\d)\b", notice, re.I)}; ask = set(range(1, n + 1)) if 1 < n < 10 else named if len(named) > 1 else set()
        gap = sorted(ask - got) if got & ask else []
        if gap: add("missing", "gap", (w, tuple(gap)), f"The solicitation has {len(ask)} {w}s. Your price lines cover {w} {', '.join(map(str, sorted(got)))} but not {w} {', '.join(map(str, gap))}.", ("Price lines", "; ".join(l["desc"] for l in L[:4])), ("Solicitation", next((x for x in sents(notice) if re.search(rf"\b{w}s?\b", x, re.I)), "")), price_go)
    for l in L:                                                                          # a count in the price that the solicitation gives differently
        for m in re.finditer(rf"\b{N}\s+((?:[\w-]+\s+){{0,4}}?)(units?|doors|drains|windows|boilers|pumps|pads|panels|fixtures|curbs|hatches|offices|restrooms|chillers|generators|elevators|tanks)\b", l["desc"], re.I):
            v, th = num(m.group(1)), m.group(3).lower().rstrip("s"); have = {num(x.group(1)): x.group(0) for x in re.finditer(rf"\b{N}\s+(?:[\w-]+\s+){{0,6}}?{th}s?\b", notice, re.I)}
            if have and v not in have and len(have) == 1: add("confirm", "pcount", (l["desc"], m.group(0)), f"Your price line says \u201c{m.group(0)}\u201d. The solicitation says \u201c{next(iter(have.values()))}\u201d. Fix one, or confirm that this is something different.", ("Price lines", l["desc"]), ("Solicitation", next((x for x in sents(notice) if next(iter(have.values())) in x), "")), price_go)
    # 9b. an organization nobody mentioned: often left over from another offer
    world = _norm(" ".join([notice, str(cd.get("name") or ""), " ".join(str(v) for v in A.values()), " ".join(str(v) for p in pps or [] for v in p.values()), " ".join(l["desc"] for l in L)]))
    for k in talk:
        for s in S[k]:
            for m in re.finditer(r"\b((?:[A-Z][\w&'.-]*\s+){1,5}(?:LLC|L\.L\.C\.|Inc\.?|Incorporated|Corp\.?|Corporation|Company|Ltd\.?|LLP|Public Schools|School District|University|Hospital|Medical Center|Authority|County|City of [A-Z]\w+|Air Force Base))\b", s):
                if re.sub(r"^(?:the|with|for|by|at|from|to) ", "", _norm(m.group(1)).rstrip(".")) not in world and "fictional" not in s.lower(): add("confirm", "org", (m.group(1),), f"\u201c{m.group(1)}\u201d isn't in the solicitation, your answers or your project records. It may be left over from another offer. Take it out, or confirm that it belongs here.", (title[k], s), None, work(k))
    # 10. terms of the contractor's own
    TERM = [(r"\b(?:fuel |material |tariff )?surcharges?\b|\b(?:billed|charged|priced|paid)\b[^.;]{0,40}\b(?:on top of|in addition to|extra|over and above|time and a half|overtime rates?)\b|\bextra charges?\b", "adds a charge on top of your price"), (r"\b(?:price|offer|quote|bid|schedule)\b[^.;]{0,20}\b(?:assumes?|is based on|depends on|only (?:good|valid) if|holds only if)\b", "makes your offer depend on something"), (r"\b(?:payments?|invoices?)\b[^.;]{0,30}\b(?:due|payable|paid)\b[^.;]{0,40}\b(?:\d+|ten|fifteen|thirty) days\b|\bnet[- ]\d{1,2}\b|\binterest\b[^.;]{0,30}\blate\b|\blate fee", "sets your own payment terms"), (r"\b(?:own|standard|company|our)\b[^.;]{0,25}\b(?:wages?|wage rates|pay rates)\b[^.;]{0,30}\b(?:instead|in place|rather|not the)\b|\b(?:instead of|in place of|rather than)\b[^.;]{0,20}\b(?:wage determination|prevailing wages?|davis[- ]bacon)", "sets aside the wage rates the solicitation requires"),
            (r"\b(?:price|prices|pricing|quote)\b[^.;]{0,25}\b(?:may|can|could|might|will)\b[^.;]{0,15}\b(?:change|increase|rise|go up|be adjusted)\b|\bescalation\b|\bsubject to (?:change|increase)\b", "makes your price less than firm"), (r"\b(?:liability|damages)\b[^.;]{0,30}\b(?:limited to|capped|waive[sd]?|not (?:be )?(?:liable|responsible))\b|\b(?:not (?:be )?(?:liable|responsible))\b[^.;]{0,40}\b(?:damage|delay|loss)", "limits what you're responsible for"), (r"\b(?:own|standard|our) terms and conditions\b", "adds your own terms and conditions")]
    for k in talk:
        for s in S[k]:
            for pat, what in TERM:
                m = re.search(pat, s, re.I)
                if m and not re.search(r"\bsubcontract|\bsupplier|\bvendor", s, re.I) and _norm(s) not in notice_n: add("confirm", "term", (s, what), f"This {what}. Some buyers reject an offer that changes their terms. Ask before the question deadline, take it out, or confirm that you mean it.", (title[k], s), None, work(k)); break


def _money(v): return f"${v:,.2f}".replace(".00", "")
