"""Dec 24 development cycle: proposals, past performance, field reports and projects, notifications.
Every route is scoped to the signed-in company; nothing reads or writes another company's rows."""
import re, uuid, json, hashlib
from datetime import datetime, date
from typing import Optional
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response, HTMLResponse
from pydantic import BaseModel
from app import proposal as PR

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
    rec = M.rec_for(d, cd, pub, None, text=o.description_text or "")
    rv = PR.requirement_review(d, cd, rec, pub, text=o.description_text or "")
    return d, cd, rec, rv


def _picks_ctx(se, company_id, picks):
    from app.database import PastPerformance, ContentSnippet
    ids = set((picks or {}).get("past_performance") or []); sids = set((picks or {}).get("snippets") or [])
    pps = [pp2d(p) for p in se.query(PastPerformance).filter(PastPerformance.company_id == company_id).all() if p.id in ids]
    sn = [{"id": s.id, "title": s.title, "category": s.category, "content": s.content} for s in se.query(ContentSnippet).filter(ContentSnippet.company_id == company_id).all() if s.id in sids]
    return {"past_performance": pps, "snippets": sn}


def _facts_text(se, company_id):
    """Everything the contractor wrote that can back a claim: library entries and past performance records."""
    from app.database import PastPerformance, ContentSnippet
    t = [s.content or "" for s in se.query(ContentSnippet).filter(ContentSnippet.company_id == company_id).all()]
    t += [" ".join(str(getattr(p, k) or "") for k in PP_FIELDS) for p in se.query(PastPerformance).filter(PastPerformance.company_id == company_id).all()]
    return "\n".join(t)


def prop2d(p, progress=True):
    out = {"id": p.id, "opportunity_id": p.opportunity_id, "title": p.title, "status": p.status, "sections": p.sections or [], "forms": p.forms or [],
           "acks": p.acks or {}, "picks": p.picks or {}, "version": p.version or 1, "submitted_at": p.submitted_at, "submission_method": p.submission_method or "",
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


@router.post("/api/proposals")
def prop_create(d: PropCreate, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import Proposal
    try:
        o = _own_opp(se, d.opportunity_id, u["company_id"])
        ex = se.query(Proposal).filter(Proposal.company_id == u["company_id"], Proposal.opportunity_id == o.id).first()
        if ex: return {**prop2d(ex), "existing": True}
        od, cd, rec, rv = _opp_ctx(se, o, u["company_id"])
        p = Proposal(id=_uid(), company_id=u["company_id"], opportunity_id=o.id, title=f"Proposal: {o.title}"[:200], status="draft",
                     sections=PR.plan_sections(rv), forms=[{"name": f["name"], "have": False, "note": ""} for f in rv.get("forms") or []],
                     acks={"amendments": [], "attachments_read": False}, picks={"past_performance": [], "snippets": []}, req_hash=PR.requirement_hash(rv), version=1)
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
        out["review"] = PR.review(out, rv, cd, _facts_text(se, u["company_id"]))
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


def _clean_sections(secs):
    out, keys = [], set()
    for s in secs[:40]:
        key = re.sub(r"[^a-z0-9_]", "", str(s.get("key") or "")[:40]) or "custom_" + _uid()[:6]
        if key in keys: key = key + "_" + _uid()[:4]
        keys.add(key)
        body = str(s.get("body") or "")[:60000]
        sh = s.get("suggested_hash") or ""
        st = "empty" if not body.strip() else ("suggested" if sh and hashlib.sha256(body.encode()).hexdigest()[:16] == sh else "draft")
        out.append({"key": key, "title": _clip(s.get("title") or "Untitled section", 160), "origin": s.get("origin") if s.get("origin") in ("solicitation", "standard", "custom") else "custom",
                    "required": bool(s.get("required")), "why": _clip(s.get("why"), 600), "body": body, "status": st, "included": s.get("included", True) is not False,
                    "suggested_hash": sh[:16], "reviewed": bool(s.get("reviewed"))})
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
        if d.status is not None:
            if d.status not in ("draft", "ready"): raise HTTPException(400, "Use Record submission to mark it submitted")
            p.status = d.status
        p.version = (p.version or 1) + 1; p.updated_at = datetime.utcnow()
        old = se.query(ProposalVersion).filter(ProposalVersion.proposal_id == p.id).order_by(ProposalVersion.created_at.desc()).offset(50).all()
        for v in old: se.delete(v)
        se.commit()
        return {"ok": True, "version": p.version, "versioned": changed, "progress": PR.section_progress(prop2d(p, False))}
    finally: se.close()


class DraftReq(BaseModel):
    key: str; title: Optional[str] = None


@router.post("/api/proposals/{pid}/suggest")
def prop_suggest(pid: str, d: DraftReq, request: Request):
    """Suggested wording for one section. Returned, never saved: the contractor decides whether to use it."""
    u = _M().gu(request); se = _se()
    try:
        p = _own_prop(se, pid, u["company_id"]); o = _own_opp(se, p.opportunity_id, u["company_id"])
        od, cd, rec, rv = _opp_ctx(se, o, u["company_id"])
        sec = next((s for s in p.sections or [] if s.get("key") == d.key), {"key": d.key, "title": d.title or d.key})
        txt = PR.draft_section(sec["key"] if not sec["key"].startswith("sol_") else "sol", sec.get("title") or d.title or "", rv, cd, _picks_ctx(se, u["company_id"], p.picks))
        return {"text": txt, "suggested_hash": hashlib.sha256(txt.encode()).hexdigest()[:16], "source": "template",
                "note": "Suggested wording from your profile, your selected Library items and the notice. [[ADD]] and [[CONFIRM]] items need you."}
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
    return prop2d(p, False), rv, cd


def _fname(t, ext):
    base = re.sub(r"[^A-Za-z0-9 ._-]+", "", t or "proposal").strip()[:80] or "proposal"
    return f"{base}.{ext}"


@router.get("/api/proposals/{pid}/export.docx")
def prop_docx(pid: str, request: Request):
    u = _M().gu(request); se = _se()
    try:
        p, rv, cd = _export_ctx(se, pid, u["company_id"])
        return Response(PR.to_docx(p, rv, cd), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        headers={"Content-Disposition": f'attachment; filename="{_fname(p["title"], "docx")}"'})
    finally: se.close()


@router.get("/api/proposals/{pid}/print")
def prop_print(pid: str, request: Request):
    u = _M().gu(request); se = _se()
    try:
        p, rv, cd = _export_ctx(se, pid, u["company_id"])
        return HTMLResponse(PR.to_print_html(p, rv, cd), headers={"Cache-Control": "no-store"})
    finally: se.close()


@router.get("/api/opportunities/{oid}/requirements")
def opp_requirements(oid: str, request: Request):
    u = _M().gu(request); se = _se()
    try:
        o = _own_opp(se, oid, u["company_id"]); od, cd, rec, rv = _opp_ctx(se, o, u["company_id"]); return rv
    finally: se.close()
