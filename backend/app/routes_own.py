"""Opportunities a contractor added themselves (by hand, from a file or a forwarded email): correct the details, or record
an amendment. SAM.gov records are never edited here; they change only when SAM.gov does. Every earlier value is kept."""
import re
from datetime import datetime, date, time as dtime
from typing import Optional
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel

router = APIRouter()
ZONES = {"ET": "America/New_York", "CT": "America/Chicago", "MT": "America/Denver", "AZ": "America/Phoenix", "PT": "America/Los_Angeles", "AK": "America/Anchorage", "HI": "Pacific/Honolulu", "PR": "America/Puerto_Rico", "GU": "Pacific/Guam"}


def raw_deadline(due, hm, zone):
    """The deadline in the same form SAM.gov publishes it. No zone given means no offset, and the app then says so."""
    if not (due and hm): return ""
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hm): raise HTTPException(400, "The due time must look like 14:00")
    try: d = date.fromisoformat(due)
    except ValueError: raise HTTPException(400, "The due date must be a real date")
    if not zone: return f"{due}T{hm}:00"
    if zone not in ZONES: raise HTTPException(400, "Unknown time zone")
    o = datetime.combine(d, dtime.fromisoformat(hm), ZoneInfo(ZONES[zone])).strftime("%z")
    return f"{due}T{hm}:00{o[:3]}:{o[3:]}"


class OwnEdit(BaseModel):
    kind: str = "correction"                      # correction | amendment
    title: Optional[str] = None; agency: Optional[str] = None; due_date: Optional[str] = None; due_time: Optional[str] = None; due_zone: Optional[str] = None
    location: Optional[str] = None; set_aside: Optional[str] = None; naics: Optional[str] = None; sol_number: Optional[str] = None
    scope: Optional[str] = None; add_text: Optional[str] = None; amendment_no: Optional[str] = None


@router.put("/api/opportunities/{oid}/details")
def own_details(oid: str, d: OwnEdit, request: Request):
    from app import main as M
    from app.database import SessionLocal, Opportunity
    u = M.gu(request); se = SessionLocal()
    try:
        o = se.query(Opportunity).filter(Opportunity.id == oid, Opportunity.company_id == u["company_id"]).first()
        if not o: raise HTTPException(404)
        if o.source == "sam.gov" or (o.sam_notice_id and o.source != "email"): raise HTTPException(400, "This record comes from SAM.gov. It updates when SAM.gov does.")
        if d.kind not in ("correction", "amendment"): raise HTTPException(400, "Choose a correction or an amendment")
        no = re.sub(r"\D", "", d.amendment_no or "")[:4]
        if d.kind == "amendment" and not no: raise HTTPException(400, "Enter the amendment number, for example 0001")
        now = datetime.utcnow().isoformat(timespec="seconds"); before = {"due_date": o.due_date or "", "raw": o.response_deadline_raw or "", "scope": o.scope or "", "title": o.title or "", "set_aside": o.set_aside or ""}
        vs = list(o.versions or [])
        if not vs: vs.append({"sam_type": "As first entered", "sam_posted_date": str(o.created_at or now)[:10], "due_date": o.due_date or "", "by": "you", "before": None})
        if d.title is not None:
            if not d.title.strip(): raise HTTPException(400, "A title is needed")
            o.title = d.title.strip()[:300]
        if d.agency is not None: o.agency = d.agency.strip()[:200]
        if d.location is not None:
            st = d.location.strip().upper()[:2]; o.location = st; o.pop_state = st or None
        if d.set_aside is not None: o.set_aside = d.set_aside.strip()[:120]
        if d.naics is not None: o.naics = re.sub(r"\D", "", d.naics)[:6]
        if d.sol_number is not None: o.sam_sol_number = d.sol_number.strip()[:60] or None
        if d.due_date is not None:
            if d.due_date:
                try: date.fromisoformat(d.due_date)
                except ValueError: raise HTTPException(400, "The due date must be a real date")
            o.due_date = d.due_date or ""; o.response_deadline_raw = raw_deadline(d.due_date, d.due_time or "", d.due_zone or "") or None
        field = "description_text" if (o.description_text or "").strip() else "scope"
        if d.scope is not None: setattr(o, field, d.scope.strip()[:60000])
        if (d.add_text or "").strip() or d.kind == "amendment":
            head = f"Amendment {int(no):04d} is issued." if no else ""
            setattr(o, field, ((getattr(o, field) or "").rstrip() + ("\n\n" if getattr(o, field) else "") + " ".join(x for x in (head, (d.add_text or "").strip()) if x))[:60000])
        vs.append({"sam_type": f"Amendment {int(no):04d}, entered by you" if d.kind == "amendment" else "Corrected by you", "sam_posted_date": now[:10], "at": now, "due_date": o.due_date or "", "by": "you", "before": before})
        o.versions = vs[-30:]; se.commit()
        return {"ok": True, "id": o.id, "due_date": o.due_date, "response_deadline_raw": o.response_deadline_raw or ""}
    finally: se.close()
