"""Dec 24 cycle: field reports and projects, notifications and alert preferences, saved list sync, checklist tasks.
Every route is scoped to the signed-in company."""
import re, uuid, json, io
from datetime import datetime, date
from typing import Optional
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

router = APIRouter()
def _M():
    import app.main as M
    return M
def _se():
    import app.database as D
    return D.SessionLocal()
def _uid(): return uuid.uuid4().hex[:12]

# ================================================================ field reports
SECTIONS = [("work", "Work performed"), ("crew", "Crew, attendance and subcontractors"), ("issues", "Delays, issues and disputes"),
            ("safety", "Safety"), ("weather", "Weather"), ("tomorrow", "Plan for tomorrow")]
NOT_REPORTED = "Not reported in the notes."
SAFETY_NOT = "Not reported in the notes. (Silence is not a statement that conditions were safe.)"
KEYS = {
    "safety": r"\b(incident|injur\w*|hurt|accident|near[- ]miss|first aid|osha|unsafe|safety|ambulance|stitches|hazard|fall|fell|ppe|toolbox talk)\b",
    "issues": r"\b(issue|problem|delay\w*|late|broke\w*|short|missing|waiting|hold|rework|leak\w*|damage\w*|dispute\w*|disagree\w*|rejected|failed inspection|stop work|change order|rfi)\b",
    "weather": r"\b(rain\w*|snow\w*|wind\w*|sunny|cloud\w*|cold|hot|heat|freez\w*|storm\w*|weather|degrees?|°|ice|icy)\b",
    "tomorrow": r"\b(tomorrow|next (day|week)|plan to|will start|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
    "crew": r"\b(crew|workers?|men|guys|laborers?|electricians?|plumbers?|carpenters?|operators?|foreman|subs?|subcontractors?|on site|absent|no[- ]show|called out|showed up|attendance)\b",
}
ORDER = ["safety", "issues", "weather", "tomorrow", "crew"]


def sentences(t):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", t or "") if x.strip()]


def structure(notes):
    """Sort the contractor's own sentences into sections, word for word. Nothing is added or reworded. A sentence
    about safety or a delay is never dropped; an unmentioned subject is marked not reported."""
    got = {k: [] for k, _ in SECTIONS}
    for s in sentences(notes):
        placed = False
        for k in ORDER:
            if re.search(KEYS[k], s, re.I):
                got[k].append(s); placed = True
                if k in ("safety", "issues"): break          # an incident or delay sentence goes there first and stays visible
                break
        if not placed: got["work"].append(s)
    out = []
    for k, title in SECTIONS:
        txt = " ".join(got[k]).strip()
        out.append({"key": k, "title": title, "text": txt or (SAFETY_NOT if k == "safety" else NOT_REPORTED), "from_notes": bool(txt)})
    return out


def template():
    return [{"key": k, "title": t, "text": "", "from_notes": False} for k, t in SECTIONS]


def fr2d(r, full=True):
    d = {"id": r.id, "project_id": r.project_id, "project_name": r.project_name, "report_date": r.report_date, "status": r.status,
         "source": (r.report or {}).get("source", ""), "updated_at": r.updated_at.isoformat() if r.updated_at else None,
         "created_at": r.created_at.isoformat() if r.created_at else None, "revisions": len(r.revisions or [])}
    if full: d.update(notes=r.notes or "", sections=(r.report or {}).get("sections") or [], history=[{"saved_at": x.get("saved_at"), "status": x.get("status")} for x in (r.revisions or [])][-20:])
    else: d["preview"] = ((r.report or {}).get("sections") or [{}])[0].get("text", "")[:160]
    return d


class ProjReq(BaseModel):
    name: str; location: Optional[str] = ""; opportunity_id: Optional[str] = None


@router.get("/api/field-projects")
def fp_list(request: Request):
    u = _M().gu(request); se = _se()
    from app.database import FieldProject
    try: return [{"id": p.id, "name": p.name, "location": p.location or "", "opportunity_id": p.opportunity_id} for p in se.query(FieldProject).filter(FieldProject.company_id == u["company_id"]).order_by(FieldProject.created_at.desc()).all()]
    finally: se.close()


@router.post("/api/field-projects")
def fp_create(d: ProjReq, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import FieldProject, Opportunity
    try:
        name = d.name.strip()[:200]
        if not name: raise HTTPException(400, "Give the project a name")
        if d.opportunity_id and not se.query(Opportunity).filter(Opportunity.id == d.opportunity_id, Opportunity.company_id == u["company_id"]).first(): raise HTTPException(404)
        p = FieldProject(id=_uid(), company_id=u["company_id"], name=name, location=(d.location or "").strip()[:200], opportunity_id=d.opportunity_id)
        se.add(p); se.commit(); return {"id": p.id, "name": p.name, "location": p.location, "opportunity_id": p.opportunity_id}
    finally: se.close()


class FRCreate(BaseModel):
    project_id: Optional[str] = None; project_name: Optional[str] = None; report_date: str; notes: Optional[str] = ""; mode: Optional[str] = "structure"


def _valid_date(s):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s or ""): raise HTTPException(400, "Report date must be a date")
    try: date.fromisoformat(s)
    except ValueError: raise HTTPException(400, "Report date must be a real date")
    if s > date.today().isoformat(): raise HTTPException(400, "A field report can't be dated in the future")


@router.post("/api/field-reports")
async def fr_create(d: FRCreate, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import FieldReport, FieldProject
    try:
        _valid_date(d.report_date)
        pname = (d.project_name or "").strip()[:200]
        if d.project_id:
            p = se.query(FieldProject).filter(FieldProject.id == d.project_id, FieldProject.company_id == u["company_id"]).first()
            if not p: raise HTTPException(404, "Project not found")
            pname = p.name
        if not pname: raise HTTPException(400, "Pick or name a project")
        notes = (d.notes or "").strip()[:20000]
        mode = d.mode if d.mode in ("structure", "template", "ai") else "structure"
        if mode != "template" and not notes: raise HTTPException(400, "Write your notes first, or start from the blank template")
        source, secs, replaced = "Sorted from your notes, word for word", None, []
        if mode == "template": secs, source = template(), "Blank template"
        elif mode == "ai":
            M = _M(); ak = M.env("ANTHROPIC_API_KEY")
            if ak:
                try:
                    f = await M.fr_ai_fields(notes, ak)
                    if f:
                        replaced = f.pop("_flagged", []) if isinstance(f, dict) else []
                        secs = [{"key": k, "title": t, "text": (f.get(k) or "").strip() or (SAFETY_NOT if k == "safety" else NOT_REPORTED), "from_notes": bool(f.get(k))} for k, t in SECTIONS]
                        source = "Organized by AI from your notes, then checked against them"
                except Exception as e: print("[FIELD REPORT] AI error", type(e).__name__, flush=True)
            if not secs: source = "Sorted from your notes, word for word (AI unavailable)"
        if not secs: secs = structure(notes)
        r = FieldReport(id=_uid(), company_id=u["company_id"], project_id=d.project_id, project_name=pname, report_date=d.report_date, notes=notes,
                        report={"sections": secs, "source": source, "replaced": replaced}, status="draft", revisions=[], created_by=u["user_id"])
        se.add(r); se.commit(); return fr2d(r)
    finally: se.close()


@router.get("/api/field-reports")
def fr_list(request: Request, q: str = "", project: str = "", status: str = "", frm: str = "", to: str = ""):
    u = _M().gu(request); se = _se()
    from app.database import FieldReport
    try:
        rows = se.query(FieldReport).filter(FieldReport.company_id == u["company_id"]).order_by(FieldReport.report_date.desc(), FieldReport.updated_at.desc()).all()
        out = []
        ql = q.strip().lower()
        for r in rows:
            if project and r.project_id != project and r.project_name != project: continue
            if status and r.status != status: continue
            if frm and (r.report_date or "") < frm: continue
            if to and (r.report_date or "") > to: continue
            if ql and ql not in " ".join([r.project_name or "", r.notes or "", json.dumps(r.report or {})]).lower(): continue
            out.append(fr2d(r, full=False))
        return out
    finally: se.close()


def _own_fr(se, rid, cid):
    from app.database import FieldReport
    r = se.query(FieldReport).filter(FieldReport.id == rid, FieldReport.company_id == cid).first()
    if not r: raise HTTPException(404, "Report not found")
    return r


@router.get("/api/field-reports/{rid}")
def fr_get(rid: str, request: Request):
    u = _M().gu(request); se = _se()
    try: return fr2d(_own_fr(se, rid, u["company_id"]))
    finally: se.close()


class FRSave(BaseModel):
    sections: Optional[list[dict]] = None; status: Optional[str] = None; report_date: Optional[str] = None; project_name: Optional[str] = None; updated_at: Optional[str] = None


@router.put("/api/field-reports/{rid}")
def fr_save(rid: str, d: FRSave, request: Request):
    """Saves an edit. The previous version is kept in revisions. The original notes never change."""
    u = _M().gu(request); se = _se()
    try:
        r = _own_fr(se, rid, u["company_id"])
        if d.updated_at and r.updated_at and d.updated_at != r.updated_at.isoformat():
            raise HTTPException(409, "This report was changed in another window. Reload it; your edits are still in this window.")
        prev = {"saved_at": (r.updated_at or datetime.utcnow()).isoformat(timespec="seconds"), "status": r.status, "report": r.report, "report_date": r.report_date}
        rep = dict(r.report or {})
        if d.sections is not None:
            keys = {k for k, _ in SECTIONS}
            secs = []
            for s in d.sections[:12]:
                k = str(s.get("key") or "")
                if k not in keys and not k.startswith("extra"): continue
                secs.append({"key": k, "title": str(s.get("title") or dict(SECTIONS).get(k, "Notes"))[:80], "text": str(s.get("text") or "")[:8000], "from_notes": bool(s.get("from_notes"))})
            rep["sections"] = secs; rep["edited"] = True
        if d.report_date: _valid_date(d.report_date); r.report_date = d.report_date
        if d.project_name is not None and d.project_name.strip(): r.project_name = d.project_name.strip()[:200]
        if d.status is not None:
            if d.status not in ("draft", "final"): raise HTTPException(400, "Status is draft or final")
            if d.status == "final":
                miss = [s["title"] for s in rep.get("sections") or [] if s["key"] in ("work", "safety") and not (s.get("text") or "").strip()]
                if miss: raise HTTPException(400, f"Fill in {', '.join(miss)} before marking the report final (write \"Not reported\" if it wasn't).")
            r.status = d.status
        r.report = rep; r.revisions = ((r.revisions or []) + [prev])[-20:]; r.updated_at = datetime.utcnow(); se.commit()
        return fr2d(r)
    finally: se.close()


@router.delete("/api/field-reports/{rid}")
def fr_delete(rid: str, request: Request):
    u = _M().gu(request); se = _se()
    try:
        r = _own_fr(se, rid, u["company_id"]); se.delete(r); se.commit(); return {"ok": True}
    finally: se.close()


def fr_text(r, company_name="", prepared_by=""):
    lines = ["DAILY FIELD REPORT", f"Project: {r.project_name}", f"Date: {date.fromisoformat(r.report_date).strftime('%A, %B %-d, %Y') if r.report_date else ''}"]
    if company_name: lines.append(f"Company: {company_name}")
    if prepared_by: lines.append(f"Prepared by: {prepared_by}")
    lines.append(f"Status: {'Final' if r.status == 'final' else 'Draft'}")
    for s in (r.report or {}).get("sections") or []:
        lines += ["", s["title"].upper(), s.get("text") or NOT_REPORTED]
    lines += ["", "ORIGINAL NOTES", r.notes or "(none)"]
    return "\n".join(lines)


@router.get("/api/field-reports/{rid}/export.{fmt}")
def fr_export(rid: str, fmt: str, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import Company, User
    try:
        r = _own_fr(se, rid, u["company_id"]); co = se.query(Company).filter(Company.id == u["company_id"]).first()
        usr = se.query(User).filter(User.id == r.created_by).first() if r.created_by else None
        cname = co.name if co else ""; prep = (usr.name or "").strip() if usr else ""
        fn = re.sub(r"[^A-Za-z0-9 ._-]+", "", f"Field report {r.project_name} {r.report_date}")[:90]
        if fmt == "txt": return Response(fr_text(r, cname, prep), media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{fn}.txt"'})
        if fmt != "docx": raise HTTPException(404)
        from docx import Document
        from docx.shared import Pt
        doc = Document(); doc.styles["Normal"].font.name = "Calibri"; doc.styles["Normal"].font.size = Pt(11)
        doc.add_heading("Daily Field Report", 0)
        for lab, v in (("Company", cname), ("Project", r.project_name), ("Date", date.fromisoformat(r.report_date).strftime("%A, %B %-d, %Y") if r.report_date else ""), ("Prepared by", prep), ("Status", "Final" if r.status == "final" else "Draft")):
            if v: p = doc.add_paragraph(); p.add_run(lab + ": ").bold = True; p.add_run(v)
        for s in (r.report or {}).get("sections") or []:
            doc.add_heading(s["title"], level=1); doc.add_paragraph(s.get("text") or NOT_REPORTED)
        doc.add_heading("Original notes", level=1); doc.add_paragraph(r.notes or "(none)")
        b = io.BytesIO(); doc.save(b)
        return Response(b.getvalue(), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": f'attachment; filename="{fn}.docx"'})
    finally: se.close()


# ================================================================ notifications
def _scan(se, cid, force=False):
    from app import notify as N
    from app.database import CompanySetting, User
    st = se.get(CompanySetting, cid)
    last = ((st.notify_prefs or {}) if st else {}).get("last_scan_at")
    if not force and last and (datetime.utcnow() - datetime.fromisoformat(last)).total_seconds() < 600: return []
    new = N.scan(se, cid)
    from app.database import Company
    co = se.query(Company).filter(Company.id == cid).first()
    usr = se.query(User).filter(User.company_id == cid).first()
    to = (co.notify_email if co and co.notify_email else (usr.email if usr else "")) or ""
    N.deliver(se, cid, to)
    return new


def n2d(n):
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "opportunity_id": n.opportunity_id, "link": n.link, "due_at": n.due_at, "detail": getattr(n, "detail", None) or {},
            "created_at": n.created_at.isoformat() if n.created_at else None, "read": bool(n.read_at), "delivery": n.delivery, "delivery_note": n.last_error or ""}


@router.get("/api/notifications")
def notif_list(request: Request, refresh: bool = False):
    u = _M().gu(request); se = _se()
    from app.database import Notification
    try:
        try: _scan(se, u["company_id"], force=refresh)
        except Exception as e:                       # looking for new ones failed; the ones already found are still shown
            se.rollback(); print("[NOTIFY] scan failed", type(e).__name__, flush=True)
        from app.database import Opportunity
        rows = se.query(Notification).filter(Notification.company_id == u["company_id"]).order_by(Notification.created_at.desc(), Notification.id).limit(100).all()
        st = {o.id: (o.status or "new") for o in se.query(Opportunity.id, Opportunity.status).filter(Opportunity.company_id == u["company_id"],
                                                                                                    Opportunity.id.in_([n.opportunity_id for n in rows if n.opportunity_id] or ["-"]))}
        items = []
        for n in rows:
            d = n2d(n); s_ = st.get(n.opportunity_id)
            # a date reminder is out of date once the bid is in, decided or passed: kept for history, never counted as unread
            d["superseded"] = bool(n.kind in ("deadline", "questions", "site_visit", "task_due") and s_ in ("submitted", "won", "lost", "passed"))
            d["opportunity_status"] = s_
            items.append(d)
        return {"items": items, "unread": sum(1 for d in items if not d["read"] and not d["superseded"])}
    finally: se.close()


class ReadReq(BaseModel):
    ids: Optional[list[str]] = None; all: Optional[bool] = False


@router.post("/api/notifications/read")
def notif_read(d: ReadReq, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import Notification
    try:
        q = se.query(Notification).filter(Notification.company_id == u["company_id"], Notification.read_at.is_(None))
        if not d.all: q = q.filter(Notification.id.in_(d.ids or ["-"]))
        n = 0
        for x in q.all(): x.read_at = datetime.utcnow(); n += 1
        se.commit(); return {"marked": n}
    finally: se.close()


@router.get("/api/notification-prefs")
def prefs_get(request: Request):
    u = _M().gu(request); se = _se()
    from app.database import CompanySetting, Company
    from app import notify as N, email_out as E
    try:
        st = se.get(CompanySetting, u["company_id"]); co = se.query(Company).filter(Company.id == u["company_id"]).first()
        p = N.prefs(st)
        return {"prefs": {k: p[k] for k in N.DEFAULTS}, "allowed_days": list(N.ALLOWED_DAYS), "email_mode": E.mode(),
                "email_to": E.mask(co.notify_email) if co and co.notify_email else "", "labels": N.KIND_LABEL}
    finally: se.close()


@router.put("/api/notification-prefs")
def prefs_put(d: dict, request: Request):
    u = _M().gu(request); se = _se()
    from app.database import CompanySetting
    from app import notify as N
    try:
        st = se.get(CompanySetting, u["company_id"])
        if not st: st = CompanySetting(company_id=u["company_id"]); se.add(st)
        try: st.notify_prefs = N.clean_prefs(d, st.notify_prefs)
        except (TypeError, ValueError): raise HTTPException(400, "Reminder days must be numbers")
        st.updated_at = datetime.utcnow(); se.commit(); return {"prefs": {k: N.prefs(st)[k] for k in N.DEFAULTS}}
    finally: se.close()


class SavedReq(BaseModel):
    ids: list[str]


@router.put("/api/saved")
def saved_put(d: SavedReq, request: Request):
    """The browser's saved list, kept on the server so alerts can prioritize saved work."""
    u = _M().gu(request); se = _se()
    from app.database import CompanySetting, Opportunity
    try:
        own = {i for (i,) in se.query(Opportunity.id).filter(Opportunity.company_id == u["company_id"], Opportunity.id.in_(d.ids[:500] or ["-"]))}
        st = se.get(CompanySetting, u["company_id"])
        if not st: st = CompanySetting(company_id=u["company_id"]); se.add(st)
        raw = dict(st.notify_prefs or {}); raw["saved_ids"] = sorted(own); st.notify_prefs = raw; se.commit(); return {"saved": len(own)}
    finally: se.close()


@router.get("/api/saved")
def saved_get(request: Request):
    u = _M().gu(request); se = _se()
    from app.database import CompanySetting
    try:
        st = se.get(CompanySetting, u["company_id"]); return {"ids": ((st.notify_prefs or {}) if st else {}).get("saved_ids") or []}
    finally: se.close()


@router.get("/api/notifications/{nid}/email")
def notif_email(nid: str, request: Request):
    """The email this notification would send, rendered, for review. Nothing is sent."""
    u = _M().gu(request); se = _se()
    from app.database import Notification, Opportunity, Company
    from app import notify as N
    try:
        n = se.query(Notification).filter(Notification.id == nid, Notification.company_id == u["company_id"]).first()
        if not n: raise HTTPException(404)
        o = se.query(Opportunity).filter(Opportunity.id == n.opportunity_id, Opportunity.company_id == u["company_id"]).first() if n.opportunity_id else None
        co = se.query(Company).filter(Company.id == u["company_id"]).first()
        m = N.render_email(n, co.name if co else "", u["company_id"], o)
        return {"subject": m["subject"], "html": m["html"], "text": m["text"], "url": m["url"], "delivery": n.delivery, "note": n.last_error or ""}
    finally: se.close()


# ================================================================ checklist tasks (custom tasks, kinds, notes, links)
KINDS = ("required", "recommended", "optional", "verify")
STATES = ("open", "done", "na")


def clean_item(i):
    txt = str(i.get("text", "")).strip()[:240]
    if not txt: return None
    if i.get("state") == "na": st = "na"
    elif "done" in i: st = "done" if i.get("done") else "open"
    else: st = i.get("state") if i.get("state") in STATES else "open"
    out = {"text": txt, "done": st == "done", "state": st, "kind": i.get("kind") if i.get("kind") in KINDS else "recommended"}
    for k, n in (("source", 20), ("due", 10), ("quote", 240), ("key", 60), ("note", 1000), ("doc_id", 40), ("section", 40)):
        if i.get(k): out[k] = str(i[k])[:n]
    if i.get("custom"): out["custom"] = True
    if out.get("due") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", out["due"]): out.pop("due")
    return out


# ================================================================ account: data export and deletion request
@router.get("/api/account/export")
def account_export(request: Request):
    """Everything the company entered, as JSON. Uploaded files are listed by name, not included (download them from the Library)."""
    u = _M().gu(request); se = _se()
    from app.database import Company, Opportunity, Proposal, FieldReport, PastPerformance, ContentSnippet, Document, BidChecklist, User
    M = _M()
    try:
        cid = u["company_id"]
        co = se.query(Company).filter(Company.id == cid).first()
        prof = M.c2d(co) if co else {}
        prof.pop("sam_api_key", None); prof.pop("stripe_customer_id", None); prof.pop("stripe_subscription_id", None)
        opp = [{k: v for k, v in M.o2d(o).items() if k not in ("_text",)} for o in se.query(Opportunity).filter(Opportunity.company_id == cid, Opportunity.status != "new").all()]
        out = {"exported_at": datetime.utcnow().isoformat(timespec="seconds"), "company": prof,
               "team": [{"name": x.name, "email": x.email} for x in se.query(User).filter(User.company_id == cid).all()],
               "opportunities_you_acted_on": opp,
               "checklists": {c.opportunity_id: c.items for c in se.query(BidChecklist).filter(BidChecklist.company_id == cid).all()},
               "proposals": [{"title": p.title, "opportunity_id": p.opportunity_id, "status": p.status, "sections": p.sections, "submitted_at": p.submitted_at} for p in se.query(Proposal).filter(Proposal.company_id == cid).all()],
               "field_reports": [{"project": r.project_name, "date": r.report_date, "status": r.status, "notes": r.notes, "report": r.report} for r in se.query(FieldReport).filter(FieldReport.company_id == cid).all()],
               "past_performance": [{k: getattr(p, k) for k in ("project_name", "customer", "location", "contract_number", "contract_value", "start_date", "end_date", "scope", "work_performed", "outcome", "reference_name", "reference_contact", "confidential")} for p in se.query(PastPerformance).filter(PastPerformance.company_id == cid).all()],
               "library_entries": [{"title": s_.title, "category": s_.category, "content": s_.content} for s_ in se.query(ContentSnippet).filter(ContentSnippet.company_id == cid).all()],
               "documents_listed": [{"name": d.name, "category": d.category, "expires_on": d.expires_on} for d in se.query(Document).filter(Document.company_id == cid).all()]}
        return Response(json.dumps(out, indent=1, default=str), media_type="application/json", headers={"Content-Disposition": 'attachment; filename="constructbid-export.json"'})
    finally: se.close()


class DelReq(BaseModel):
    confirm: str; reason: Optional[str] = ""


@router.post("/api/account/deletion-request")
def account_deletion_request(d: DelReq, request: Request):
    """Records a request to delete the account. Nothing is deleted automatically: the request goes to the admin
    alert log for a person to verify and carry out, and the account keeps working until then."""
    u = _M().gu(request); se = _se()
    from app.database import AdminAlert, Company, User
    try:
        if d.confirm.strip().upper() != "DELETE": raise HTTPException(400, 'Type DELETE to confirm')
        co = se.query(Company).filter(Company.id == u["company_id"]).first(); usr = se.query(User).filter(User.id == u["user_id"]).first()
        se.add(AdminAlert(id=_uid(), kind="account_deletion_request", message=json.dumps({"company_id": u["company_id"], "company": co.name if co else "", "user_id": u["user_id"],
                          "requested_by": (usr.email if usr else ""), "reason": (d.reason or "")[:500], "at": datetime.utcnow().isoformat(timespec="seconds")})))
        se.commit()
        return {"ok": True, "message": "Your request is recorded. We'll confirm with you before anything is deleted. Download your data first if you want a copy."}
    finally: se.close()
