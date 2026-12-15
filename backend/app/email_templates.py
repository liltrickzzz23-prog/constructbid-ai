"""Customer email templates. Real data only: nothing here invents figures, scores or outcomes."""
from html import escape
from datetime import datetime, date

APP_URL = "https://constructbidai.com/dashboard"

def _agency(a):
    parts = [p.strip() for p in (a or "").split(".") if p.strip()]
    return parts[-1].title() if parts else ""

def _due(d):
    if not d: return "Deadline not listed"
    try:
        dt = datetime.strptime(d[:10], "%Y-%m-%d").date(); days = (dt - date.today()).days
        when = dt.strftime("%b %-d, %Y")
        return f"Due {when}" + (f" ({days} days)" if days > 1 else " (tomorrow)" if days == 1 else " (today)" if days == 0 else " (closed)")
    except ValueError: return f"Due {d}"

def layout(heading, intro_html, body_html, cta_label="Open ConstructBid AI", why=""):
    import os
    foot = escape(why) + " " if why else ""
    ask = " Questions? Reply to this email." if os.environ.get("SUPPORT_EMAIL") else ""
    return f'''<!doctype html><html><body style="margin:0;background:#f4f6f8;font-family:Arial,Helvetica,sans-serif;color:#1f2933">
<div style="max-width:600px;margin:0 auto;padding:24px 16px">
<div style="background:#ffffff;border:1px solid #e1e5ea;border-radius:10px;overflow:hidden">
<div style="padding:20px 24px;border-bottom:1px solid #e1e5ea;font-weight:700;font-size:15px;color:#0f3d5e">ConstructBid AI</div>
<div style="padding:24px">
<h1 style="font-size:20px;line-height:1.3;margin:0 0 12px;color:#111827">{escape(heading)}</h1>
<div style="font-size:14px;line-height:1.6;color:#374151">{intro_html}</div>
{body_html}
<div style="margin-top:24px"><a href="{APP_URL}" style="display:inline-block;background:#0f5c8c;color:#ffffff;text-decoration:none;padding:11px 22px;border-radius:6px;font-weight:600;font-size:14px">{escape(cta_label)}</a></div>
</div></div>
<p style="font-size:12px;line-height:1.5;color:#6b7280;margin:16px 4px 0">{foot}You can change which emails you receive under Settings in ConstructBid AI.{ask}</p>
</div></body></html>'''

def _opp_rows(opps, limit=10):
    rows = ""
    for o in opps[:limit]:
        meta = " · ".join(x for x in (_agency(o.get("agency")), o.get("location") or "", _due(o.get("due_date"))) if x)
        score = f'<td style="padding:12px 0 12px 12px;text-align:right;vertical-align:top;white-space:nowrap;font-weight:700;color:#0f5c8c">{int(o.get("score") or 0)}</td>' if o.get("score") is not None else ""
        rows += (f'<tr><td style="padding:12px 0;border-bottom:1px solid #eef1f4;vertical-align:top"><div style="font-weight:600;font-size:14px;color:#111827">{escape(str(o.get("title") or "")[:110])}</div>'
                 f'<div style="font-size:12px;color:#6b7280;margin-top:3px">{escape(meta)}</div></td>{score}</tr>')
    more = f'<p style="font-size:13px;color:#6b7280;margin:12px 0 0">And {len(opps) - limit} more in your dashboard.</p>' if len(opps) > limit else ""
    head = '<tr><td style="font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:.04em;padding-bottom:4px">Opportunity</td><td style="font-size:11px;color:#6b7280;text-align:right;text-transform:uppercase;letter-spacing:.04em;padding-bottom:4px">Fit score</td></tr>'
    return f'<table style="width:100%;border-collapse:collapse;margin-top:16px">{head}{rows}</table>{more}'

def notification(company, opps):
    n = len(opps); cn = company.get("name") or "your company"
    subject = f"{n} new contract{'s' if n != 1 else ''} matching {cn}"
    intro = f"<p style=\"margin:0\">ConstructBid AI found {n} new SAM.gov opportunit{'ies' if n != 1 else 'y'} that fit your profile. Fit scores are out of 100 and reflect your NAICS codes, services, certifications, bonding and service area.</p>"
    html = layout(f"{n} new contract{'s' if n != 1 else ''} for {cn}", intro, _opp_rows(sorted(opps, key=lambda o: -(o.get("score") or 0))),
                  "Review these contracts", "You're receiving this because new-match alerts are on for your account.")
    text = "\n".join([subject, ""] + [f"- {o.get('title','')} ({_agency(o.get('agency'))}; {_due(o.get('due_date'))}; fit {int(o.get('score') or 0)})" for o in opps[:10]] + ["", APP_URL])
    return subject, html, text

def digest(company, opps, period_label):
    n = len(opps); cn = company.get("name") or "your company"
    subject = f"{period_label}: {n} strong-fit contract{'s' if n != 1 else ''} for {cn}"
    intro = f"<p style=\"margin:0\">Here are the {n} highest-scoring new opportunit{'ies' if n != 1 else 'y'} added to your dashboard since your last digest.</p>"
    html = layout(f"{period_label} for {cn}", intro, _opp_rows(sorted(opps, key=lambda o: -(o.get("score") or 0)), 15),
                  "Open your dashboard", f"You're receiving this because your digest is set to {period_label.split()[0].lower()}.")
    text = "\n".join([subject, ""] + [f"- {o.get('title','')} ({_due(o.get('due_date'))}; fit {int(o.get('score') or 0)})" for o in opps[:15]] + ["", APP_URL])
    return subject, html, text

def onboarding(company_name, user_name=""):
    hi = f"Hi {escape(user_name.split()[0])}," if user_name.strip() else "Hi,"
    subject = "Welcome to ConstructBid AI"
    steps = ('<ol style="font-size:14px;line-height:1.7;color:#374151;padding-left:20px;margin:16px 0 0">'
             '<li><strong>Complete your company profile.</strong> Your NAICS codes, services, certifications, bonding capacity and service area decide which contracts you see and how they score.</li>'
             '<li><strong>Review your first matches.</strong> We check SAM.gov every day and add new federal opportunities that fit you. Each one shows its fit score, the reasons behind it and the response deadline.</li>'
             '<li><strong>Choose your alerts.</strong> In Settings, pick new-match alerts and a daily or weekly digest so strong fits reach you before the deadline.</li></ol>')
    intro = f"<p style=\"margin:0 0 8px\">{hi}</p><p style=\"margin:0\">Your ConstructBid AI account for {escape(company_name or 'your company')} is ready. Three steps get you to your first worthwhile bid:</p>"
    html = layout("Welcome to ConstructBid AI", intro, steps, "Set up your profile", "You're receiving this because you created a ConstructBid AI account.")
    text = f"Welcome to ConstructBid AI.\n\n1. Complete your company profile.\n2. Review your first matches.\n3. Choose your alerts in Settings.\n\n{APP_URL}"
    return subject, html, text

def weekly(company, stats):
    cn = company.get("name") or "your company"
    subject = f"Your week on ConstructBid AI: {stats['new_this_week']} new match{'es' if stats['new_this_week'] != 1 else ''} for {cn}"
    def row(label, value, last=False):
        b = "" if last else "border-bottom:1px solid #eef1f4;"
        return f'<tr><td style="padding:10px 0;{b}font-size:14px;color:#374151">{label}</td><td style="padding:10px 0;{b}text-align:right;font-weight:700;font-size:15px;color:#111827">{value}</td></tr>'
    pipe = f"${stats['pipeline_value']:,.0f}" if stats.get("pipeline_value") else "No values entered"
    tbl = ('<table style="width:100%;border-collapse:collapse;margin-top:16px">' + row("New matches this week", stats["new_this_week"]) +
           row("Strong fits open now (score 75+)", stats["strong_open"]) + row("Deadlines in the next 14 days", stats["due_14"]) +
           row("Pursuing", stats["pursuing"]) + row("Bids submitted", stats["submitted"]) + row("Your estimated pipeline value", pipe, True) + "</table>")
    up = stats.get("upcoming") or []
    soon = ('<h2 style="font-size:15px;margin:24px 0 0;color:#111827">Coming due</h2>' + _opp_rows(up, 5)) if up else ""
    intro = "<p style=\"margin:0\">A summary of your last 7 days. Pipeline value only counts values you entered on opportunities you're pursuing or have bid.</p>"
    html = layout(f"Weekly report for {cn}", intro, tbl + soon, "Open your dashboard", "You're receiving this because weekly reports are on for your account.")
    text = (f"{subject}\nNew matches: {stats['new_this_week']}\nStrong fits open: {stats['strong_open']}\nDue in 14 days: {stats['due_14']}\n"
            f"Pursuing: {stats['pursuing']}\nSubmitted: {stats['submitted']}\nPipeline: {pipe}\n\n{APP_URL}")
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
    cn = company.get("name") or "your company"; first = (user_name or "").split()[0].title() if (user_name or "").strip() else ""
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
    items = "".join(f'<li style="margin:0 0 8px"><strong>{escape(_clean_title(o.get("title")))}</strong><br><span style="color:#6b7280;font-size:13px">'
                    f'Due {_short_date(o.get("due_date"))}</span></li>' for o in facts["top"])
    credit = ("To make up for it, your account has <strong>30 days of complimentary access, starting today</strong>. "
              "No card is needed and nothing will be charged. The exact end date is always shown at the top of your dashboard.")
    body = (f'<p style="margin:0 0 12px">{opening}</p><p style="margin:0 0 12px">{fixed} ConstructBid AI now checks SAM.gov for new contracts every day.</p>'
            f'<p style="margin:0 0 8px">{lead}</p>' + (f'<ul style="padding-left:18px;margin:0 0 12px">{items}</ul>' if items else "") +
            f'<p style="margin:0 0 12px">{credit}</p>')
    sign = '<p style="margin:20px 0 0">Mac Knight<br>Founder, ConstructBid AI</p>'
    html = layout("", f'<p style="margin:0 0 12px">{hi}</p>{body}', "", "Open your dashboard", "") .replace('<h1 style="font-size:20px;line-height:1.3;margin:0 0 12px;color:#111827"></h1>', "")
    html = html.replace("</a></div>\n</div></div>", "</a></div>" + sign + "\n</div></div>")
    strip = lambda h: _re.sub(r"<[^>]+>", "", h).replace("&amp;", "&")
    tops = "\n".join(f"- {_clean_title(o.get('title'))} (due {_short_date(o.get('due_date'))})" for o in facts["top"])
    text = (f"{strip(hi)}\n\n{strip(opening)}\n\n{strip(fixed)} ConstructBid AI now checks SAM.gov for new contracts every day.\n\n{strip(lead)}\n{tops}\n\n"
            f"Open your dashboard: {APP_URL}\n\n{strip(credit)}\n\nMac Knight\nFounder, ConstructBid AI")
    return subject, html, text
