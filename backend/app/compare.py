"""Each thing the solicitation requires, next to the contractor's own sentences about it. Rules can't tell whether two differently worded sentences disagree
(they caught 6 of 33 in the sixth test set), so a person compares them, and the app does the finding. A tick covers the exact words shown: change either side and it opens again."""
import re, math, hashlib
from app.against import sents, nouns, _cut
MUST = re.compile(r"\b(?:shall|must|is required|are required|will remain|remain(?:s)? (?:occupied|open|in)|not (?:to )?exceed|limited to|no later than|period of performance|working hours|hours of work|may not|only)\b", re.I)
ADMIN = re.compile(r"\b(?:request for (?:proposals|quot)|award will be made|will not be (?:accepted|considered)|naics|size standard|sam\.gov|far \d|clause|offerors? (?:shall|must|may) (?:submit|complete|sign|provide|include|acknowledge|email)|proposals? (?:shall|must) (?:be (?:submitted|sent|emailed)|use)|questions? (?:shall|must)|font|margins?|pages?\b|sf[- ]?\d+|synopsis|set[- ]aside|bid (?:guarantee|bond))\b", re.I)
def rows(prop, notice, most=40):
    from app.crosscheck import sentences, _norm
    nn = _norm(notice); R = []
    for s in sents(notice):
        if MUST.search(s) and not ADMIN.search(s) and len(s) > 25 and nouns(s): R.append(s)
    skip = re.compile(r"\b(?:submits this offer|sincerely|please direct|scope of work:|subject:|registration: uei|we replaced|we renovated|we completed)\b", re.I)
    T = [(x["title"], x["key"], s) for x in prop.get("sections") or [] if x.get("included", True) and x["key"] not in ("compliance", "acknowledgments", "documents", "past_performance") for s in sentences(x.get("body"), nn) if not skip.search(s) and len(s.split()) > 2 and not s.endswith(":") and re.search(r"[a-z]{3}", s) and not re.fullmatch(r"[A-Z][a-z]+ \d{1,2}, \d{4}|[A-Z][\w.]+(?: [A-Z][\w.]+){1,2},? (?:President|Owner|CEO|Vice President)|UEI [^.]*|[^.]*\(fictional\)", s)]
    for l in prop.get("price_lines") or []: T.append(("Price lines", "pricing", f"{l.get('clin') or ''} {l.get('description') or ''}, {l.get('qty') or ''} {l.get('unit') or ''}".strip()))
    N = [nouns(s) | _about(s) for *_, s in T]; W_ = [nouns(r) | _about(r) for r in R]; df = {}
    for n in N:
        for w in n: df[w] = df.get(w, 0) + 1
    best = {i: [] for i in range(len(R[:most]))}; loose = []
    for i, n in enumerate(N):                                                              # every sentence goes beside the one or two requirements it is most about
        sc = sorted(((sum(1 / math.sqrt(df[x]) for x in n & w), j) for j, w in enumerate(W_[:most]) if n & w), reverse=True)[:2]
        if not sc: loose.append(T[i])
        for v, j in sc:
            if v >= sc[0][0] * .75: best[j].append((v, i))
    out = []
    for j, r in enumerate(R[:most]):
        hit = [T[i] for v, i in sorted(best[j], key=lambda z: (-z[0], z[1]))][:14]
        i = "cmp_" + hashlib.sha256("|".join([r] + sorted(s for *_, s in hit)).encode()).hexdigest()[:10]
        out.append({"id": i, "must": _cut(r, 400), "yours": [{"where": t, "section": k, "text": _cut(s, 240)} for t, k, s in hit]})
    if loose and out: out.append({"id": "cmp_" + hashlib.sha256("|".join(sorted(s for *_, s in loose)).encode()).hexdigest()[:10], "must": "", "yours": [{"where": t, "section": k, "text": _cut(s, 240)} for t, k, s in loose[:60]]})
    return out


# ideas that are said many ways: a clock time is about working hours, a month count about the period of performance
IDEA = {"@hours": r"\b\d{1,2}(?::\d\d)?\s?[ap]\.?m\b|\bworking hours\b|\bnights?\b|\bweekends?\b|\bsaturdays?\b|\bsundays?\b|\bevenings?\b", "@length": r"\bperiod of performance\b|\bnotice to proceed\b|\b\w+ (?:weeks|months)\b|\bcalendar days\b", "@outage": r"\boutages?\b|\bshut ?downs?\b|\bpower to\b|\binterrupt\w*", "@price": r"\blump[- ]sum\b|\bfirm[- ]fixed\b|\bbill(?:ed)?\b|\bcharged?\b|\bsurcharge\b|\bprice\b", "@valid": r"\b(?:valid|acceptance period|expires?|good for)\b", "@warranty": r"\bwarrant\w+|\bguarantee on\b|\bcoverage\b",
        "@occupied": r"\boccupied\b|\bremain (?:open|in)\b|\bopen\b|\bclosed\b|\boccupants?\b|\bterm\b|\bbreak\b|\bsemester\b", "@access": r"\bescort\w*|\bclearance\b|\bbadges?\b|\bsign in\b|\baccess\b", "@phase": r"\bphase[sd]?\b|\bhal(?:f|ves)\b", "@hazard": r"\basbestos\b|\babat\w+|\blead paint\b|\bmastic\b|\bhazard\w*"}
def _about(t): return {k for k, p in IDEA.items() if re.search(p, t or "", re.I)}
