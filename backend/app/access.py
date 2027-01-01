"""Who gets what. One place for subscription and complimentary-access rules.

Active access: a paid plan, a trial that hasn't ended, or admin-granted complimentary access.
Without active access an account keeps everything it already has (profile, saved opportunities, notes,
statuses, checklists, documents) and can still view and edit it, but it gets no new matches, no
notifications or digests, and no premium features until it subscribes or is reactivated.
"""
import re
from datetime import datetime
from sqlalchemy.orm import object_session
from app.database import CompanyAccess

TRIAL_ENDED_MSG = "Your time to look around has ended. Your saved work is still here. Standard pricing isn't final yet: write to support@constructbidai.com to keep going."

# Premium endpoints: finding new contracts, AI, and market research. Everything else (viewing and editing existing
# work, billing, profile, team, documents) stays available so nobody loses access to their own data.
PREMIUM = [
    ("POST", r"^/api/sam-refresh$"), ("POST", r"^/api/ask-ai$"), ("POST", r"^/api/proposal$"), ("POST", r"^/api/field-report$"),
    ("POST", r"^/api/opportunities/[^/]+/analyze$"), ("GET", r"^/api/recompetes$"), ("GET", r"^/api/competition/[^/]+$"),
    ("POST", r"^/api/award-history$"), ("POST", r"^/api/parse-voice-profile$"), ("GET", r"^/api/capability-statement$"),
    ("POST", r"^/api/test-notification$"),
]
_PREMIUM = [(m, re.compile(p)) for m, p in PREMIUM]

def is_premium_path(method, path):
    return any(method == m and rx.match(path) for m, rx in _PREMIUM)

def complimentary(se, company_id):
    if not se or not company_id: return None
    return se.get(CompanyAccess, company_id)

def access_state(c, se=None):
    """{'active': bool, 'reason': 'complimentary'|'paid'|'trial'|'trial_expired'|'cancelled'|'expired'|...}"""
    if c is None: return {"active": False, "reason": "no_company"}
    se = se or object_session(c)
    ca = complimentary(se, c.id)
    if ca and ca.complimentary and (ca.expires_at is None or datetime.utcnow() < ca.expires_at):
        return {"active": True, "reason": "complimentary", "note": ca.note or "", "expires_at": ca.expires_at.isoformat() if ca.expires_at else None}
    s = c.plan_status or "trial"
    if s == "active": return {"active": True, "reason": "paid"}
    if s == "past_due": return {"active": True, "reason": "past_due"}   # Stripe is retrying the payment; access continues until it gives up
    if s == "trial":
        if c.trial_ends_at and datetime.utcnow() >= c.trial_ends_at:
            return {"active": False, "reason": "trial_expired", "ended_at": c.trial_ends_at.isoformat()}
        return {"active": True, "reason": "trial"}
    return {"active": False, "reason": s}

def has_access(c, se=None):
    return access_state(c, se)["active"]
