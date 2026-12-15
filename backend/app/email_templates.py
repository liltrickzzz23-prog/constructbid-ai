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
