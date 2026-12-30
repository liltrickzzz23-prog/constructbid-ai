"""Checks that a proposal agrees with itself, and ranks past performance by similarity. No AI, nothing invented:
when the numbers aren't there to decide, the contractor is asked."""
import re, hashlib
from datetime import date

U = {"day": 1, "week": 7, "month": 30}
W = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8, "ten": 10, "twelve": 12}


def _days(t):
    m = re.search(r"(\d+(?:\.\d+)?|" + "|".join(W) + r")\s*(?:\(\d+\)\s*)?(?:to\s+(\d+)\s*|-\s*(\d+)\s*)?(?:calendar |working |business )?(day|week|month)s?\b", t or "", re.I)
    if not m: return None
    hi = m.group(2) or m.group(3); n = float(hi) if hi else float(W.get(m.group(1).lower(), 0) or m.group(1) if m.group(1).lower() in W or m.group(1)[0].isdigit() else 0)
    return round(n * U[m.group(4).lower()])


def phases(txt):
    """[(name, days)] from notes such as 'submittals and mobilization, 15 days; east wing roof, 35 days'."""
    out = []
    for x in re.split(r"[;\n]", txt or ""):
        x = x.strip(" .-\u2022"); d = _days(x)
        if x: out.append((re.sub(r"[,:(]?\s*(about |approximately |~)?(\d+|" + "|".join(W) + r")\s*(calendar |working )?(day|week|month)s?\)?.*$", "", x, flags=re.I).strip(" ,:-") or x, d))
    return out


PREP = re.compile(r"submittal|mobiliz|permit|procure|order|design|survey|award|kick-?off|plan", re.I)
LEADREF = re.compile(r"after (submittal|approval)|submittal approval", re.I)


def _id(kind, *vals): return kind + "_" + hashlib.sha256("|".join(str(v) for v in vals).encode()).hexdigest()[:8]


def notice_conflicts(notice):
    """Places where one solicitation gives two different numbers for the same thing: [(what, first sentence, second sentence)]."""
    from app.attach import _facts, FACTS
    out = []; f = _facts(notice)
    for k, lab, _, _ in FACTS:
        v = list((f.get(k) or {}).items())
        if k == "projects" or len(v) < 2: continue
        (n1, a), (n2, b) = v[:2]
        if a == b: continue
        if k == "page_limit":                                          # a limit each for the technical and price volumes is normal
            part = lambda t: {w for w in ("technical", "price", "past performance", "cover", "quality", "safety", "management") if w in t.lower()}
            if part(a) != part(b): continue
        if k == "pop" and re.search(r"\b(phase|option|clin|item|building)\s*(no\.?\s*)?[\dIVX]", a + " " + b, re.I): continue
        cut = lambda t: t.rstrip(". ") if len(t) <= 150 else t[:148].rsplit(" ", 1)[0] + "\u2026"
        out.append((lab.lower(), cut(a), cut(b)))
    return out


def checks(prop, req, cd, total=None, pps=None):
    """[{id, text, go}] for details that disagree or can't be reconciled without the contractor."""
    A = {k: str(v or "").strip() for k, v in (prop.get("answers") or {}).items()}; out = []
    secs = [s for s in prop.get("sections") or [] if s.get("included", True)]
    from app.propgen import base_key, _money, price_str, _num_tokens
    def at(base):
        s = next((s for s in secs if base_key(s["key"], s.get("title", "")) == base), None); return s["key"] if s else None
    def add(i, t, base, field=None):
        k = at(base)
        if k: out.append({"id": i, "text": t, "go": {"tab": "work", "section": k, **({"field": field} if field else {})}})
    dur = int(A["duration"]) if A.get("duration", "").isdigit() else None
    ph = phases(A.get("phases")); known = [d for _, d in ph if d]
    if dur and ph and len(known) == len(ph) and sum(known) != dur:
        add(_id("sum", dur, known), f"Your phases add up to {sum(known)} days, but you said the work takes {dur}." + (" That can be right if phases overlap; say so in the schedule." if sum(known) > dur else ""), "schedule", "phases")
    pop = next((i for i in req.get("items") or [] if i["id"].startswith("constraint_period_of_performance")), None)
    limit = _days(pop["quote"]) if pop and re.search(r"day|week|month", pop["quote"], re.I) else None
    if dur and limit and dur > limit: add(_id("pop", dur, limit), f"Your {dur}-day duration is longer than the {limit} days the solicitation allows.", "schedule", "duration")
    if A.get("long_lead") or A.get("phases"):
        from app import schedule as SC
        for f in SC.analyze(A, prop.get("_notice") or "")["findings"]:
            if f["level"] == "open": add(_id(f["kind"], f["text"]), f["text"], "schedule", f["field"])
    crew = int(A["crew"]) if A.get("crew", "").isdigit() else None; emp = int(A["employees"]) if A.get("employees", "").isdigit() else None
    if crew and emp and crew > emp and not A.get("subs"): add(_id("crew", crew, emp), f"Peak crew is {crew} but the company has {emp} employees. Say who the rest are, such as a subcontractor.", "staffing", "subs")
    notes = " ".join(A.get(k, "") for k in ("approach", "hazards", "materials", "protection", "inspections"))
    if re.search(r"\bsub(contract\w*|s)?\b", notes, re.I) and not A.get("subs"):
        b = "subcontracting" if at("subcontracting") else "staffing" if at("staffing") else "technical"
        frag = next((x.strip() for x in re.split(r"[;\n]", notes) if re.search(r"\bsub(contract\w*|s)?\b", x, re.I)), "")
        add(_id("subs", frag), f"Your notes mention subcontracted work (\u201c{frag[:110]}\u201d). List what you will subcontract so the proposal says it once and consistently.", b, "subs")
    if total:
        for s in secs:
            for m in re.finditer(r"(?:total|price)[^.$\n]{0,40}\$\s?([\d,]+(?:\.\d\d)?)", s.get("body") or "", re.I):
                v = float(m.group(1).replace(",", ""))
                if abs(v - total) > .005: out.append({"id": _id("price", v, total, s["key"]), "text": f"\u201c{s['title']}\u201d gives a total of {price_str(v)}, but your price lines add up to {price_str(total)}.", "go": {"tab": "work", "section": s["key"]}})
    if dur:
        nt = " ".join((prop.get("_notice") or "").lower().split())
        for s in secs:
            for m in re.finditer(r"\b(?:complete|finish)\w*\b[^.\n]{0,50}\b(?:within|in)\s+(\d+)\s+(?:calendar )?days", s.get("body") or "", re.I):
                if " ".join(m.group(0).lower().split()) in nt: continue            # the solicitation's own sentence, restated
                if int(m.group(1)) != dur: out.append({"id": _id("dur", m.group(1), dur, s["key"]), "text": f"\u201c{s['title']}\u201d says {m.group(1)} days, but your schedule answer is {dur}.", "go": {"tab": "work", "section": s["key"]}})
    need = next((i for i in req.get("items") or [] if i["cat"] == "past_performance" and i.get("quote")), None)
    if need:
        m = re.search(r"\b(one|two|three|four|five|\d+)\s*(?:\(\d+\)\s*)?(?:similar|comparable|relevant|recent)?\s*(?:projects|contracts|references)\b", need["quote"], re.I)
        n = (W.get(m.group(1).lower()) or (int(m.group(1)) if m.group(1).isdigit() else None)) if m else None
        k = at("past_performance"); body = next((s.get("body") or "" for s in secs if s["key"] == k), "")
        got = len(re.findall(r"^##\s", body, re.M))
        if n and k and body.strip() and got < n: out.append({"id": _id("pp", n, got), "text": f"The solicitation asks for {n} projects and this section has {got}.", "go": {"tab": "work", "section": k}})
    for lab, a, b in notice_conflicts(prop.get("_notice") or ""):
        out.append({"id": _id("notice", lab, a, b), "text": f"The solicitation contradicts itself on the {lab}: \u201c{a}\u201d and \u201c{b}\u201d. Ask the contracting officer in writing before the question deadline, and follow the answer you get.", "go": {"tab": "req"}})
    ok = set((prop.get("acks") or {}).get("checked") or [])
    return [c for c in out if c["id"] not in ok]


# ------------------------------------------------------------------ past performance ranking
TRADE = {"roofing": r"roof(?!top)|membrane|\bTPO\b|\bEPDM\b|coping|flashing", "HVAC and mechanical": r"hvac|rooftop unit|chiller|boiler|air handl|mechanical|ductwork|cooling", "electrical": r"electric|switchgear|lighting|generator|panelboard",
         "plumbing": r"plumb|water heater|piping|sewer", "paving and site work": r"pav(e|ing)|asphalt|parking lot|grading|sidewalk|excavat", "renovation": r"renovat|remodel|alteration|interior|build-?out", "painting": r"paint|coating",
         "concrete": r"concrete|slab|foundation", "windows and doors": r"window|door", "demolition and abatement": r"demoli|abat|asbestos", "fire protection": r"sprinkler|fire (alarm|protection|suppression)", "fencing and gates": r"fenc|gate"}
BLDG = {"occupied building": r"occupied|remain(ed|s)? (open|in (use|operation))|while [^.]{0,40}open|operating", "medical facility": r"clinic|hospital|medical|health", "military site": r"\b(fort|base|joint base|army|navy|air force|marine|barracks)\b", "school or library": r"school|library|universit"}


def rank_pp(pps, opp, text, total=None, today=None):
    """Past performance ordered by similarity, each with plain reasons. Confidential records are ranked but never picked."""
    today = today or date.today(); T = " ".join([opp.get("title") or "", text or ""]); out = []
    lead = {k for k, r in TRADE.items() if re.search(r, opp.get("title") or "", re.I)}; want = lead | {k for k, r in TRADE.items() if len(re.findall(r, T, re.I)) >= 2}
    wb = {k for k, r in BLDG.items() if re.search(r, T, re.I)}; st = (opp.get("pop_state") or opp.get("location") or "").upper()[-2:]
    size = total or opp.get("value") or 0; m = re.search(r"(?:within|in) the (?:last|past) (\w+)\s*(?:\(\d+\)\s*)?years", text or "", re.I)
    yrs = (W.get(m.group(1).lower()) or (int(m.group(1)) if m.group(1).isdigit() else None)) if m else None
    for p in pps or []:
        t = " ".join(str(p.get(k) or "") for k in ("project_name", "scope", "work_performed", "customer")); s = 0; why = []; watch = []
        tr = {k for k, r in TRADE.items() if re.search(r, t, re.I)}; same = [k for k in TRADE if k in tr and k in want]; first = [k for k in same if k in lead]
        if first: s += 45; why.append("Same trade: " + ", ".join(first))
        if [k for k in same if k not in first]: s += 10; why.append("Also covers " + ", ".join(k for k in same if k not in first))
        if not same: watch.append("Different kind of work")
        b = [k for k in BLDG if k in wb and re.search(BLDG[k], t, re.I)]
        if b: s += 8 * len(b); why.append("Similar setting: " + ", ".join(b))
        v = float(p.get("contract_value") or 0)
        if v and size:
            r = v / size
            if .4 <= r <= 2.5: s += 15; why.append("Similar size")
            elif r < .4: watch.append("Much smaller than this job")
        loc = p.get("location") or ""
        if st and re.search(rf"\b{re.escape(st)}\b", loc): s += 10; why.append(f"Same state ({st})")
        e = (p.get("end_date") or "")[:4]
        if e.isdigit():
            age = today.year - int(e)
            if yrs and age > yrs: s -= 25; watch.append(f"Finished more than {yrs} years ago, outside what the solicitation asks for")
            elif yrs: s += 10; why.append(f"Within the last {yrs} years, as the solicitation asks")
            elif age <= 5: s += 5; why.append("Finished in the last 5 years")
        elif yrs: watch.append(f"Add the end date: the solicitation wants work from the last {yrs} years")
        miss = [lab for k, lab in (("outcome", "outcome"), ("reference_name", "reference"), ("work_performed", "work you performed")) if not p.get(k)]
        if miss: watch.append("Record is missing: " + ", ".join(miss))
        if p.get("confidential"): watch.append("Marked confidential. Get permission before using it")
        out.append({"id": p["id"], "score": max(0, s), "fit": "Strong match" if s >= 60 else "Some similarity" if s >= 30 else "Weak match", "why": why, "watch": watch, "confidential": bool(p.get("confidential"))})
    return sorted(out, key=lambda x: (-x["score"], x["id"]))
