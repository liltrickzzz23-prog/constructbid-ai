"""PILOT_MODE=1 turns a separate, empty copy of the app into an invitation-only pilot site. Off everywhere else.

The app refuses to start as a pilot while anything that must stay off is configured, so a copied setting can't switch on paid AI, live
payments or customer email by accident. Nobody can sign up: scripts/pilot_admin.py adds and removes companies."""
import os
from fastapi import HTTPException

NOTE = "ConstructBid pilot. Free, by invitation. Check every proposal against the full solicitation before you send it. Don't upload anything marked CUI, classified or export-controlled."


def on(): return os.environ.get("PILOT_MODE") == "1"


def problems(env=None):
    e = os.environ if env is None else env; out = []
    if e.get("ANTHROPIC_API_KEY") or e.get("OPENAI_API_KEY"): out.append("a paid AI key is set")
    if e.get("STRIPE_SECRET_KEY") or e.get("STRIPE_WEBHOOK_SECRET"): out.append("Stripe is configured")
    if (e.get("CUSTOMER_EMAIL_MODE") or "").strip().lower() != "off": out.append("CUSTOMER_EMAIL_MODE is not off")
    if e.get("COPY_TARGET_IS_PREVIEW") or e.get("COPY_SOURCE_URL") or e.get("PREVIEW_PASSWORD"): out.append("this copy is set up as staging")
    if len(e.get("JWT_SECRET") or "") < 32: out.append("JWT_SECRET is missing or shorter than 32 characters")
    if not (e.get("DATABASE_URL") or ""): out.append("no database is set")
    return out


def check_start():
    if not on(): return
    p = problems()
    if p: raise RuntimeError("Pilot site won't start: " + "; ".join(p) + ".")


def no_signup():
    if on(): raise HTTPException(403, "This pilot is by invitation. Ask Mac for an account.")


def banner(html):
    if not on(): return html
    b = f'<div role="note" style="background:#7a4a00;color:#fff;font:13px/1.45 system-ui,sans-serif;padding:8px 16px;text-align:center">{NOTE}</div>'
    i = html.find("<body"); j = html.find(">", i) + 1 if i >= 0 else 0
    return html[:j] + b + html[j:] if j else html
