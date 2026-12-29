"""Customer email gateway. Every customer email goes through send_customer(); admin alerts do not (see sync.alert).

CUSTOMER_EMAIL_MODE (default "off"):
  off   nothing is sent to anyone; each attempt is logged as suppressed_off
  test  only addresses in CUSTOMER_EMAIL_TEST_ADDRESSES receive mail; all others are logged as suppressed
  on    normal delivery
Admin test sends (test=True) only ever go to CUSTOMER_EMAIL_TEST_ADDRESSES, whatever the mode.

Every attempt is written to email_log with a masked recipient. A rejected or failed send raises an admin alert.
This module never raises: email trouble must not interrupt contract synchronization.
"""
import os, uuid, hmac, hashlib, base64, time
from datetime import datetime
import httpx
from app.database import SessionLocal, EmailLog

MODES = ("off", "test", "on")

def mode():
    m = (os.environ.get("CUSTOMER_EMAIL_MODE") or "off").strip().lower()
    return m if m in MODES else "off"

def test_addresses():
    return {a.strip().lower() for a in (os.environ.get("CUSTOMER_EMAIL_TEST_ADDRESSES") or "").split(",") if a.strip()}

def sender():
    return os.environ.get("NOTIFY_FROM", "ConstructBid AI <onboarding@resend.dev>")

def reply_to():
    return os.environ.get("SUPPORT_EMAIL", "")

def mask(e):
    e = (e or "").strip()
    if "@" not in e: return ""
    u, d = e.split("@", 1)
    return (u[:2] + "***@" + d) if u else "***@" + d

def reset_email_allowed():
    """Password reset emails the account owner asked for may go out while customer email is off or in test mode.
    Off unless RESET_EMAIL_WHEN_OFF=1, so a release can never start sending mail by itself."""
    return os.environ.get("RESET_EMAIL_WHEN_OFF", "0") == "1"

def decide(to, test=False, requested_reset=False):
    """Returns None to send, or the suppression status. requested_reset: only the forgot-password endpoint sets it."""
    to = (to or "").strip().lower()
    if not to or "@" not in to: return "no_address"
    if test: return None if to in test_addresses() else "suppressed_not_test_address"
    if requested_reset and reset_email_allowed(): return None
    m = mode()
    if m == "off": return "suppressed_off"
    if m == "test" and to not in test_addresses(): return "suppressed_not_test_address"
    return None

def _log(se, **kw):
    row = EmailLog(id=uuid.uuid4().hex[:16], mode=mode(), created_at=datetime.utcnow(), updated_at=datetime.utcnow(), **kw)
    se.add(row); se.commit(); return row

async def _alert(kind, msg):
    from app import sync as SYNC
    se = SessionLocal()
    try: await SYNC.alert(se, kind, msg)
    except Exception: pass
    finally: se.close()

UNSUB_KINDS = ("notification", "digest", "weekly")
PUBLIC_BASE = "https://constructbidai.com"

def unsub_sig(company_id, kind):
    key = (os.environ.get("JWT_SECRET") or "dev").encode()
    return hmac.new(key, f"unsub:{company_id}:{kind}".encode(), hashlib.sha256).hexdigest()[:32]

def unsubscribe_url(company_id, kind):
    if not company_id or kind not in UNSUB_KINDS: return None
    base = os.environ.get("PUBLIC_BASE_URL", PUBLIC_BASE).rstrip("/")
    return f"{base}/email/unsubscribe?c={company_id}&k={kind}&s={unsub_sig(company_id, kind)}"

def unsub_headers(company_id, kind):
    u = unsubscribe_url(company_id, kind)
    return {"List-Unsubscribe": f"<{u}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"} if u else None

async def send_customer(kind, to, subject, html, text=None, company_id=None, test=False, is_test=False, headers=None, requested_reset=False):
    """Send (or suppress) one customer email. Returns the logged status.
    test=True: admin test send, approved test addresses only. is_test (implied by test): logged as a test so it never
    counts toward digest or weekly-report scheduling."""
    is_test = bool(is_test or test)
    from app import sync as SYNC
    status = decide(to, test, requested_reset=requested_reset and kind == "password_reset")
    se = SessionLocal()
    try:
        if status:
            _log(se, is_test=is_test, kind=kind, company_id=company_id, to_masked=mask(to), subject=subject[:200], status=status)
            return status
        key = os.environ.get("RESEND_API_KEY", "")
        if not key:
            _log(se, is_test=is_test, kind=kind, company_id=company_id, to_masked=mask(to), subject=subject[:200], status="no_key")
            await _alert("email_failed", f"A {kind} email could not be sent: no email key is configured.")
            return "no_key"
        body = {"from": sender(), "to": [to.strip()], "subject": subject, "html": html}
        if text: body["text"] = text
        if reply_to(): body["reply_to"] = reply_to()
        if headers: body["headers"] = headers
        try:
            async with httpx.AsyncClient(timeout=20) as c:
                r = await c.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, json=body)
        except Exception as e:
            _log(se, is_test=is_test, kind=kind, company_id=company_id, to_masked=mask(to), subject=subject[:200], status="error", detail=SYNC.redact(f"{type(e).__name__}: {e}")[:300])
            await _alert("email_failed", f"A {kind} email could not be sent ({type(e).__name__}). Customer emails may not be delivered.")
            return "error"
        if r.status_code < 300:
            pid = None
            try: pid = (r.json() or {}).get("id")
            except Exception: pass
            _log(se, is_test=is_test, kind=kind, company_id=company_id, to_masked=mask(to), subject=subject[:200], status="sent", provider_id=pid)
            return "sent"
        try: detail = (r.json() or {}).get("message", "")
        except Exception: detail = r.text[:200]
        _log(se, is_test=is_test, kind=kind, company_id=company_id, to_masked=mask(to), subject=subject[:200], status="rejected", detail=SYNC.redact(f"HTTP {r.status_code}: {detail}")[:300])
        print(f"[EMAIL] Resend rejected a {kind} email: HTTP {r.status_code} {SYNC.redact(detail)}")
        await _alert("email_rejected", f"A {kind} email was rejected by Resend (HTTP {r.status_code}): {detail}. Customer emails are not being delivered.")
        return "rejected"
    except Exception as e:
        print(f"[EMAIL] gateway error: {type(e).__name__}")
        return "error"
    finally:
        se.close()

# ---------- Resend delivery webhooks (bounces, complaints, delays) ----------
WEBHOOK_EVENTS = ["email.sent", "email.delivered", "email.delivery_delayed", "email.bounced", "email.complained", "email.failed"]
_wh = {"secret": "", "at": 0.0}

async def _resend(method, path, **kw):
    key = os.environ.get("RESEND_API_KEY", "")
    async with httpx.AsyncClient(base_url="https://api.resend.com", timeout=15, headers={"Authorization": f"Bearer {key}"}) as c:
        return await c.request(method, path, **kw)

async def webhook_secret():
    """RESEND_WEBHOOK_SECRET if set; otherwise read from Resend for this environment's RESEND_WEBHOOK_URL (cached 10 minutes).
    The secret is never logged or returned by any endpoint."""
    if os.environ.get("RESEND_WEBHOOK_SECRET"): return os.environ["RESEND_WEBHOOK_SECRET"]
    url = os.environ.get("RESEND_WEBHOOK_URL", "")
    if not url or not os.environ.get("RESEND_API_KEY"): return ""
    if _wh["secret"] and time.time() - _wh["at"] < 600: return _wh["secret"]
    try:
        r = await _resend("GET", "/webhooks")
        for w in (r.json() or {}).get("data", []) if r.status_code == 200 else []:
            if w.get("endpoint") == url:
                sec = w.get("signing_secret")
                if not sec:
                    d = await _resend("GET", f"/webhooks/{w['id']}"); sec = (d.json() or {}).get("signing_secret") if d.status_code == 200 else ""
                if sec: _wh.update(secret=sec, at=time.time())
                return sec or ""
    except Exception:
        pass
    return _wh["secret"]

async def ensure_webhook():
    """Create this environment's webhook in Resend if it doesn't exist yet."""
    url = os.environ.get("RESEND_WEBHOOK_URL", "")
    if not url or not os.environ.get("RESEND_API_KEY") or os.environ.get("RESEND_WEBHOOK_SECRET"): return None
    r = await _resend("GET", "/webhooks")
    if r.status_code != 200: print(f"[EMAIL] webhook list: HTTP {r.status_code}"); return None
    if any(w.get("endpoint") == url for w in (r.json() or {}).get("data", [])): print("[EMAIL] webhook already registered"); return "exists"
    c = await _resend("POST", "/webhooks", json={"endpoint": url, "events": WEBHOOK_EVENTS})
    if c.status_code >= 300:   # older accounts may not offer every event type
        c = await _resend("POST", "/webhooks", json={"endpoint": url, "events": [e for e in WEBHOOK_EVENTS if e != "email.failed"]})
    print(f"[EMAIL] webhook registered: HTTP {c.status_code}")
    if c.status_code < 300 and (c.json() or {}).get("signing_secret"): _wh.update(secret=c.json()["signing_secret"], at=time.time())
    return "created" if c.status_code < 300 else None

def verify_webhook(secret, msg_id, ts, sig_header, body: bytes, tolerance=300):
    """Svix-style signature used by Resend webhooks."""
    if not (secret and msg_id and ts and sig_header): return False
    try:
        if abs(time.time() - int(ts)) > tolerance: return False
        key = base64.b64decode(secret.split("_", 1)[1] if secret.startswith("whsec_") else secret)
        expected = base64.b64encode(hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
        return any(hmac.compare_digest(expected, s.split(",", 1)[1]) for s in sig_header.split() if "," in s)
    except Exception:
        return False

WEBHOOK_STATUS = {"email.delivered": "delivered", "email.bounced": "bounced", "email.complained": "complained",
                  "email.delivery_delayed": "delayed", "email.failed": "failed"}

OUTAGE_DAYS = 30

def _event_time(event):
    for v in (event.get("created_at"), (event.get("data") or {}).get("created_at")):
        try:
            if v: return datetime.fromisoformat(str(v).replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError: pass
    return datetime.utcnow()

def apply_outage_extension(se, company_id, delivered_at):
    """Confirmed delivery of the outage-credit email: complimentary access runs at least OUTAGE_DAYS from delivery.
    The existing end date is the floor (never shortened). Applied once per account, however many events arrive."""
    from app.database import OutageCredit, CompanyAccess
    from datetime import timedelta
    oc = se.get(OutageCredit, company_id)
    if oc is None or oc.delivered_at is not None: return None          # unknown, or already applied: no repeat
    ca = se.get(CompanyAccess, company_id)
    oc.delivered_at = delivered_at; oc.status = "delivered"; oc.updated_at = datetime.utcnow()
    if ca is None or not ca.complimentary:
        se.commit(); return "no_complimentary_record"
    target = delivered_at + timedelta(days=OUTAGE_DAYS)
    oc.extended_from = ca.expires_at
    if ca.expires_at is not None and ca.expires_at < target:            # None = no end date already; nothing to extend
        ca.expires_at = target; ca.updated_at = datetime.utcnow()
    oc.extended_to = ca.expires_at
    se.commit(); return "extended" if oc.extended_to != oc.extended_from else "kept"

async def handle_webhook(event, event_id=None):
    from app.database import WebhookEvent, OutageCredit
    t = event.get("type", ""); data = event.get("data") or {}
    se = SessionLocal()
    try:
        if event_id:
            if se.get(WebhookEvent, event_id): return "duplicate"
            se.add(WebhookEvent(id=event_id, type=t[:60])); se.commit()
        st = WEBHOOK_STATUS.get(t)
        if not st: return "ignored"
        row = se.query(EmailLog).filter(EmailLog.provider_id == data.get("email_id")).first() if data.get("email_id") else None
        if row:
            if not (row.status == "delivered" and st == "delayed"):          # a late "delayed" never overwrites "delivered"
                row.status = st; row.updated_at = datetime.utcnow()
            if st in ("bounced", "failed", "complained"):
                b = data.get("bounce") or {}
                row.detail = (str(b.get("type") or "") + " " + str(b.get("message") or b.get("subType") or "")).strip()[:300]
            se.commit()
        outcome = st
        if row and row.kind == "outage_credit" and row.company_id:
            counts = (not row.is_test) or os.environ.get("OUTAGE_CREDIT_TEST_EXTENDS") == "1"   # staging can exercise the path
            oc = se.get(OutageCredit, row.company_id)
            if counts and oc and oc.provider_id == row.provider_id:
                if st == "delivered":
                    r = apply_outage_extension(se, row.company_id, _event_time(event))
                    outcome = f"delivered:{r}" if r else "delivered:already_applied"
                elif st in ("bounced", "failed", "complained") and oc.delivered_at is None:
                    oc.status = st; oc.updated_at = datetime.utcnow(); se.commit()
                    await _alert("outage_credit_undelivered", f"The outage-credit email for {row.company_id} {st} ({row.detail or 'no detail'}). Their complimentary access was not extended; the current end date stands.")
        if st in ("bounced", "failed", "complained"):
            kind = row.kind if row else "customer"
            await _alert("email_" + st, f"A {kind} email {st} (recipient {row.to_masked if row else 'unknown'}). Check the email log in the admin view.")
        return outcome
    finally:
        se.close()
