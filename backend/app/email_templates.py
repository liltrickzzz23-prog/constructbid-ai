"""Customer email templates. Real data only: nothing here invents figures, scores or outcomes."""
from html import escape
from datetime import datetime, date

from app import links as LINKS, fit as FIT
APP_URL = "https://constructbidai.com/dashboard"      # plain dashboard; per-company links come from app.links

# Redesign palette (app_ui tokens), light theme only: email clients ignore CSS variables.
C = {"bg": "#F4F3EF", "surf": "#FFFFFF", "surf2": "#FAF9F6", "line": "#E2E0DA", "text": "#15171B", "muted": "#5E636B",
     "brand": "#C2410C", "brand_soft": "#FBEBE2", "mark": "#EA580C", "dark": "#16191E", "urgent": "#B42318",
     "urgent_soft": "#FDECEA", "good": "#17784A", "good_soft": "#E7F3EC", "warn": "#8A5A00", "warn_soft": "#FBF1DC", "chip": "#F0EEE8"}
FONT = "'Inter','Segoe UI',Helvetica,Arial,sans-serif"; DISPLAY = "'Archivo','Inter','Segoe UI',Helvetica,Arial,sans-serif"

def opp_url(o, cid=None):
    return LINKS.opp_link(cid, o)

def dash_url():
    return LINKS.dashboard_url()

def _agency(a):
    parts = [p.strip() for p in (a or "").split(".") if p.strip()]
    return parts[-1].title() if parts else ""

def _days_left(d):
    try: return (datetime.strptime(d[:10], "%Y-%m-%d").date() - date.today()).days
    except (ValueError, TypeError): return None

def _due(d):
    if not d: return "Deadline not listed"
    n = _days_left(d)
    try: when = datetime.strptime(d[:10], "%Y-%m-%d").strftime("%b %-d, %Y")
    except ValueError: return f"Due {d}"
    if n is None: return f"Due {when}"
    return f"Due {when}" + (f" · {n} days left" if n > 1 else " · tomorrow" if n == 1 else " · today" if n == 0 else " · closed")

def _chip(text, fg, bg):
    return (f'<span style="display:inline-block;margin:0 6px 6px 0;padding:3px 9px;border-radius:999px;background:{bg};color:{fg};'
            f'font-size:12px;line-height:18px;font-family:{FONT};white-space:nowrap">{escape(text)}</span>')

def trade_word(o):
    """How closely the work matches, in words. A bare number out of 100 reads like a chance of winning, which it isn't."""
    s = ((o.get("rec") or {}).get("trade") or {}).get("score"); s = o.get("score") if s is None else s; s = s or 0
    return "Direct match" if s >= 90 else "Close match" if s >= 75 else "Partial match" if s >= 45 else "Weak match"

def opp_card(o, company=None):
    company = company or {}; cid = company.get("id")
    a = FIT.assess(o, company)
    n = _days_left(o.get("due_date") or "")
    due_fg, due_bg = (C["urgent"], C["urgent_soft"]) if n is not None and 0 <= n <= 7 else (C["text"], C["chip"])
    chips = _chip(_due(o.get("due_date")), due_fg, due_bg)
    loc = (o.get("location") or "").strip()
    if loc: chips += _chip(FIT.state_name(loc), C["text"], C["chip"])
    sa = (o.get("set_aside") or "").strip()
    chips += _chip(sa if sa and sa.lower() not in ("none", "full & open") else "Full and open", C["text"], C["chip"])
    if (o.get("value") or 0) > 0: chips += _chip(f"Value ${o['value']/1e6:.1f}M" if o["value"] >= 1e6 else f"Value ${o['value']:,.0f}", C["text"], C["chip"])
    fg, bg = {"good": (C["good"], C["good_soft"]), "good_check": (C["good"], C["good_soft"]), "warn": (C["warn"], C["warn_soft"])}.get(a["tone"], (C["muted"], C["chip"]))
    score = (f'<td width="76" valign="top" align="right" style="padding:0 0 0 12px"><div style="display:inline-block;min-width:56px;padding:6px 8px;border-radius:8px;'
             f'background:{bg};color:{fg};text-align:center;font-family:{DISPLAY}"><div style="font-size:12.5px;font-weight:700;line-height:16px">{trade_word(o)}</div>'
             f'<div style="font-size:10px;line-height:13px;text-transform:uppercase;letter-spacing:.03em">{escape(a["short"])}</div></div></td>')
    def line(label, text, color):
        return (f'<div style="margin-top:4px;font-size:13px;line-height:19px;color:{C["muted"]};font-family:{FONT}"><strong style="color:{color}">{label}</strong> '
                f'{escape(text, quote=False)}</div>') if text else ""
    lines = (line("Why it fits:", FIT.sentence(a["why"]), C["text"]) + line("Watch for:", FIT.as_list(a["watch"]), C["warn"])
             + line("To check:", FIT.as_list(a["check"]), C["text"]))
    agency = _agency(o.get("agency"))
    url = escape(opp_url(o, cid))
    return (f'<tr><td style="padding:16px 0;border-top:1px solid {C["line"]}"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td valign="top"><a href="{url}" style="color:{C["text"]};text-decoration:none;font-family:{DISPLAY};font-size:16px;line-height:22px;font-weight:700">'
            f'{escape(_clean_title(o.get("title")))}</a>'
            + (f'<div style="font-size:13px;line-height:19px;color:{C["muted"]};font-family:{FONT};margin:2px 0 8px">{escape(agency)}</div>' if agency else '<div style="height:8px"></div>')
            + f'<div>{chips}</div>{lines}'
            f'<div style="margin-top:8px"><a href="{url}" style="color:{C["brand"]};font-size:13px;font-weight:600;text-decoration:none;font-family:{FONT}">View details &rarr;</a></div>'
            f'</td>{score}</tr></table></td></tr>')

def opp_list(opps, limit=10, company=None):
    rows = "".join(opp_card(o, company) for o in opps[:limit])
    more = (f'<p style="margin:12px 0 0;font-size:13px;color:{C["muted"]};font-family:{FONT}">Plus {len(opps) - limit} more in your dashboard.</p>'
            if len(opps) > limit else "")
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:12px">{rows}</table>{more}'

def layout(heading, intro_html, body_html, cta_label="Open ConstructBid AI", why="", cta_url=None, preheader="", unsubscribe_url=None, signature="", cid=None):
    settings_url = LINKS.settings_link(cid)
    import os
    ask = " Questions? Just reply to this email." if os.environ.get("SUPPORT_EMAIL") else ""
    unsub = (f' · <a href="{escape(unsubscribe_url)}" style="color:{C["muted"]};text-decoration:underline">Unsubscribe from these emails</a>' if unsubscribe_url else "")
    head = (f'<h1 style="margin:0 0 10px;font-family:{DISPLAY};font-size:22px;line-height:28px;font-weight:700;color:{C["text"]};letter-spacing:-.01em">{escape(heading)}</h1>'
            if heading else "")
    return f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light">
<style>@media (max-width:620px){{.wrap{{padding:12px 8px!important}}.pad{{padding:20px 18px!important}}h1{{font-size:20px!important;line-height:26px!important}}}}</style></head>
<body style="margin:0;padding:0;background:{C["bg"]}">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:{C["bg"]}">{escape(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{C["bg"]}"><tr><td class="wrap" align="center" style="padding:28px 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px">
<tr><td style="background:{C["dark"]};border-radius:12px 12px 0 0;padding:16px 24px">
<table role="presentation" cellpadding="0" cellspacing="0"><tr><td width="10" style="background:{C["mark"]};border-radius:3px;height:18px;line-height:18px">&nbsp;</td>
<td style="padding-left:10px;font-family:{DISPLAY};font-size:16px;font-weight:700;color:#FFFFFF;letter-spacing:-.01em">ConstructBid AI</td></tr></table></td></tr>
<tr><td class="pad" style="background:{C["surf"]};border:1px solid {C["line"]};border-top:0;border-radius:0 0 12px 12px;padding:28px 28px 30px">
{head}<div style="font-family:{FONT};font-size:15px;line-height:23px;color:{C["text"]}">{intro_html}</div>
{body_html}
<table role="presentation" cellpadding="0" cellspacing="0" style="margin-top:24px"><tr><td style="background:{C["brand"]};border-radius:8px">
<a href="{escape(cta_url or dash_url())}" style="display:inline-block;padding:12px 22px;font-family:{FONT};font-size:15px;font-weight:600;color:#FFFFFF;text-decoration:none">{escape(cta_label)}</a></td></tr></table>
{signature}
</td></tr>
<tr><td style="padding:16px 8px 0;font-family:{FONT};font-size:12px;line-height:18px;color:{C["muted"]}">{escape(why)}{" " if why else ""}<a href="{escape(settings_url)}" style="color:{C["muted"]};text-decoration:underline">Manage email settings</a>{unsub}.{ask}<br>ConstructBid AI · Federal contract discovery for contractors</td></tr>
</table></td></tr></table></body></html>'''

def _p(t): return f'<p style="margin:0 0 12px">{t}</p>'

TEST_TAG = "[Test preview] "

def _test_note(what):
    return (f'<div style="margin:0 0 14px;padding:10px 12px;border-radius:8px;background:{C["warn_soft"]};color:{C["warn"]};font-size:13px;line-height:19px">'
            f'<strong>Test preview.</strong> {what}</div>')

def _text_line(o, cid):
    return f"- {_clean_title(o.get('title'))} | {FIT.state_name(o.get('location')) or 'Location not listed'} | {_due(o.get('due_date'))} | {trade_word(o)}\n  {opp_url(o, cid)}"

def notification(company, opps, unsubscribe_url=None, test_preview=False):
    cn = company.get("name") or "your company"; cid = company.get("id")
    ordered = FIT.email_order(opps, company); n = len(ordered)
    strong = sum(1 for o in ordered if FIT.assess(o, company)["practical"])
    word = f"opportunit{'ies' if n != 1 else 'y'}"
    if test_preview:
        subject = f"{TEST_TAG}New-match alert for {cn}"
        intro = (_test_note("This uses your current top matches so you can see the format. A real alert lists only opportunities "
                            "added in the latest SAM.gov update, and only when there are new ones.")
                 + _p(f"{n} {word} from your dashboard, strongest practical fits first."))
        heading = f"New-match alert for {cn}"
    else:
        subject = f"{n} new contract{'s' if n != 1 else ''} worth a look for {cn}"
        intro = _p(f"The latest SAM.gov update added {n} {word} that match {escape(cn)}"
                   + (f", {strong} of them strong practical fits." if strong else ".")
                   + " Each card says why it matched and what to check before you bid.")
        heading = f"{n} new contract{'s' if n != 1 else ''} for {cn}"
    html = layout(heading, intro, opp_list(ordered, 10, company), "Review in your dashboard",
                  "You get these because new-match alerts are on.", preheader=_clean_title(ordered[0].get("title")) if ordered else "",
                  unsubscribe_url=unsubscribe_url, cid=cid)
    text = "\n".join(([TEST_TAG.strip(), ""] if test_preview else []) + [subject, ""] + [_text_line(o, cid) for o in ordered[:10]] + ["", dash_url()])
    return subject, html, text

def digest(company, opps, period_label, unsubscribe_url=None, test_preview=False):
    cn = company.get("name") or "your company"; cid = company.get("id")
    ordered = FIT.email_order(opps, company); n = len(ordered)
    word = f"match{'es' if n != 1 else ''}"
    if test_preview:
        subject = f"{TEST_TAG}{period_label} for {cn}"
        intro = (_test_note(f"This uses your highest-scoring open opportunities so you can see the format. A real {period_label.lower()} "
                            "lists only opportunities added since your last digest.")
                 + _p(f"{n} open {word}, strongest practical fits first."))
    else:
        subject = f"{period_label}: {n} new contract {word} for {cn}"
        intro = _p(f"{n} new {word} added to your dashboard since your last digest, strongest practical fits first.")
    html = layout(f"{period_label} for {cn}", intro, opp_list(ordered, 15, company), "Open your dashboard",
                  f"You get this because your digest is set to {period_label.split()[0].lower()}.", preheader=f"{n} {word}",
                  unsubscribe_url=unsubscribe_url, cid=cid)
    text = "\n".join(([TEST_TAG.strip(), ""] if test_preview else []) + [subject, ""] + [_text_line(o, cid) for o in ordered[:15]] + ["", dash_url()])
    return subject, html, text

def onboarding(company_name, user_name="", company_id=None):
    first = user_name.split()[0].title() if user_name.strip() else ""
    subject = "Welcome to ConstructBid AI"
    def step(num, title, body):
        return (f'<tr><td width="34" valign="top" style="padding:12px 0"><div style="width:26px;height:26px;border-radius:13px;background:{C["brand_soft"]};color:{C["brand"]};'
                f'font-family:{DISPLAY};font-weight:700;font-size:13px;line-height:26px;text-align:center">{num}</div></td>'
                f'<td style="padding:12px 0;font-family:{FONT};font-size:14px;line-height:21px;color:{C["text"]}"><strong>{title}</strong><br>'
                f'<span style="color:{C["muted"]}">{body}</span></td></tr>')
    steps = ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:6px">'
             + step(1, "Complete your company profile", "Your NAICS codes, services, certifications, bonding and service area decide which contracts you see and which come first.")
             + step(2, "Review your first matches", "ConstructBid AI checks SAM.gov every day. Each match shows why it fits, what to check first and the response deadline.")
             + step(3, "Choose your alerts", "In Settings, turn on new-match alerts and pick a daily or weekly digest so strong fits reach you before the deadline.")
             + "</table>")
    intro = _p(f"Hi {escape(first)}," if first else "Hello,") + _p(f"Your account for {escape(company_name or 'your company')} is ready. Three steps get you to your first worthwhile bid:")
    html = layout("Welcome to ConstructBid AI", intro, steps, "Set up your profile", "You're receiving this because you created a ConstructBid AI account.",
                  cta_url=LINKS.settings_link(company_id), preheader="Three steps to your first worthwhile bid", cid=company_id)
    text = f"Welcome to ConstructBid AI.\n\n1. Complete your company profile.\n2. Review your first matches.\n3. Choose your alerts in Settings.\n\n{LINKS.settings_link(company_id)}"
    return subject, html, text

def weekly(company, stats, unsubscribe_url=None, test_preview=False):
    cn = company.get("name") or "your company"; nw = stats["new_this_week"]; cid = company.get("id")
    subject = (TEST_TAG if test_preview else "") + f"Your week on ConstructBid AI: {nw} new match{'es' if nw != 1 else ''} for {cn}"
    pipe = f"${stats['pipeline_value']:,.0f}" if stats.get("pipeline_value") else "None entered"
    def tile(label, value):
        return (f'<td width="33%" valign="top" style="padding:6px"><div style="background:{C["surf2"]};border:1px solid {C["line"]};border-radius:10px;padding:12px">'
                f'<div style="font-family:{DISPLAY};font-size:22px;line-height:26px;font-weight:700;color:{C["text"]}">{value}</div>'
                f'<div style="font-family:{FONT};font-size:12px;line-height:16px;color:{C["muted"]};margin-top:2px">{label}</div></div></td>')
    grid = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:8px -6px 0">'
            f'<tr>{tile("New matches this week", nw)}{tile("Strong practical fits open", stats["strong_open"])}{tile("Due in the next 14 days", stats["due_14"])}</tr>'
            f'<tr>{tile("Pursuing", stats["pursuing"])}{tile("Bids submitted", stats["submitted"])}{tile("Your pipeline value", pipe)}</tr></table>')
    up = FIT.email_order(stats.get("upcoming") or [], company)
    soon = (f'<h2 style="margin:22px 0 0;font-family:{DISPLAY};font-size:16px;color:{C["text"]}">Coming due</h2>' + opp_list(up, 5, company)) if up else ""
    intro = ((_test_note("These are your real numbers for the last 7 days. The real report arrives on Mondays.") if test_preview else "")
             + _p("Your last 7 days at a glance. Pipeline value counts only values you entered on opportunities you're pursuing or have bid."))
    html = layout(f"Weekly report for {cn}", intro, grid + soon, "Open your dashboard", "You get this because weekly reports are on.",
                  preheader=f"{nw} new matches, {stats['due_14']} due in two weeks", unsubscribe_url=unsubscribe_url, cid=cid)
    text = (f"{subject}\nNew matches: {nw}\nStrong fits open: {stats['strong_open']}\nDue in 14 days: {stats['due_14']}\n"
            f"Pursuing: {stats['pursuing']}\nSubmitted: {stats['submitted']}\nPipeline: {pipe}\n\n{dash_url()}")
    return subject, html, text

# ---------- Outage-credit recovery email ----------
import re as _re
OUTAGE_START = date(2026, 7, 10)      # last day of normal SAM.gov matching across the platform (verified from match history)

def _clean_title(t, limit=90):
    t = _re.sub(r"^[A-Z0-9]{4}--\s*", "", (t or "").strip()); t = _re.sub(r"\s+", " ", t)
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0].rstrip(" -:,(") + "…"

def readable_title(t):
    return not _re.search(r"\w\?\w|\ufffd", t or "")      # skip titles garbled in SAM.gov's file

def _short_date(d):
    try: return datetime.strptime(d[:10], "%Y-%m-%d").strftime("%b %-d, %Y")
    except (ValueError, TypeError): return d or ""

def outage_situation(signed_up, trial_end, first_match):
    """during: the outage cut into an active trial; ended_before: the trial ended before the outage;
    signed_up_during: signed up while discovery was down and never got a match."""
    if first_match is None and signed_up >= OUTAGE_START: return "signed_up_during"
    if trial_end < OUTAGE_START: return "ended_before"
    return "during"

def outage_credit(company, user_name, facts):
    cn = company.get("name") or "your company"; cid = company.get("id"); first = (user_name or "").split()[0].title() if (user_name or "").strip() else ""
    hi = f"Hi {escape(first)}," if first else "Hello,"
    sit = facts["situation"]
    if sit == "signed_up_during":
        subject = "Your ConstructBid AI matches are finally here"
        opening = (f"I owe you an apology. When you signed up on {facts['signed_up']:%B %-d}, ConstructBid AI had stopped finding new "
                   "federal contracts, so your trial ended without a single match. That shouldn't have happened, and it's on us.")
        fixed = "It's fixed, and your dashboard now has real matches."
    elif sit == "ended_before":
        subject = f"{cn}: 30 days of ConstructBid AI on us"
        opening = (f"Since your trial ended in {facts['trial_end']:%B}, ConstructBid AI went through a rough stretch: for several months "
                   "this year it stopped finding new federal contracts for our customers. That was our failure, and I'm sorry.")
        fixed = "It's fixed, and I'd like you to see the difference. Your dashboard is up to date."
    else:
        fm = facts.get("first_match")
        when = (f"nothing reached your dashboard until {fm:%B %-d}, less than two weeks before your trial ended on {facts['trial_end']:%B %-d}"
                if fm and (facts["trial_end"] - fm).days <= 21 else f"new matches stopped reaching your dashboard after {OUTAGE_START:%B %-d}")
        subject = f"{cn}: your contract matches are current again"
        opening = f"I want to apologize. During your trial, ConstructBid AI didn't deliver the contract matches it should have: {when}. That's on us."
        fixed = "We've rebuilt how ConstructBid finds contracts, and your dashboard is current again."
    n, d14 = facts["open"], facts["due_14"]
    lead = (f"Right now {n} open opportunit{'ies' if n != 1 else 'y'} match {escape(cn)}" +
            (f", and {d14} close in the next two weeks." if d14 else ".") + (" A few worth a look:" if facts["top"] else ""))
    credit = ("To make up for it, your account has <strong>30 days of complimentary access, starting today</strong>. "
              "No card is needed and nothing will be charged. The exact end date is always shown at the top of your dashboard.")
    sign = f'<p style="margin:22px 0 0;font-family:{FONT};font-size:15px;line-height:22px;color:{C["text"]}">Mac Knight<br><span style="color:{C["muted"]}">Founder, ConstructBid AI</span></p>'
    cards = opp_list([dict(o) for o in facts["top"]], 3, company) if facts["top"] else ""
    body_top = f'<p style="margin:0 0 12px">{opening}</p><p style="margin:0 0 12px">{fixed} ConstructBid AI now checks SAM.gov for new contracts every day.</p><p style="margin:0">{lead}</p>'
    html = layout("", _p(hi) + body_top, cards + f'<p style="margin:18px 0 0;font-family:{FONT};font-size:15px;line-height:23px;color:{C["text"]}">{credit}</p>',
                  "Open your dashboard", "", preheader="30 days of complimentary access, starting today", signature=sign, cid=cid)
    strip = lambda h: _re.sub(r"<[^>]+>", "", h).replace("&amp;", "&")
    tops = "\n".join(f"- {_clean_title(o.get('title'))} (due {_short_date(o.get('due_date'))})" for o in facts["top"])
    text = (f"{strip(hi)}\n\n{strip(opening)}\n\n{strip(fixed)} ConstructBid AI now checks SAM.gov for new contracts every day.\n\n{strip(lead)}\n{tops}\n\n"
            f"Open your dashboard: {dash_url()}\n\n{strip(credit)}\n\nMac Knight\nFounder, ConstructBid AI")
    return subject, html, text


def _money(cents):
    try: return f"${int(cents) / 100:,.0f}" if int(cents) % 100 == 0 else f"${int(cents) / 100:,.2f}"
    except Exception: return ""


def subscription_started(company_name, amount_cents=None, company_id=None):
    """Acknowledgment after a paid subscription starts: plan terms, renewal and how to cancel (Virginia § 59.1-207.46)."""
    price = _money(amount_cents) if amount_cents else ""
    subject = "Your ConstructBid AI subscription is active"
    terms = (f"Your subscription{(' is ' + price + ' a month and') if price else ''} renews automatically every month until you cancel. "
             "You can cancel anytime online: sign in, open Settings and choose Manage billing. Cancelling stops future charges and you keep "
             "access until the end of the month you paid for. New subscribers can ask for a full refund of their first payment within 14 days.")
    intro = _p(f"Thanks for subscribing. {escape(company_name or 'Your company')} now has full access to ConstructBid AI.") + _p(escape(terms))
    html = layout("Your subscription is active", intro, "", "Open ConstructBid AI",
                  "You're receiving this because a subscription started on your ConstructBid AI account. Keep it for your records.",
                  cta_url=LINKS.settings_link(company_id), preheader="Your plan, renewal and how to cancel", cid=company_id)
    return subject, html, f"Your ConstructBid AI subscription is active.\n\n{terms}\n\n{LINKS.settings_link(company_id)}"


def subscription_cancelled(company_name, access_until=None, company_id=None):
    subject = "Your ConstructBid AI subscription is cancelled"
    until = f" You keep access until {escape(access_until)}." if access_until else ""
    intro = _p(f"Your subscription for {escape(company_name or 'your company')} is cancelled and you won't be charged again.{until}") + \
            _p("Your company profile and saved work stay in your account if you come back. To delete your account and data, reply to this email.")
    html = layout("Subscription cancelled", intro, "", "Open ConstructBid AI",
                  "You're receiving this because the subscription on your ConstructBid AI account was cancelled.",
                  cta_url=LINKS.settings_link(company_id), preheader="No further charges", cid=company_id)
    return subject, html, f"Your ConstructBid AI subscription is cancelled and you won't be charged again.{until}"


def payment_failed(company_name, company_id=None):
    subject = "Your ConstructBid AI payment didn't go through"
    intro = _p(f"We couldn't take this month's payment for {escape(company_name or 'your company')}. Your access continues for now while we retry.") + \
            _p("To fix it, sign in, open Settings, choose Manage billing and update your card.")
    html = layout("Payment didn't go through", intro, "", "Update payment method",
                  "You're receiving this because a payment on your ConstructBid AI subscription failed.",
                  cta_url=LINKS.settings_link(company_id), preheader="Update your card to keep access", cid=company_id)
    return subject, html, "We couldn't take this month's payment. Sign in, open Settings, choose Manage billing and update your card."
