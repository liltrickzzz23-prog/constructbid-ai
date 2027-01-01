"""Dec 24 development cycle: proposals, past performance, field reports and projects, notifications.
Every route is scoped to the signed-in company; nothing reads or writes another company's rows."""
from types import SimpleNamespace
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
    from app import sources as SRC
    SRC.requirement_sources(rv["req"], d); rv["origin"] = SRC.origin(d.get("source"))
    rv["agency_name"] = PR.agency_name(d.get("agency"))
    # a school or city asks for no UEI; only a federal buyer, or a notice that mentions SAM.gov, does
    rv["_federal"] = d.get("source") == "sam.gov" or bool(re.search(r"\bFAR \d|\bUEI\b|SAM\.gov|\bCAGE\b|\bSF[\s-]?(?:1442|1449|24|30|33|18)\b", text + " " + (d.get("set_aside") or ""))) or bool(re.search(r"department of (?:the )?(?:army|navy|air force|defense|veterans|energy|interior|agriculture|homeland)|veterans affairs|army corps|\bNASA\b|\bGSA\b|\bUSACE\b|air force|\bnavy\b|U\.?S\.? ", d.get("agency") or "", re.I))
    rv["_elig_in"] = {"set_aside": d.get("set_aside"), "naics": d.get("naics"), "text": text, "cd": cd, "federal": rv["_federal"]}
    from app import revisions as RV
    rv["_snap"] = RV.snapshot(d, text, rv["req"], rv.get("sections_required"))
    from app import routes_attach as RA
    have = {i["id"] for i in rv["req"]["items"]}                       # an attached amendment must be acknowledged too; the notice text may never mention it
    for n, kind, name in RA.attached_amendments(se, company_id, o.id):
        if f"amend_{n:04d}" in have: continue
        rv["req"]["items"].append({"id": f"amend_{n:04d}", "cat": "amendments", "cat_label": G.CAT_LABEL["amendments"], "text": f"{kind} {n:04d} must be acknowledged with your offer.", "level": "required", "level_label": G.LEVELS["required"], "quote": f"Your attached file \u201c{name}\u201d", "source": "attachment", "src": {"k": "text", "label": "Your file"}})
        for c in rv["req"].get("categories") or []:
            if c["cat"] == "amendments": c["n"] += 1
    return d, cd, rec, rv


def _elig(se, rv, acks, company_id):
    """Eligibility for one proposal: the requirement, what is known, and what the contractor confirmed for this offer."""
    from app import eligibility as EL
    a = rv.get("_elig_in") or {}; return EL.items(a.get("set_aside"), a.get("naics"), a.get("text"), a.get("cd") or {}, _doc_meta(se, company_id), (acks or {}).get("eligibility") or {}, date.fromisoformat(_M().BUCKETS.today_et()), a.get("federal", True))


def _picks_ctx(se, company_id, picks):
    from app.database import PastPerformance, ContentSnippet
    ids = set((picks or {}).get("past_performance") or []); sids = set((picks or {}).get("snippets") or [])
    pps = [pp2d(p) for p in se.query(PastPerformance).filter(PastPerformance.company_id == company_id).all() if p.id in ids]
    sn = [{"id": s.id, "title": s.title, "category": s.category, "content": s.content} for s in se.query(ContentSnippet).filter(ContentSnippet.company_id == company_id).all() if s.id in sids]
    return {"past_performance": pps, "snippets": sn}


def _price_sheets(se, p, company_id):
    """Price lines found in Excel files attached to this opportunity (attachments prototype)."""
    from app import attach as AT
    from app.database import OppDocument
    if not AT.on(): return []
    return [{"id": i, "name": n, "lines": d["price_lines"]} for i, n, d in se.query(OppDocument.id, OppDocument.name, OppDocument.detail).filter(OppDocument.company_id == company_id, OppDocument.opportunity_id == p.opportunity_id) if (d or {}).get("price_lines")]


def _price_facts(p):
    lines = (p.get("price_lines") if isinstance(p, dict) else getattr(p, "price_lines", None)) or []
    tot, _ = G.price_total(lines)
    return " ".join(f"{l.get('qty') or ''} {l.get('unit_price') or ''}" for l in lines) + f" {tot}"


def _doc_meta(se, company_id):
    """This company's Library files, without their contents."""
    from app.database import Document
    from sqlalchemy import func
    return {i: {"name": n or "Untitled", "file_type": t or "", "size": round((z or 0) * .74), "category": c or "other", "expires_on": e or ""}
            for i, n, t, z, c, e in se.query(Document.id, Document.name, Document.file_type, func.length(Document.file_data), Document.category, Document.expires_on).filter(Document.company_id == company_id).all() if (z or 0) > 0}


def _tracked(se, p, o, rv):
    """Open solicitation changes for this proposal. A draft from before change tracking starts being tracked now; if the
    notice has newer versions than the draft, it says so instead of guessing what changed."""
    from app import revisions as RV
    if p.status == "submitted" and not p.baseline: return []
    if not p.baseline or "_src" not in p.baseline:            # none yet, or one written before the source text was kept with it
        p.baseline = rv["_snap"]; since = p.created_at.isoformat()[:10] if p.created_at else ""
        later = [v for v in o.versions or [] if isinstance(v, dict) and (v.get("sam_posted_date") or "")[:10] > since]
        if later: p.baseline = {**rv["_snap"], "_before_tracking": {"aspect": "attachments", "text": f"The version from when this draft was started ({since})", "sig": "before"}}
        se.commit()
    elif (p.baseline.get("_src") or {}).get("v") != RV.RULES:
        nb = RV.reread(p.baseline, rv["_snap"])
        if nb is not p.baseline: p.baseline = nb; se.commit()
    now = dict(rv["_snap"])
    if "_before_tracking" in (p.baseline or {}): now["_before_tracking"] = {"aspect": "attachments", "text": "The notice was updated after this draft was started. ConstructBid wasn't tracking changes yet, so compare the current notice with your draft once.", "sig": "after"}
    rv["_now"] = now
    return RV.open_changes(p, now)


def _readiness(se, pd, req, cd, o, company_id, changes=None, elig=None):
    from app import routes_attach as RA
    cf, unread = RA.open_conflicts(se, company_id, o.id)
    pd = {**pd, "due_date": o.due_date, "_sam": o.source == "sam.gov", "_docs": _doc_meta(se, company_id), "_changes": changes or [], "_doc_conflicts": cf, "_doc_unread": unread, "_elig": elig, "_sol": o.sam_sol_number or "", "_pps": _picks_ctx(se, company_id, pd.get("picks"))["past_performance"], "_sheets": _price_sheets(se, SimpleNamespace(opportunity_id=o.id), company_id), "_controls": RA.controls(se, company_id, o.id)}
    return G.readiness(pd, req, cd, _facts_text(se, company_id) + " " + _price_facts(pd), notice_text=o.description_text or o.scope or "")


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
           "signatures": getattr(p, "signatures", None) or [], "package": getattr(p, "package", None) or {},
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
            d = prop2d(p); d["price_total"] = G.price_total(p.price_lines or [])[0] or None; d.pop("sections"); d["opportunity_title"], d["due_date"] = titles.get(p.opportunity_id, ("(opportunity removed)", None)); out.append(d)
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
    ids = {k: re.sub(r"[^A-Z0-9]", "", str((answers or {}).get(k) or "").upper()) for k in ("uei", "cage")}
    from app.database import Company
    co = se.query(Company).filter(Company.id == company_id).first()
    if co and len(ids["uei"]) == 12 and ids["uei"] != (co.uei or ""): co.uei = ids["uei"]
    if co and len(ids["cage"]) == 5 and ids["cage"] != (co.cage_code or ""): co.cage_code = ids["cage"]
    keep = {k: v for k, v in keep.items() if k not in ("uei", "cage")}                # kept once, on the company profile
    if not keep: return
    cs = se.query(CompanySetting).filter(CompanySetting.company_id == company_id).first()
    if not cs: cs = CompanySetting(company_id=company_id); se.add(cs)
    cs.proposal_defaults = {**(cs.proposal_defaults or {}), **keep}


REUSE_Q = {"pm", "reporting", "changes", "pm_name", "super_name", "quals", "qc_who", "qc_points", "safety_lead", "safety_docs", "hazards", "protection", "equipment", "self_perform", "sub_coord"}


def _prior_answers(se, p, company_id):
    """What this company wrote for the same question in its latest other proposal, offered for reuse. Never filled in for them,
    and never anything about price, schedule, attendance or where a commitment stands."""
    from app.database import Proposal
    out = {}
    for x in se.query(Proposal).filter(Proposal.company_id == company_id, Proposal.id != p.id).order_by(Proposal.updated_at.desc()).limit(12).all():
        for k, v in (x.answers or {}).items():
            if k in REUSE_Q and k not in out and str(v or "").strip(): out[k] = {"value": str(v)[:4000], "from": re.sub(r"^(Quote|Bid|Proposal):\s*", "", x.title or "")[:90], "date": str(x.updated_at)[:10]}
    return out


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
        p = Proposal(id="p" + hashlib.sha256(f"{u['company_id']}|{o.id}".encode()).hexdigest()[:15], company_id=u["company_id"], opportunity_id=o.id, title=f"{word}: {o.title}"[:200], status="draft",
                     sections=G.plan(req, rv), forms=[{"name": i["text"], "have": False, "note": ""} for i in req["items"] if i["cat"] == "forms"],
                     acks={"amendments": [], "attachments_read": False}, picks={"past_performance": [], "snippets": []}, req_hash=PR.requirement_hash(rv), baseline=rv["_snap"], changes=[], submissions=[], version=1,
                     kind=kind, answers=_company_defaults(se, u["company_id"]), price_lines=[], signatures=[])
        se.add(p)
        try: se.commit()
        except Exception as e:                                  # the same request arrived twice at once: one proposal, not two
            from sqlalchemy.exc import IntegrityError
            if not isinstance(e, IntegrityError): raise
            se.rollback(); ex = se.query(Proposal).filter(Proposal.company_id == u["company_id"], Proposal.opportunity_id == d.opportunity_id).first()
            if ex: return {**prop2d(ex), "existing": True}
            raise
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
        out["answers"] = {**({"uei": cd["uei"]} if cd.get("uei") else {}), **({"cage": cd["cage_code"]} if cd.get("cage_code") else {}), **{k: v for k, v in out["answers"].items() if not (k in ("uei", "cage") and cd.get("uei" if k == "uei" else "cage_code"))}}
        out["open_changes"] = _tracked(se, p, o, rv); out["change_history"] = list(reversed(p.changes or [])); out["submissions"] = p.submissions or []
        out["requirements_changed"] = bool(out["open_changes"])
        facts_t = _facts_text(se, u["company_id"])
        out["review"] = PR.review(out, rv, cd, facts_t)
        lib = {"past_performance": [pp2d(x) for x in se.query(PastPerformance).filter(PastPerformance.company_id == u["company_id"]).all()],
               "snippets": [{"id": s.id, "title": s.title, "category": s.category} for s in se.query(ContentSnippet).filter(ContentSnippet.company_id == u["company_id"]).all()]}
        out["req"] = rv["req"]
        out["guidance"] = {s_["key"]: G.guidance(s_["key"], rv["req"], cd, out["answers"], _picks_ctx(se, u["company_id"], p.picks), lib, s_.get("title", ""), out["sections"]) for s_ in out["sections"]}
        from app import inputs as IN
        from app.database import CompanySetting
        cs_ = se.query(CompanySetting).filter(CompanySetting.company_id == u["company_id"]).first()
        IN.place(out["guidance"], out["sections"], rv["req"], out["answers"], {**((cs_.proposal_defaults if cs_ else None) or {}), **({"uei": 1} if cd.get("uei") else {}), **({"cage": 1} if cd.get("cage_code") else {})}); out["boxes"] = IN.counts(out["guidance"], out["sections"], out["answers"])
        out["targets"] = {i["id"]: t for i in rv["req"]["items"] for t in [G.target(i, out["sections"])] if t}
        out["price_sheets"] = _price_sheets(se, p, u["company_id"])
        out["prior"] = _prior_answers(se, p, u["company_id"])
        out["standing"] = {"status": G.STANDING, "staffstatus": G.STAFF_STANDING}
        out["eligibility"] = _elig(se, rv, p.acks, u["company_id"]); rv.pop("_elig_in", None)
        out["readiness"] = _readiness(se, out, rv["req"], cd, o, u["company_id"], out["open_changes"], out["eligibility"])
        from app import package as PK, docfmt as DF, consistency as CK
        dm = _doc_meta(se, u["company_id"]); rs = PK.rows({**out, "_changes": out["open_changes"]}, rv["req"], dm); sp = DF.spec(rv["req"])
        out["pack"] = {"rows": rs, "stages": PK.stages(out, out["readiness"], rs, out["eligibility"]), "docs": PK.doc_choice(out), "library": [{"id": k, **v} for k, v in dm.items()],
                       "warnings": _pack_warnings(se, out, rs, u["company_id"]) + (out["readiness"].get("carried") or []), "statuses": {k: v[0] for k, v in PK.STATUS.items()}}
        out["format"] = {"text": DF.describe(sp), "spec": {k: sp[k] for k in ("font", "size", "margin", "table_size", "header_size", "source", "stated", "limit")}, "estimate": DF.estimate(out, sp, len(rs))}
        tot = G.price_total(out["price_lines"])[0] or None
        out["pp_rank"] = CK.rank_pp(lib["past_performance"], od, o.description_text or o.scope or "", tot)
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
    answers: Optional[dict] = None; price_lines: Optional[list[dict]] = None; signatures: Optional[list[str]] = None; package: Optional[dict] = None


def _claim(se, p, version):
    """Take the next version number in one step in the database. Of two saves that arrive together, one gets it and the
    other is told; without this both pass the check above and the later one silently replaces the earlier."""
    from app.database import Proposal
    from sqlalchemy import func
    n = se.query(Proposal).filter(Proposal.id == p.id, func.coalesce(Proposal.version, 1) == version).update({Proposal.version: version + 1}, synchronize_session=False)
    if not n: se.rollback(); raise HTTPException(409, "This proposal was changed in another window. Reload to see the latest version; your text is still in this window.")
    se.refresh(p)


def _iso(s, past=False):
    s = str(s or "")[:10]
    try: d = date.fromisoformat(s)
    except ValueError: return ""
    return "" if past and d > date.today() else s                       # something not sent yet can't be recorded as sent


def _elig_acks(new, old):
    """What the contractor confirmed for this offer, dated by the server on the day it was first ticked."""
    ids = [k for k in (new or {}) if k in ("setaside", "size", "sam", "reps") and (new or {}).get(k)] if isinstance(new, dict) else []
    return {k: old.get(k) or date.today().isoformat() for k in ids}


def _clean_package(se, pk, company_id):
    """Only known statuses, and only files that belong to this company."""
    from app import package as PK
    mine = set(_doc_meta(se, company_id)); out = {}
    for k, v in list((pk or {}).items())[:80]:
        if k == "_docs" and isinstance(v, dict): out[k] = {"mode": v.get("mode") if v.get("mode") in ("one", "volumes", "none") else "one"}
        elif k == "_extra" and isinstance(v, list): out[k] = [{"id": re.sub(r"[^a-z0-9_]", "", str(x.get("id") or ""))[:30] or "x_" + _uid()[:6], "name": _clip(x.get("name"), 120) or "Supporting document"} for x in v[:20] if isinstance(x, dict)]
        elif re.fullmatch(r"[a-z0-9_]{2,60}", str(k)) and isinstance(v, dict):
            out[k] = {"status": v.get("status") if v.get("status") in PK.SETTABLE else None, "note": _clip(v.get("note"), 300), "method": _clip(v.get("method"), 80), "by": _iso(v.get("by")), "sent_on": _iso(v.get("sent_on"), past=True), "received_on": _iso(v.get("received_on"), past=True), "ref": _clip(v.get("ref"), 120), "include": v.get("include", True) is not False,
                      "files": [f for f in (v.get("files") or [])[:10] if f in mine]}
    return out


def CK_():
    from app import consistency
    return consistency


def _pack_warnings(se, pd, rs, company_id):
    from app.database import PastPerformance
    w = []; txt = "\n".join(s.get("body") or "" for s in pd.get("sections") or [] if s.get("included", True))
    for (n,) in se.query(PastPerformance.project_name).filter(PastPerformance.company_id == company_id, PastPerformance.confidential == True).all():
        if n and n in txt: w.append(f"The proposal names \u201c{n}\u201d, which you marked confidential. Make sure you have permission.")
    today = _M().BUCKETS.today_et()
    for x in rs:
        for f in x["files"]:
            if x["in_package"] and f.get("expires_on") and f["expires_on"] < today: w.append(f"{f['name']} expired on {f['expires_on']}.")
    return w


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
        _claim(se, p, d.version)
        changed = False
        if d.sections is not None:
            new = _clean_sections(d.sections)
            if new != (p.sections or []):
                se.add(ProposalVersion(id=_uid(), proposal_id=p.id, company_id=p.company_id, version=p.version or 1, sections=p.sections or [], note=_clip(d.note, 120)))
                p.sections = new; changed = True
        if d.title is not None: p.title = _clip(d.title, 200) or p.title
        if d.forms is not None: p.forms = [{"name": _clip(f.get("name"), 200), "have": bool(f.get("have")), "note": _clip(f.get("note"), 300)} for f in d.forms[:40] if f.get("name")]
        if d.acks is not None: p.acks = {"amendments": [_clip(a, 6) for a in (d.acks.get("amendments") or [])][:40], "attachments_read": bool(d.acks.get("attachments_read")),
                                            "checked": [_clip(a, 40) for a in (d.acks.get("checked") or [])][:200], "reasons": {_clip(k, 40): _clip(v, 200) for k, v in list((d.acks.get("reasons") or {}).items())[:60] if str(v or "").strip()}, "resolved": {_clip(k, 40): {"source": _clip(v.get("source"), 12), "follow": _clip(v.get("follow"), 8), "ref": _clip(v.get("ref"), 200)} for k, v in list((d.acks.get("resolved") or {}).items())[:20] if isinstance(v, dict) and v.get("source")}, "eligibility": _elig_acks(d.acks.get("eligibility"), (p.acks or {}).get("eligibility") or {})}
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
        if d.package is not None: p.package = _clean_package(se, d.package, u["company_id"])
        if d.status is not None:
            if d.status not in ("draft", "ready"): raise HTTPException(400, "Use Record submission to mark it submitted")
            if d.status == "ready":
                o = _own_opp(se, p.opportunity_id, u["company_id"]); od, cd, rec, rv = _opp_ctx(se, o, u["company_id"])
                cur = prop2d(p, False)
                if d.sections is not None: cur["sections"] = p.sections
                rd = _readiness(se, cur, rv["req"], cd, o, u["company_id"], _tracked(se, p, o, rv), _elig(se, rv, p.acks, u["company_id"]))
                if not rd["ready"]: raise HTTPException(409, f"Not ready: {rd['blocking']} item(s) on the readiness list still need you.")
            p.status = d.status
        p.updated_at = datetime.utcnow()
        old = se.query(ProposalVersion).filter(ProposalVersion.proposal_id == p.id).order_by(ProposalVersion.created_at.desc()).offset(50).all()
        for v in old:
            if not (v.note or "").startswith("As recorded submitted"): se.delete(v)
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
        picks = _picks_ctx(se, u["company_id"], p.picks); rv["req"] = CK_().followed(rv["req"], o.description_text or o.scope or "", p.acks); rv["_acked"] = _acked(p, rv["req"]); rv["_elig"] = _elig(se, rv, p.acks, u["company_id"])
        if d.mode == "improve":
            txt, sources = improve_text(d.text or sec.get("body") or ""), ["your own text, cleaned up (abbreviations, capitals, sentence endings)"]
        else:
            rv["_sections"] = p.sections or []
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


def _acked(p, req):
    want = {i["id"][6:] for i in req["items"] if i["cat"] == "amendments" and i["id"].startswith("amend_")}
    return bool(want) and want <= set((p.acks or {}).get("amendments") or [])


@router.post("/api/proposals/{pid}/draft-all")
def prop_draft_all(pid: str, request: Request):
    """Working text for every included section that is still empty, from the same answers and records as Start a draft.
    Returned, never saved: the contractor's screen puts it in unreviewed. Written sections are left alone."""
    u = _M().gu(request); se = _se()
    try:
        p = _own_prop(se, pid, u["company_id"]); o = _own_opp(se, p.opportunity_id, u["company_id"])
        od, cd, rec, rv = _opp_ctx(se, o, u["company_id"]); picks = _picks_ctx(se, u["company_id"], p.picks); rv["req"] = CK_().followed(rv["req"], o.description_text or o.scope or "", p.acks); rv["_acked"] = _acked(p, rv["req"]); rv["_elig"] = _elig(se, rv, p.acks, u["company_id"]); out = []
        for s in p.sections or []:
            if s.get("included", True) is False or (s.get("body") or "").strip(): continue
            if G.base_key(s["key"], s.get("title", "")) == "past_performance" and not picks["past_performance"]: continue
            rv["_sections"] = secs if "secs" in locals() else (p.sections or [])
            t, _ = G.draft(s["key"], s.get("title") or "", rv["req"], cd, p.answers or {}, picks, rv, p.price_lines or [], rv.get("agency_name", ""))
            out.append({"key": s["key"], "text": t, "suggested_hash": hashlib.sha256(t.encode()).hexdigest()[:16]})
        return {"sections": out}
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
            t = PR.pp_block(pp2d(x)); h, rest = t.split("\n", 1)
            return {"text": f"{h}\n- How it compares with this project: [[ADD: optional: what is the same: the work, the size, the occupied building]]\n{rest}", "confidential": bool(x.confidential)}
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
        body = v.sections; _claim(se, p, d.version)
        p.sections = body; p.updated_at = datetime.utcnow(); se.commit()
        return {"ok": True, "version": p.version}
    finally: se.close()


class SettleReq(BaseModel):
    ids: list[str]; note: Optional[str] = ""; version: int


@router.post("/api/proposals/{pid}/changes")
def prop_settle(pid: str, d: SettleReq, request: Request):
    """The contractor says these solicitation changes are handled. Text, prices and files are never altered here."""
    from app import revisions as RV
    u = _M().gu(request); se = _se()
    try:
        p = _own_prop(se, pid, u["company_id"]); o = _own_opp(se, p.opportunity_id, u["company_id"])
        if d.version != (p.version or 1): raise HTTPException(409, "This proposal was changed in another window. Reload to see the latest version; your text is still in this window.")
        od, cd, rec, rv = _opp_ctx(se, o, u["company_id"]); _tracked(se, p, o, rv)
        _claim(se, p, d.version)
        done = RV.settle(p, rv["_now"], set(d.ids[:200]), d.note or "", u["user_id"])
        if not done: raise HTTPException(409, "That change isn't open any more. Reload to see the current list.")
        p.updated_at = datetime.utcnow(); se.commit()
        return {"ok": True, "version": p.version, "handled": len(done), "open": len(RV.open_changes(p, rv["_now"]))}
    finally: se.close()


class SubmitReq(BaseModel):
    submitted_at: str; method: Optional[str] = ""; ref: Optional[str] = ""; acknowledge_open: Optional[bool] = False


@router.post("/api/proposals/{pid}/submitted")
def prop_submitted(pid: str, d: SubmitReq, request: Request):
    """Records that the contractor submitted the offer themselves. ConstructBid never submits or signs anything."""
    u = _M().gu(request); se = _se()
    try:
        p = _own_prop(se, pid, u["company_id"]); o = _own_opp(se, p.opportunity_id, u["company_id"])
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d.submitted_at or ""): raise HTTPException(400, "Enter the date you submitted it")
        if d.submitted_at > date.today().isoformat(): raise HTTPException(400, "The submission date can't be in the future")
        od, cd, rec, rv = _opp_ctx(se, o, u["company_id"]); ch = _tracked(se, p, o, rv)
        el = _elig(se, rv, p.acks, u["company_id"]); rd = _readiness(se, prop2d(p, False), rv["req"], cd, o, u["company_id"], ch, el)
        left = [i["text"][:240] for g in rd["groups"] if g["mandatory"] or g["id"] in ("deliveries", "eligibility") for i in g["items"]]
        if left and not d.acknowledge_open:
            raise HTTPException(409, {"code": "open_items", "count": len(left), "items": left[:12], "message": f"{len(left)} item{'s are' if len(left) != 1 else ' is'} still open here. You can record the submission anyway; the open items are saved with the record."})
        from app.database import ProposalVersion
        last = (p.submissions or [None])[-1]
        if last and p.status == "submitted" and (last["submitted_at"], last.get("method"), last.get("ref"), last.get("version")) == (d.submitted_at, _clip(d.method, 120), _clip(d.ref, 240), p.version or 1):
            return {"ok": True, "status": "submitted", "opportunity_status": o.status, "existing": True}      # the same record sent twice
        se.add(ProposalVersion(id=_uid(), proposal_id=p.id, company_id=p.company_id, version=p.version or 1, sections=p.sections or [], note=f"As recorded submitted on {d.submitted_at}"))
        p.submissions = (p.submissions or []) + [{"submitted_at": d.submitted_at, "recorded_at": datetime.utcnow().isoformat(timespec="seconds"), "method": _clip(d.method, 120), "ref": _clip(d.ref, 240), "version": p.version or 1,
                                                  "open_items": left[:40], "open_count": len(left), "total": G.price_total(p.price_lines or [])[0], "deadline": rv["_snap"]["deadline"]["text"]}]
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
    ch = _tracked(se, p, o, rv); pd = {**prop2d(p, False), "_changes": ch}; from app import package as PK
    rv["_docs"] = PK.rows(pd, rv["req"], _doc_meta(se, company_id)); el = _elig(se, rv, p.acks, company_id)
    rd = _readiness(se, pd, rv["req"], cd, o, company_id, ch, el); rv["_stages"] = PK.stages(pd, rd, rv["_docs"], el); rv["_carried"] = rd.get("carried") or []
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
        return Response(PR.to_docx(p, rv, cd, final=bool(final), readiness=rd, docs=rv["_docs"]), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        headers={"Content-Disposition": f'attachment; filename="{_fname(p["title"], "docx", bool(final))}"'})
    finally: se.close()


MAX_ZIP = 60_000_000


@router.get("/api/proposals/{pid}/package.zip")
def prop_package(pid: str, request: Request, final: int = 0):
    """The chosen proposal documents plus the files attached to the checklist, with a contents list that says what is in
    the ZIP and what isn't. Files are exact copies. Nothing is signed, submitted or sent anywhere."""
    from app import package as PK
    from app.database import Document
    u = _M().gu(request); se = _se()
    try:
        p, rv, cd, rd = _export_ctx(se, pid, u["company_id"]); rs = rv["_docs"]
        if final and PR.doc_state(p, rd) != "final": raise HTTPException(409, f"Not ready for a final package: {rd['blocking']} item(s) on the readiness list still need you. Download the working package instead.")
        ch = PK.doc_choice(p); gen = []; tag = "" if final else " - WORKING DRAFT"
        kw = dict(final=bool(final), readiness=rd, docs=rs)
        if ch["mode"] == "one": gen.append((f"{PK._safe(p['title'], 'Proposal')}{tag}.docx", PR.to_docx(p, rv, cd, **kw), "Proposal document, all sections"))
        elif ch["mode"] == "volumes":
            secs = [s for s in p["sections"] if s.get("included", True)]; vk = [v["key"] for v in ch["volumes"]]
            for v in ch["volumes"]:
                keys = [s["key"] for s in secs if s["key"] == v["key"] or s.get("parent") == v["key"]]
                gen.append((f"{PK._safe(v['title'])}{tag}.docx", PR.to_docx(p, rv, cd, only=keys, **kw), v["title"]))
            rest = [s["key"] for s in secs if s["key"] not in vk and s.get("parent") not in vk]
            if rest: gen.insert(0, (f"Cover letter and forms list{tag}.docx", PR.to_docx(p, rv, cd, only=rest, **kw), "Sections outside the solicitation's volumes"))
        ids = {f["id"] for x in rs if x["in_package"] for f in x["files"]}; raw = {}; size = 0
        for d in se.query(Document).filter(Document.company_id == u["company_id"], Document.id.in_(ids or {"-"})).all():
            b = PK.decode(d.file_data); size += len(b); raw[d.id] = (d.name, d.file_type, b)
        if size > MAX_ZIP: raise HTTPException(413, "The attached files are too large for one package. Set some to be sent separately.")
        z, _, _ = PK.build_zip(p, rs, gen, raw, p["title"], cd.get("name") or "", bool(final), _pack_warnings(se, p, rs, u["company_id"]) + rv.get("_carried", []), rv["_stages"])
        return Response(z, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{PK._safe(p["title"], "Proposal")} package{tag}.zip"', "Cache-Control": "no-store"})
    finally: se.close()


class FileCheck(BaseModel):
    file_data: str; name: Optional[str] = ""


@router.post("/api/proposals/{pid}/check-file")
def prop_check_file(pid: str, d: FileCheck, request: Request):
    """Reads a finished PDF or Word file and reports its fonts, sizes, page size and page count against what the
    solicitation asks for. The file is read in memory and not kept."""
    from app import package as PK, docfmt as DF
    u = _M().gu(request); se = _se()
    try:
        if len(d.file_data) > 28_000_000: raise HTTPException(413, "That file is too large to check. Use a file up to 20 MB.")
        p = _own_prop(se, pid, u["company_id"]); o = _own_opp(se, p.opportunity_id, u["company_id"]); od, cd, rec, rv = _opp_ctx(se, o, u["company_id"])
        b = PK.decode(d.file_data); sp = DF.spec(rv["req"])
        try:
            if b[:5] == b"%PDF-": out = DF.check_pdf(b, sp)
            elif b[:2] == b"PK": out = DF.check_docx(b, sp)
            else: raise HTTPException(415, "Choose a PDF or Word (.docx) file.")
        except HTTPException: raise
        except Exception: raise HTTPException(422, "We couldn't read that file. It may be damaged or password protected.")
        lim = sp.get("limit")
        if lim and out["pages"]: out["results"].append({"ok": out["pages"] <= lim["pages"], "text": f"{out['pages']} page{'s' if out['pages'] != 1 else ''} in this file. The solicitation's limit is {lim['pages']}" + (" for the whole document." if lim["scope"] == "all" else f" for the {lim['scope'].replace('_', ' ')} volume, so count only those pages.")}); out["ok"] = all(r["ok"] is not False for r in out["results"])
        return out
    finally: se.close()


@router.get("/api/proposals/{pid}/print")
def prop_print(pid: str, request: Request, final: int = 0):
    u = _M().gu(request); se = _se()
    try:
        p, rv, cd, rd = _export_ctx(se, pid, u["company_id"])
        if final and PR.doc_state(p, rd) != "final": raise HTTPException(409, "Not ready for a final export.")
        return HTMLResponse(PR.to_print_html(p, rv, cd, final=bool(final), readiness=rd, docs=rv["_docs"]), headers={"Cache-Control": "no-store"})
    finally: se.close()


@router.get("/api/opportunities/{oid}/requirements")
def opp_requirements(oid: str, request: Request):
    u = _M().gu(request); se = _se()
    try:
        o = _own_opp(se, oid, u["company_id"]); od, cd, rec, rv = _opp_ctx(se, o, u["company_id"]); rv["eligibility"] = _elig(se, rv, {}, u["company_id"]); rv.pop("_elig_in", None); return rv
    finally: se.close()
