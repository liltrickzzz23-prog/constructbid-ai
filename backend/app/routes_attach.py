"""Attached solicitation documents (prototype, staging only: ATTACHMENTS_PROTOTYPE=1). Every route is scoped to the signed-in company."""
import re, uuid, hashlib
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from app import attach as AT

router = APIRouter()
def _M():
    import app.main as M
    return M
def _need():
    if not AT.on(): raise HTTPException(404, "Not available")
def _own(se, did, cid):
    from app.database import OppDocument
    d = se.query(OppDocument).filter(OppDocument.id == did, OppDocument.company_id == cid).first()
    if not d: raise HTTPException(404, "Document not found")
    return d
def _opp(se, oid, cid):
    from app.database import Opportunity
    o = se.query(Opportunity).filter(Opportunity.id == oid, Opportunity.company_id == cid).first()
    if not o: raise HTTPException(404, "Opportunity not found")
    return o
def _d(d, full=False):
    out = {"id": d.id, "opportunity_id": d.opportunity_id, "name": d.name, "kind": d.kind, "kind_label": AT.KINDS.get(d.kind, "Other document"), "size": d.size, "status": d.status, "detail": d.detail or {}, "reviewed_at": d.reviewed_at.isoformat() if d.reviewed_at else None, "created_at": d.created_at.isoformat() if d.created_at else None,
           "counts": {"findings": len(d.findings or []), "new": sum(1 for f in d.findings or [] if f.get("new")), "dates": len(d.events or []), "open_conflicts": sum(1 for c in d.conflicts or [] if not c.get("decision"))}}
    if full: out.update(findings=d.findings or [], events=d.events or [], conflicts=d.conflicts or [])
    return out
def _clean_name(n): return re.sub(r"[^\w .()&,+-]", "_", re.sub(r"[\x00-\x1f\\/]+", " ", n or "")).strip(" .")[:140] or "document"


@router.get("/api/opportunities/{oid}/attachments")
def listing(oid: str, request: Request):
    _need(); u = _M().gu(request); se = _M().SessionLocal()
    from app.database import OppDocument
    try:
        _opp(se, oid, u["company_id"])
        return [_d(d, True) for d in se.query(OppDocument).filter(OppDocument.company_id == u["company_id"], OppDocument.opportunity_id == oid).order_by(OppDocument.created_at).all()]
    finally: se.close()


@router.post("/api/opportunities/{oid}/attachments")
async def upload(oid: str, request: Request, name: str = ""):
    """The body is the file itself. It is counted as it arrives and refused at the limit, whatever the headers claim."""
    _need(); u = _M().gu(request)
    def check():
        se = _M().SessionLocal()
        from app.database import OppDocument
        from sqlalchemy import func
        try:
            _opp(se, oid, u["company_id"]); q = se.query(func.count(OppDocument.id)).filter(OppDocument.company_id == u["company_id"], OppDocument.opportunity_id == oid).scalar(); b = se.query(func.coalesce(func.sum(OppDocument.size), 0)).filter(OppDocument.company_id == u["company_id"]).scalar()
            if q >= AT.MAX_FILES: raise HTTPException(400, f"An opportunity can hold {AT.MAX_FILES} documents. Remove one first.")
            return int(b)
        finally: se.close()
    used = await run_in_threadpool(check)
    try: said = int(request.headers.get("content-length") or 0)
    except ValueError: said = 0
    if said > AT.MAX_BYTES: raise HTTPException(413, "Files can be up to 15 MB")
    buf = bytearray()
    async for c in request.stream():
        buf += c
        if len(buf) > AT.MAX_BYTES: raise HTTPException(413, "Files can be up to 15 MB")
    data = bytes(buf)
    if not data: raise HTTPException(400, "The file is empty")
    if used + len(data) > AT.MAX_COMPANY_BYTES: raise HTTPException(400, "Your company's space for attached documents is full. Remove some first.")
    nm = _clean_name(name); kind, why = AT.sniff(nm, data)
    if not kind: raise HTTPException(415, why)
    return await run_in_threadpool(_store, u, oid, nm, kind, data)


def _store(u, oid, nm, kind, data):
    from app.database import OppDocument
    M = _M(); se = M.SessionLocal()
    try:
        o = _opp(se, oid, u["company_id"]); h = hashlib.sha256(data).hexdigest()
        ex = se.query(OppDocument).filter(OppDocument.company_id == u["company_id"], OppDocument.opportunity_id == oid, OppDocument.sha256 == h).first()
        if ex: return {**_d(ex, True), "existing": True}
        od = M.o2d(o); notice = M.notice_texts(se, [o])[o.id] or o.scope or ""; se.rollback()
        r = AT.analyze(nm, kind, data, od, notice)
        if r["detail"].pop("busy", False): raise HTTPException(503, "Other documents are being read. Try again in a moment.")
        d = OppDocument(id="od-" + uuid.uuid4().hex[:16], company_id=u["company_id"], opportunity_id=oid, name=nm, kind=r["kind"], file_type=kind, size=len(data), sha256=h, data=data, status=r["status"], detail=r["detail"], pages=r["pages"], findings=r["findings"], events=r["events"], conflicts=r["conflicts"])
        se.add(d); se.commit(); return _d(d, True)
    finally: se.close()


class Decide(BaseModel):
    decision: str; note: str = ""


@router.post("/api/attachments/{did}/conflicts/{cid}")
def decide(did: str, cid: str, d: Decide, request: Request):
    _need(); u = _M().gu(request); se = _M().SessionLocal()
    try:
        x = _own(se, did, u["company_id"])
        if d.decision not in ("notice", "document", "asked", ""): raise HTTPException(400, "Choose the notice, the document, or that you asked the buyer")
        cs = [dict(c) for c in x.conflicts or []]; c = next((c for c in cs if c["id"] == cid), None)
        if not c: raise HTTPException(404, "That difference is no longer there")
        c.update(decision=d.decision, note=d.note.strip()[:300], decided_at=datetime.utcnow().isoformat(timespec="seconds"), decided_by=u.get("user_id") or u.get("sub") or ""); x.conflicts = cs; se.commit(); return _d(x, True)
    finally: se.close()


class Reviewed(BaseModel):
    reviewed: bool


@router.post("/api/attachments/{did}/reviewed")
def reviewed(did: str, d: Reviewed, request: Request):
    """A person says they read it. This is separate from what the software could read."""
    _need(); u = _M().gu(request); se = _M().SessionLocal()
    try: x = _own(se, did, u["company_id"]); x.reviewed_at = datetime.utcnow() if d.reviewed else None; se.commit(); return _d(x, True)
    finally: se.close()


@router.get("/api/attachments/{did}/text")
def text(did: str, request: Request, page: int = 1):
    _need(); u = _M().gu(request); se = _M().SessionLocal()
    try:
        x = _own(se, did, u["company_id"]); p = next((p for p in x.pages or [] if p["n"] == page), None)
        if not p: raise HTTPException(404, "No text for that page")
        return {"page": page, "text": p["text"][:60000], "pages": [q["n"] for q in x.pages or []]}
    finally: se.close()


@router.get("/api/attachments/{did}/file")
def download(did: str, request: Request):
    _need(); u = _M().gu(request); se = _M().SessionLocal()
    try:
        x = _own(se, did, u["company_id"]); nm = x.name.encode("ascii", "replace").decode().replace('"', "_").replace("?", "_")
        return Response(bytes(x.data or b""), media_type="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{nm}"', "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox; default-src 'none'", "Cache-Control": "private, no-store"})
    finally: se.close()


@router.delete("/api/attachments/{did}")
def remove(did: str, request: Request):
    _need(); u = _M().gu(request); se = _M().SessionLocal()
    try: x = _own(se, did, u["company_id"]); se.delete(x); se.commit(); return {"ok": True}
    finally: se.close()


def open_conflicts(se, company_id, oid):
    """For proposal readiness: differences nobody has settled, and documents nobody has read."""
    if not AT.on(): return [], []
    from app.database import OppDocument
    rows = se.query(OppDocument.id, OppDocument.name, OppDocument.conflicts, OppDocument.status, OppDocument.reviewed_at, OppDocument.detail).filter(OppDocument.company_id == company_id, OppDocument.opportunity_id == oid).all()
    return ([{"doc": n, "id": i, **c} for i, n, cs, *_ in rows for c in cs or [] if not c.get("decision")], [{"id": i, "name": n, "status": s} for i, n, _, s, rv, _d_ in rows if not rv and s != "read"])
