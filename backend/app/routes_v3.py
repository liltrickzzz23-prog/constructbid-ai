"""Dec 24 development cycle: proposals, past performance, field reports and projects, notifications.
Every route is scoped to the signed-in company; nothing reads or writes another company's rows."""
import re, uuid, json, hashlib
from datetime import datetime, date
from typing import Optional
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response, HTMLResponse
from pydantic import BaseModel
from app import proposal as PR
from app import propgen as G

router = APIRouter()


def _M():
    import app.main as M
    return M


def _se():
    import app.database as D
    return D.SessionLocal()


def _uid(): return uuid.uuid4().hex[:12]


def _clip(v, n): return str(v or "")[:n]


# ================================================================ past performance
class PPReq(BaseModel):
    project_name: Optional[str] = None; customer: Optional[str] = None; location: Optional[str] = None; contract_number: Optional[str] = None
    contract_value: Optional[float] = None; start_date: Optional[str] = None; end_date: Optional[str] = None; scope: Optional[str] = None
    work_performed: Optional[str] = None; outcome: Optional[str] = None; reference_name: Optional[str] = None; reference_contact: Optional[str] = None
    confidential: Optional[bool] = None

PP_FIELDS = {"project_name": 200, "customer": 200, "location": 200, "contract_number": 80, "start_date": 10, "end_date": 10, "scope": 4000,
             "work_performed": 4000, "outcome": 2000, "reference_name": 200, "reference_contact": 300}


def pp2d(p):
    return {"id": p.id, **{k: getattr(p, k) or "" for k in PP_FIELDS}, "contract_value": p.contract_value, "confidential": bool(p.confidential),
            "updated_at": p.updated_at.isoformat() if p.updated_at else None}


def _pp_apply(p, d):
    for k, n in PP_FIELDS.items():
        v = getattr(d, k)
        if v is None: continue
        v = str(v).strip()[:n]
        if k in ("start_date", "end_date") and v and not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", v): raise HTTPException(400, "Dates look like 2024-05 or 2024-05-31")
        setattr(p, k, v)
    if d.contract_value is not None:
        if d.contract_value < 0: raise HTTPException(400, "Contract value can't be negative")
        p.contract_value = d.contract_value or None
    if d.confidential is not None: p.confidential = bool(d.confidential)
    if not (p.project_name or "").strip(): raise HTTPException(400, "Give the project a name")


@router.get("/api/past-performance")
def pp_list(request: Request):
    u = _M().gu(request); se = _se()
    from app.database import PastPerformance
    try: return [pp2d(p) for p in se.query(PastPerformance).filter(PastPerformance.company_id == u["company_id"]).order_by(PastPerformance.updated_at.desc()).all()]
    finally: se.close()


@router.post("/api/past-performance")
def pp_create(d: PPReq, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import PastPerformance
    try:
        if se.query(PastPerformance).filter(PastPerformance.company_id == u["company_id"]).count() >= 200: raise HTTPException(400, "Up to 200 records")
        p = PastPerformance(id=_uid(), company_id=u["company_id"]); _pp_apply(p, d); se.add(p); se.commit(); return pp2d(p)
    finally: se.close()


@router.put("/api/past-performance/{pid}")
def pp_update(pid: str, d: PPReq, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import PastPerformance
    try:
        p = se.query(PastPerformance).filter(PastPerformance.id == pid, PastPerformance.company_id == u["company_id"]).first()
        if not p: raise HTTPException(404)
        _pp_apply(p, d); p.updated_at = datetime.utcnow(); se.commit(); return pp2d(p)
    finally: se.close()


@router.delete("/api/past-performance/{pid}")
def pp_delete(pid: str, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import PastPerformance
    try:
        p = se.query(PastPerformance).filter(PastPerformance.id == pid, PastPerformance.company_id == u["company_id"]).first()
        if not p: raise HTTPException(404)
        se.delete(p); se.commit(); return {"ok": True}
    finally: se.close()


# ================================================================ proposals
def _opp_ctx(se, o, company_id):
    """The opportunity as the app sees it: record, company profile, recommendation, AI analysis (if any) and review."""
    M = _M()
    from app.database import Company, NoticeAnalysis
    co = se.query(Company).filter(Company.id == company_id).first(); cd = M.c2d(co) if co else {}
    pa = se.query(NoticeAnalysis).filter(NoticeAnalysis.notice_id == o.sam_notice_id).order_by(NoticeAnalysis.created_at.desc()).first() if o.sam_notice_id else None
    pub = pa.data if pa and pa.data else None
    d = M.o2d(o); d["stage"] = M.stage_info(d)
    text = M.notice_texts(se, [o])[o.id] or o.scope or ""      # SAM.gov text (own copy, else the stored notice), or text a contractor pasted or imported
    rec = M.rec_for(d, cd, pub, None, text=text)
    rv = PR.requirement_review(d, cd, rec, pub, text=text)
    rv["req"] = G.requirement_items(d, cd, rec, text, attachments=rv.get("attachments"))
    rv["agency_name"] = PR.agency_name(d.get("agency"))
    return d, cd, rec, rv


def _picks_ctx(se, company_id, picks):
    from app.database import PastPerformance, ContentSnippet
    ids = set((picks or {}).get("past_performance") or []); sids = set((picks or {}).get("snippets") or [])
    pps = [pp2d(p) for p in se.query(PastPerformance).filter(PastPerformance.company_id == company_id).all() if p.id in ids]
    sn = [{"id": s.id, "title": s.title, "category": s.category, "content": s.content} for s in se.query(ContentSnippet).filter(ContentSnippet.company_id == company_id).all() if s.id in sids]
    return {"past_performance": pps, "snippets": sn}


def _price_facts(p):
    lines = (p.get("price_lines") if isinstance(p, dict) else getattr(p, "price_lines", None)) or []
    tot, _ = G.price_total(lines)
    return " ".join(f"{l.get('qty') or ''} {l.get('unit_price') or ''}" for l in lines) + f" {tot}"


def _facts_text(se, company_id):
    """Everything the contractor wrote that can back a claim: library entries and past performance records."""
    from app.database import PastPerformance, ContentSnippet
    t = [s.content or "" for s in se.query(ContentSnippet).filter(ContentSnippet.company_id == company_id).all()]
    t += [" ".join(str(getattr(p, k) or "") for k in list(PP_FIELDS) + ["contract_value"]) for p in se.query(PastPerformance).filter(PastPerformance.company_id == company_id).all()]
    return "\n".join(t)


def prop2d(p, progress=True):
    out = {"id": p.id, "opportunity_id": p.opportunity_id, "title": p.title, "status": p.status, "sections": p.sections or [], "forms": p.forms or [],
           "acks": p.acks or {}, "picks": p.picks or {}, "version": p.version or 1, "submitted_at": p.submitted_at, "submission_method": p.submission_method or "",
           "kind": getattr(p, "kind", "") or "proposal", "answers": getattr(p, "answers", None) or {}, "price_lines": getattr(p, "price_lines", None) or [],
           "signatures": getattr(p, "signatures", None) or [],
           "submission_ref": p.submission_ref or "", "created_at": p.created_at.isoformat() if p.created_at else None,
           "updated_at": p.updated_at.isoformat() if p.updated_at else None}
    if progress: out["progress"] = PR.section_progress(out)
    return out


def _own_prop(se, pid, company_id):
    from app.database import Proposal
    p = se.query(Proposal).filter(Proposal.id == pid, Proposal.company_id == company_id).first()
    if not p: raise HTTPException(404, "Proposal not found")
    return p


def _own_opp(se, oid, company_id):
    from app.database import Opportunity
    o = se.query(Opportunity).filter(Opportunity.id == oid, Opportunity.company_id == company_id).first()
    if not o: raise HTTPException(404, "Opportunity not found")
    return o


@router.get("/api/proposals")
def prop_list(request: Request):
    u = _M().gu(request); se = _se()
    from app.database import Proposal, Opportunity
    try:
        ps = se.query(Proposal).filter(Proposal.company_id == u["company_id"]).order_by(Proposal.updated_at.desc()).all()
        titles = {o.id: (o.title, o.due_date) for o in se.query(Opportunity).filter(Opportunity.company_id == u["company_id"], Opportunity.id.in_([p.opportunity_id for p in ps] or ["-"])).all()}
        out = []
        for p in ps:
            d = prop2d(p); d.pop("sections"); d["opportunity_title"], d["due_date"] = titles.get(p.opportunity_id, ("(opportunity removed)", None)); out.append(d)
        return out
    finally: se.close()


class PropCreate(BaseModel):
    opportunity_id: str


def _company_defaults(se, company_id):
    from app.database import CompanySetting
    cs = se.query(CompanySetting).filter(CompanySetting.company_id == company_id).first()
    return dict((cs.proposal_defaults if cs and cs.proposal_defaults else {}) or {})


COMPANY_Q = {q["id"] for qs in G.QUESTIONS.values() for q in qs if q["scope"] == "company"}


def _save_company_defaults(se, company_id, answers):
    from app.database import CompanySetting
    keep = {k: _clip(v, 2000) for k, v in (answers or {}).items() if k in COMPANY_Q and str(v or "").strip()}
    if not keep: return
    cs = se.query(CompanySetting).filter(CompanySetting.company_id == company_id).first()
    if not cs: cs = CompanySetting(company_id=company_id); se.add(cs)
    cs.proposal_defaults = {**(cs.proposal_defaults or {}), **keep}


@router.post("/api/proposals")
def prop_create(d: PropCreate, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import Proposal
    try:
        o = _own_opp(se, d.opportunity_id, u["company_id"])
        ex = se.query(Proposal).filter(Proposal.company_id == u["company_id"], Proposal.opportunity_id == o.id).first()
        if ex: return {**prop2d(ex), "existing": True}
        od, cd, rec, rv = _opp_ctx(se, o, u["company_id"])
        req = rv["req"]; kind = req["kind"]["kind"]
        word = {"quote": "Quote", "sealed_bid": "Bid"}.get(kind, "Proposal")
        p = Proposal(id=_uid(), company_id=u["company_id"], opportunity_id=o.id, title=f"{word}: {o.title}"[:200], status="draft",
                     sections=G.plan(req, rv), forms=[{"name": i["text"], "have": False, "note": ""} for i in req["items"] if i["cat"] == "forms"],
                     acks={"amendments": [], "attachments_read": False}, picks={"past_performance": [], "snippets": []}, req_hash=PR.requirement_hash(rv), version=1,
                     kind=kind, answers=_company_defaults(se, u["company_id"]), price_lines=[], signatures=[])
        se.add(p); se.commit()
        return prop2d(p)
    finally: se.close()


@router.get("/api/proposals/{pid}")
def prop_get(pid: str, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import PastPerformance, ContentSnippet
    try:
        p = _own_prop(se, pid, u["company_id"]); o = _own_opp(se, p.opportunity_id, u["company_id"])
        od, cd, rec, rv = _opp_ctx(se, o, u["company_id"])
        out = prop2d(p)
        out["requirements"] = rv
        out["requirements_changed"] = bool(p.req_hash) and PR.requirement_hash(rv) != p.req_hash
        facts_t = _facts_text(se, u["company_id"])
        out["review"] = PR.review(out, rv, cd, facts_t)
        lib = {"past_performance": [pp2d(x) for x in se.query(PastPerformance).filter(PastPerformance.company_id == u["company_id"]).all()],
               "snippets": [{"id": s.id, "title": s.title, "category": s.category} for s in se.query(ContentSnippet).filter(ContentSnippet.company_id == u["company_id"]).all()]}
        out["req"] = rv["req"]
        out["guidance"] = {s_["key"]: G.guidance(s_["key"], rv["req"], cd, out["answers"], out["picks"], lib, s_.get("title", "")) for s_ in out["sections"]}
        out["readiness"] = G.readiness({**out, "due_date": o.due_date}, rv["req"], cd, facts_t + " " + _price_facts(out), notice_text=o.description_text or o.scope or "")
        out["ai_available"] = _ai_mode() != "off"
        out["ai_mode"] = _ai_mode()
        out["facts"] = [{"label": a, "value": b, "source": c} for a, b, c in PR.company_facts(cd)]
        out["opportunity"] = {"id": o.id, "title": o.title, "status": o.status, "due_date": o.due_date, "sol_number": o.sam_sol_number, "agency": o.agency}
        out["library"] = {"past_performance": [pp2d(x) for x in se.query(PastPerformance).filter(PastPerformance.company_id == u["company_id"]).order_by(PastPerformance.updated_at.desc()).all()],
                          "snippets": [{"id": s.id, "title": s.title, "category": s.category, "content": s.content} for s in se.query(ContentSnippet).filter(ContentSnippet.company_id == u["company_id"]).all()]}
        return out
    finally: se.close()


class PropSave(BaseModel):
    version: int
    title: Optional[str] = None; sections: Optional[list[dict]] = None; forms: Optional[list[dict]] = None
    acks: Optional[dict] = None; picks: Optional[dict] = None; status: Optional[str] = None; note: Optional[str] = None
    answers: Optional[dict] = None; price_lines: Optional[list[dict]] = None; signatures: Optional[list[str]] = None


def _clean_sections(secs):
    out, keys = [], set()
    for s in secs[:40]:
        key = re.sub(r"[^a-z0-9_]", "", str(s.get("key") or "")[:40]) or "custom_" + _uid()[:6]
        if key in keys: key = key + "_" + _uid()[:4]
        keys.add(key)
        body = str(s.get("body") or "")[:60000]
        sh = s.get("suggested_hash") or ""
        st = "empty" if not body.strip() else ("suggested" if sh and hashlib.sha256(body.encode()).hexdigest()[:16] == sh else "draft")
        if st == "draft" and s.get("status") == "generated" and not s.get("reviewed"): st = "generated"   # AI or suggested text stays unreviewed until marked
        out.append({"key": key, "title": _clip(s.get("title") or "Untitled section", 160), "origin": s.get("origin") if s.get("origin") in ("solicitation", "standard", "custom") else "custom",
                    "required": bool(s.get("required")), "why": _clip(s.get("why"), 600), "body": body, "status": st, "included": s.get("included", True) is not False,
                    "suggested_hash": sh[:16], "reviewed": bool(s.get("reviewed")) and bool(body.strip()), "gen_source": _clip(s.get("gen_source"), 20),
                    **({"parent": _clip(s.get("parent"), 40)} if s.get("parent") else {})})
    return out


@router.put("/api/proposals/{pid}")
def prop_save(pid: str, d: PropSave, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import ProposalVersion
    try:
        p = _own_prop(se, pid, u["company_id"])
        if d.version != (p.version or 1): raise HTTPException(409, "This proposal was changed in another window. Reload to see the latest version; your text is still in this window.")
        changed = False
        if d.sections is not None:
            new = _clean_sections(d.sections)
            if new != (p.sections or []):
                se.add(ProposalVersion(id=_uid(), proposal_id=p.id, company_id=p.company_id, version=p.version or 1, sections=p.sections or [], note=_clip(d.note, 120)))
                p.sections = new; changed = True
        if d.title is not None: p.title = _clip(d.title, 200) or p.title
        if d.forms is not None: p.forms = [{"name": _clip(f.get("name"), 200), "have": bool(f.get("have")), "note": _clip(f.get("note"), 300)} for f in d.forms[:40] if f.get("name")]
        if d.acks is not None: p.acks = {"amendments": [_clip(a, 6) for a in (d.acks.get("amendments") or [])][:40], "attachments_read": bool(d.acks.get("attachments_read"))}
        if d.picks is not None: p.picks = {"past_performance": [_clip(a, 20) for a in (d.picks.get("past_performance") or [])][:20], "snippets": [_clip(a, 20) for a in (d.picks.get("snippets") or [])][:40]}
        if d.answers is not None:
            p.answers = {re.sub(r"[^a-z0-9_]", "", str(k))[:40]: _clip(v, 6000) for k, v in list(d.answers.items())[:80] if str(k).strip()}
            _save_company_defaults(se, u["company_id"], p.answers)
        if d.price_lines is not None:
            pl = []
            for l in d.price_lines[:100]:
                try: q = float(l.get("qty") or 0) if str(l.get("qty") or "").strip() else None; up = float(str(l.get("unit_price") or "").replace(",", "").replace("$", "")) if str(l.get("unit_price") or "").strip() else None
                except ValueError: raise HTTPException(400, "Quantities and prices must be numbers")
                if (q is not None and q < 0) or (up is not None and up < 0): raise HTTPException(400, "Quantities and prices can't be negative")
                if not any([str(l.get("description") or "").strip(), q, up]): continue
                pl.append({"clin": _clip(l.get("clin"), 20), "description": _clip(l.get("description"), 400), "qty": q, "unit": _clip(l.get("unit"), 20), "unit_price": up})
            p.price_lines = pl
        if d.signatures is not None: p.signatures = [_clip(x, 60) for x in d.signatures[:40]]
        if d.status is not None:
            if d.status not in ("draft", "ready"): raise HTTPException(400, "Use Record submission to mark it submitted")
            if d.status == "ready":
                o = _own_opp(se, p.opportunity_id, u["company_id"]); od, cd, rec, rv = _opp_ctx(se, o, u["company_id"])
                cur = prop2d(p, False)
                if d.sections is not None: cur["sections"] = p.sections
                rd = G.readiness({**cur, "due_date": o.due_date}, rv["req"], cd, _facts_text(se, u["company_id"]) + " " + _price_facts(cur), notice_text=o.description_text or o.scope or "")
                if not rd["ready"]: raise HTTPException(409, f"Not ready: {rd['blocking']} item(s) on the readiness list still need you.")
            p.status = d.status
        p.version = (p.version or 1) + 1; p.updated_at = datetime.utcnow()
        old = se.query(ProposalVersion).filter(ProposalVersion.proposal_id == p.id).order_by(ProposalVersion.created_at.desc()).offset(50).all()
        for v in old: se.delete(v)
        se.commit()
        return {"ok": True, "version": p.version, "versioned": changed, "progress": PR.section_progress(prop2d(p, False))}
    finally: se.close()


def _ai_mode():
    """off (default), simulated (staging demonstrations and tests: a fixed response, no network) or live (only when
    PROPOSAL_AI=on and an API key exists; every call goes through the existing monthly budget reservation)."""
    import os
    if os.environ.get("PROPOSAL_AI_SIMULATE") == "1": return "simulated"
    if os.environ.get("PROPOSAL_AI") == "on" and os.environ.get("ANTHROPIC_API_KEY"): return "live"
    return "off"


def simulated_ai(section_title, deterministic_text, cd):
    """A fixed stand-in for an AI response, used only when PROPOSAL_AI_SIMULATE=1. It deliberately contains the kinds
    of claims a model can invent, so the checks can be seen working without a paid call."""
    name = cd.get("name") or "Our company"
    return (deterministic_text + "\n\n" + f"{name} is a certified HUBZone small business with 25 years of experience. "
            "We have successfully completed more than 40 similar projects for the Department of Defense. "
            "Our safety record is perfect, with an EMR of 0.68 and zero lost-time incidents. "
            "We guarantee completion within 45 days and provide a 20-year warranty on all work.")


class DraftReq(BaseModel):
    key: str; title: Optional[str] = None; mode: Optional[str] = "draft"; text: Optional[str] = None
    answers: Optional[dict] = None; use_ai: Optional[bool] = False


def improve_text(text):
    """Deterministic clean-up of the contractor's own wording: abbreviations, capitals, sentence endings, list marks.
    Markers and facts are kept exactly."""
    out = []
    for raw in (text or "").split("\n"):
        line = raw.rstrip()
        if not line.strip() or G.MARK.fullmatch(line.strip()): out.append(line); continue
        mb = re.match(r"^(\s*)([-*\u2022]|\d+[.)])\s+(.*)", line)
        lead, mark, body = (mb.group(1), mb.group(2), mb.group(3)) if mb else ("", "", line.strip())
        keep = {}
        def hold(m): keep[f"\x00{len(keep)}\x00"] = m.group(0); return f"\x00{len(keep) - 1}\x00"
        body = G.MARK.sub(hold, body)
        for pat, rep in G.ABBR: body = re.sub(pat, rep, body, flags=re.I)
        body = re.sub(r"\s+", " ", body).strip()
        if body and body[0].islower(): body = body[0].upper() + body[1:]
        if body and not body.endswith((".", ":", "?", "!", "\x00")) and len(body.split()) > 3: body += "."
        for k, v in keep.items(): body = body.replace(k, v)
        out.append(f"{lead}{'- ' if mark in ('-', '*', chr(8226)) else (mark + ' ' if mark else '')}{body}")
    return "\n".join(out)


def ai_prompt(sec_title, base_text, cd, answers, req):
    """What a live AI call may see: profile fields, the contractor's typed answers, the solicitation's requirement
    quotes and the deterministic draft. Never Library content, past performance records or uploaded documents."""
    reqs = "\n".join(f"- [{i['cat_label']}] {i['text']} {('Notice: ' + i['quote'][:240]) if i['quote'] else ''}" for i in req["items"][:40])
    ans = "\n".join(f"- {k}: {str(v)[:600]}" for k, v in (answers or {}).items() if str(v or "").strip())
    return f"""Rewrite the draft proposal section "{sec_title}" into clear, professional proposal prose for a federal construction offer.
RULES:
1. Use ONLY facts in COMPANY, ANSWERS, REQUIREMENTS and DRAFT. Do not add certifications, licenses, past projects, references, years, employee counts,
   safety statistics, equipment ownership, bonding or insurance claims, schedules, materials, prices, capabilities or commitments that are not there.
2. Keep every [[ADD: ...]] and [[CONFIRM: ...]] marker exactly as written.
3. No preamble. Output only the section text. Use "- " for bullet lists.
COMPANY: name {cd.get('name','')}; services {', '.join(cd.get('services') or [])}; area {', '.join(cd.get('regions') or [])};
certifications {', '.join(cd.get('certifications') or []) or 'none listed (claim none)'}; bonding capacity {cd.get('bonding_capacity') or 'not listed'}
ANSWERS:
{ans or '(none)'}
REQUIREMENTS:
{reqs}
DRAFT:
{base_text}"""


@router.post("/api/proposals/{pid}/suggest")
async def prop_suggest(pid: str, d: DraftReq, request: Request):
    """Working text for one section. Returned, never saved: the contractor decides whether and where to use it.
    mode: draft (from answers, profile, selected records and the solicitation) or improve (clean up the given text).
    use_ai: only when AI is available; the result is checked for unsupported claims either way."""
    u = _M().gu(request); se = _se()
    try:
        p = _own_prop(se, pid, u["company_id"]); o = _own_opp(se, p.opportunity_id, u["company_id"])
        od, cd, rec, rv = _opp_ctx(se, o, u["company_id"])
        sec = next((x for x in p.sections or [] if x.get("key") == d.key), {"key": d.key, "title": d.title or d.key})
        answers = {**(p.answers or {}), **{k: _clip(v, 6000) for k, v in (d.answers or {}).items()}}
        picks = _picks_ctx(se, u["company_id"], p.picks)
        if d.mode == "improve":
            txt, sources = improve_text(d.text or sec.get("body") or ""), ["your own text, cleaned up (abbreviations, capitals, sentence endings)"]
        else:
            txt, sources = G.draft(sec["key"], sec.get("title") or "", rv["req"], cd, answers, picks, rv, p.price_lines or [], rv.get("agency_name", ""))
        source = "deterministic"; note = "Built from your answers, your company profile, the records you selected and the solicitation. Nothing was added that you didn't provide."
        mode = _ai_mode()
        if d.use_ai and mode == "off":
            note = "AI help isn't available here, so this was built without AI from your answers and records. " + note
        elif d.use_ai and mode == "simulated":
            txt = simulated_ai(sec.get("title") or "", txt, cd); source = "simulated_ai"
            note = "SIMULATED AI response for testing (no AI service was called). Unsupported claims are marked [[CONFIRM]] and must be checked."
        elif d.use_ai and mode == "live":
            from app import intel as INTEL
            try:
                txt2, _, _ = await INTEL.call_claude(ai_prompt(sec.get("title") or "", txt, cd, answers, rv["req"]), INTEL.PRIVATE_MODEL, 1500, company_id=u["company_id"], kind="proposal")
                if txt2.strip(): txt = txt2.strip(); source = "ai"
                note = "AI-assisted wording. Every unsupported claim is marked [[CONFIRM]]; read it all before using it."
            except Exception as e:
                note = f"AI help failed ({type(e).__name__}); this was built without AI from your answers and records."
        flags = G.claim_check(txt, cd, _facts_text(se, u["company_id"]) + " " + _price_facts(p), answers, p.acks or {}, o.description_text or o.scope or "")
        marked = G.mark_unsupported(txt, flags) if source != "deterministic" else txt
        return {"text": marked, "raw": txt, "flags": flags, "source": source, "sources": sources, "note": note,
                "suggested_hash": hashlib.sha256(marked.encode()).hexdigest()[:16]}
    finally: se.close()


class SecCheck(BaseModel):
    text: str


@router.post("/api/proposals/{pid}/check")
def prop_check(pid: str, d: SecCheck, request: Request):
    """Claims in one section's text and whether what the contractor entered supports them."""
    u = _M().gu(request); se = _se()
    try:
        p = _own_prop(se, pid, u["company_id"]); o = _own_opp(se, p.opportunity_id, u["company_id"])
        od, cd, rec, rv = _opp_ctx(se, o, u["company_id"])
        flags = G.claim_check(d.text[:60000], cd, _facts_text(se, u["company_id"]) + " " + _price_facts(p), p.answers or {}, p.acks or {}, o.description_text or o.scope or "")
        return {"flags": flags, "markers": len(G.MARK.findall(d.text or ""))}
    finally: se.close()


class InsertReq(BaseModel):
    kind: str; id: str


@router.post("/api/proposals/{pid}/insert")
def prop_insert(pid: str, d: InsertReq, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import PastPerformance, ContentSnippet
    try:
        _own_prop(se, pid, u["company_id"])
        if d.kind == "past_performance":
            x = se.query(PastPerformance).filter(PastPerformance.id == d.id, PastPerformance.company_id == u["company_id"]).first()
            if not x: raise HTTPException(404)
            return {"text": PR.pp_block(pp2d(x)), "confidential": bool(x.confidential)}
        if d.kind == "snippet":
            x = se.query(ContentSnippet).filter(ContentSnippet.id == d.id, ContentSnippet.company_id == u["company_id"]).first()
            if not x: raise HTTPException(404)
            return {"text": f"{x.title}\n{x.content}", "confidential": False}
        raise HTTPException(400, "Unknown item")
    finally: se.close()


@router.get("/api/proposals/{pid}/versions")
def prop_versions(pid: str, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import ProposalVersion
    try:
        _own_prop(se, pid, u["company_id"])
        vs = se.query(ProposalVersion).filter(ProposalVersion.proposal_id == pid, ProposalVersion.company_id == u["company_id"]).order_by(ProposalVersion.created_at.desc()).limit(50).all()
        return [{"id": v.id, "version": v.version, "saved_at": v.created_at.isoformat() if v.created_at else None, "note": v.note,
                 "words": sum(len((s.get("body") or "").split()) for s in v.sections or [])} for v in vs]
    finally: se.close()


class RestoreReq(BaseModel):
    version_id: str; version: int


@router.post("/api/proposals/{pid}/restore")
def prop_restore(pid: str, d: RestoreReq, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import ProposalVersion
    try:
        p = _own_prop(se, pid, u["company_id"])
        if d.version != (p.version or 1): raise HTTPException(409, "Reload first: this proposal changed in another window.")
        v = se.query(ProposalVersion).filter(ProposalVersion.id == d.version_id, ProposalVersion.proposal_id == pid, ProposalVersion.company_id == u["company_id"]).first()
        if not v: raise HTTPException(404)
        se.add(ProposalVersion(id=_uid(), proposal_id=p.id, company_id=p.company_id, version=p.version or 1, sections=p.sections or [], note="Before restoring an earlier version"))
        p.sections = v.sections; p.version = (p.version or 1) + 1; p.updated_at = datetime.utcnow(); se.commit()
        return {"ok": True, "version": p.version}
    finally: se.close()


class SubmitReq(BaseModel):
    submitted_at: str; method: Optional[str] = ""; ref: Optional[str] = ""


@router.post("/api/proposals/{pid}/submitted")
def prop_submitted(pid: str, d: SubmitReq, request: Request):
    """Records that the contractor submitted the offer themselves. ConstructBid never submits or signs anything."""
    u = _M().gu(request); se = _se()
    try:
        p = _own_prop(se, pid, u["company_id"]); o = _own_opp(se, p.opportunity_id, u["company_id"])
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d.submitted_at or ""): raise HTTPException(400, "Enter the date you submitted it")
        if d.submitted_at > date.today().isoformat(): raise HTTPException(400, "The submission date can't be in the future")
        p.status = "submitted"; p.submitted_at = d.submitted_at; p.submission_method = _clip(d.method, 120); p.submission_ref = _clip(d.ref, 240); p.updated_at = datetime.utcnow()
        o.status = "submitted"; o.submitted_at = d.submitted_at
        if d.ref and not o.submission_ref: o.submission_ref = _clip(d.ref, 240)
        se.commit()
        return {"ok": True, "status": "submitted", "opportunity_status": o.status}
    finally: se.close()


@router.delete("/api/proposals/{pid}")
def prop_delete(pid: str, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import ProposalVersion
    try:
        p = _own_prop(se, pid, u["company_id"])
        se.query(ProposalVersion).filter(ProposalVersion.proposal_id == pid).delete(); se.delete(p); se.commit(); return {"ok": True}
    finally: se.close()


def _export_ctx(se, pid, company_id):
    p = _own_prop(se, pid, company_id); o = _own_opp(se, p.opportunity_id, company_id)
    od, cd, rec, rv = _opp_ctx(se, o, company_id)
    pd = prop2d(p, False)
    rd = G.readiness({**pd, "due_date": o.due_date}, rv["req"], cd, _facts_text(se, company_id) + " " + _price_facts(pd), notice_text=o.description_text or o.scope or "")
    return pd, rv, cd, rd


def _fname(t, ext, final=False):
    base = re.sub(r"[^A-Za-z0-9 ._-]+", "", t or "proposal").strip()[:80] or "proposal"
    return f"{base}{'' if final else ' - WORKING DRAFT'}.{ext}"


@router.get("/api/proposals/{pid}/export.docx")
def prop_docx(pid: str, request: Request, final: int = 0):
    """Working draft by default. final=1 only when the readiness list is clear and no marker remains."""
    u = _M().gu(request); se = _se()
    try:
        p, rv, cd, rd = _export_ctx(se, pid, u["company_id"])
        if final and PR.doc_state(p, rd) != "final":
            raise HTTPException(409, f"Not ready for a final export: {rd['blocking']} item(s) on the readiness list still need you. Download the working draft instead.")
        return Response(PR.to_docx(p, rv, cd, final=bool(final), readiness=rd), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        headers={"Content-Disposition": f'attachment; filename="{_fname(p["title"], "docx", bool(final))}"'})
    finally: se.close()


@router.get("/api/proposals/{pid}/print")
def prop_print(pid: str, request: Request, final: int = 0):
    u = _M().gu(request); se = _se()
    try:
        p, rv, cd, rd = _export_ctx(se, pid, u["company_id"])
        if final and PR.doc_state(p, rd) != "final": raise HTTPException(409, "Not ready for a final export.")
        return HTMLResponse(PR.to_print_html(p, rv, cd, final=bool(final), readiness=rd), headers={"Cache-Control": "no-store"})
    finally: se.close()


@router.get("/api/opportunities/{oid}/requirements")
def opp_requirements(oid: str, request: Request):
    u = _M().gu(request); se = _se()
    try:
        o = _own_opp(se, oid, u["company_id"]); od, cd, rec, rv = _opp_ctx(se, o, u["company_id"]); return rv
    finally: se.close()
