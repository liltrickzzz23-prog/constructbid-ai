"""One model for every date a contractor has to act on. The calendar, .ics export, detail panel, checks, notifications,
checklist and proposal all read dates from here, so a time or time zone can't be dropped on the way to one of them.

Rules: a time is shown exactly when the source gives one. A time zone is used only when the source states it (or, for
"local time", when the place of performance has a single zone, and then it is marked inferred). A time without a zone is
kept and shown, exports as an all-day entry with the time in the title, and asks for confirmation. Nothing is guessed."""
import functools
import re, hashlib
from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc
KINDS = {"bid_deadline": "Bid due", "response_date": "Response date (not a bid)", "questions": "Questions due", "site_visit": "Site visit", "pre_bid": "Pre-bid conference",
         "registration": "Registration deadline", "amendment_ack": "Amendment acknowledgment due", "submittal": "Submittal due", "doc_expiry": "Document expires", "task": "Your task", "other": "Date in the notice"}
ZN = {"America/New_York": "Eastern", "America/Chicago": "Central", "America/Denver": "Mountain", "America/Phoenix": "Arizona", "America/Los_Angeles": "Pacific", "America/Anchorage": "Alaska",
      "Pacific/Honolulu": "Hawaii", "America/Puerto_Rico": "Atlantic", "Pacific/Guam": "Guam", "UTC": "UTC"}
ZWORDS = [(r"eastern(?: (?:standard|daylight|prevailing))?(?: time)?|E[SDP]?T", "America/New_York"), (r"central(?: (?:standard|daylight|prevailing))?(?: time)?|C[SDP]?T", "America/Chicago"),
          (r"arizona time|mountain standard time \(?arizona\)?", "America/Phoenix"), (r"mountain(?: (?:standard|daylight|prevailing))?(?: time)?|M[SDP]?T", "America/Denver"),
          (r"pacific(?: (?:standard|daylight|prevailing))?(?: time)?|P[SDP]?T", "America/Los_Angeles"), (r"alaska(?: (?:standard|daylight))?(?: time)?|AK[SD]?T", "America/Anchorage"),
          (r"hawaii(?:[- ]aleutian)?(?: standard)?(?: time)?|HST", "Pacific/Honolulu"), (r"atlantic(?: standard)?(?: time)?|AST", "America/Puerto_Rico"), (r"chamorro(?: standard)?(?: time)?|ChST", "Pacific/Guam"),
          (r"UTC|GMT|zulu(?: time)?", "UTC")]
# States that are entirely in one zone; the others (FL, TX, TN, KY, IN, MI, ND, SD, NE, KS, ID, OR, AZ) can't settle "local time"
ONE_ZONE = {**{s: "America/New_York" for s in "CT DC DE GA MA MD ME NC NH NJ NY OH PA RI SC VA VT WV".split()}, **{s: "America/Chicago" for s in "AL AR IA IL LA MN MO MS OK WI".split()},
            **{s: "America/Denver" for s in "CO MT NM UT WY".split()}, **{s: "America/Los_Angeles" for s in "CA NV WA".split()}, "HI": "Pacific/Honolulu", "PR": "America/Puerto_Rico", "GU": "Pacific/Guam"}
ZPAT = r"(?:" + "|".join(p for p, _ in ZWORDS) + r"|local(?: standard| prevailing)? time)"
TPAT = r"(?:\d{1,2}(?::\d{2})?\s*(?:a\.?\s?m\.?|p\.?\s?m\.?)(?![a-z])|(?:[01]?\d|2[0-3]):[0-5]\d|(?:[01]\d|2[0-3])[0-5]\d\s*(?:hours|hrs\.?|h\b)|12:?0?0? noon|\bnoon\b|\bmidnight\b)"
MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DPAT = r"(?:\d{1,2}/\d{1,2}/\d{2,4}|\d{4}-\d{2}-\d{2}|" + MON + r",?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}|\d{1,2}(?:st|nd|rd|th)?\s+" + MON + r",?\s+\d{4})"


def p_date(s):
    s = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", re.sub(r"\s+", " ", (s or "").replace(".", "").replace(",", " ")).strip(), flags=re.I); s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\bsept\b", "Sep", s, flags=re.I)
    for f in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y"):
        try: return datetime.strptime(s, f).date()
        except ValueError: pass
    return None


def p_time(s):
    """(HH:MM, note). Midnight keeps its wording: the source may mean the start or the end of the day."""
    t = re.sub(r"\s+", " ", (s or "").lower()).strip()
    if "midnight" in t: return "00:00", "midnight"
    if "noon" in t: return "12:00", ""
    m = re.match(r"(\d{1,2})(?::(\d{2}))?\s*([ap])", t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if not (1 <= h <= 12 and mi < 60): return "", ""
        return f"{(h % 12) + (12 if m.group(3) == 'p' else 0):02d}:{mi:02d}", ("midnight" if h == 12 and m.group(3) == "a" and mi == 0 else "")
    m = re.match(r"(\d{1,2}):?(\d{2})", t)
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        # "2:00" with no am/pm: a 24-hour reading only when it can't be anything else
        h = int(m.group(1)); return f"{h:02d}:{m.group(2)}", ("" if h >= 13 or m.group(1).startswith("0") or re.search(r"hours|hrs|h\b", t) else "ampm")
    return "", ""


def p_zone(s, state=""):
    """(IANA zone, status). status: stated, inferred ('local time' in a one-zone state) or ''."""
    if not s: return "", ""
    if re.match(r"local", s, re.I):
        z = ONE_ZONE.get((state or "").upper()[-2:]); return (z, "inferred") if z else ("", "local")
    for p, z in ZWORDS:
        if re.fullmatch(p, s.strip(), re.I): return z, "stated"
    return "", ""


def clock(hm):
    if not hm: return ""
    h, m = int(hm[:2]), hm[3:5]; return f"{h % 12 or 12}:{m} {'p.m.' if h >= 12 else 'a.m.'}"


def zone_of_raw(raw):
    """SAM.gov publishes an offset, not a zone. -05:00 is Eastern in January and Central in July, so the date decides."""
    m = re.match(r"(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$", (raw or "").strip())
    if not m: return None
    d, hm, off = date.fromisoformat(m.group(1)), f"{m.group(2)}:{m.group(3)}", m.group(4)
    if not off: return {"date": d, "time": hm, "tz": "", "offset": None}
    mins = 0 if off == "Z" else (1 if off[0] == "+" else -1) * (int(off[1:3]) * 60 + int(off[-2:]))
    if off == "Z": return {"date": d, "time": hm, "tz": "UTC", "offset": 0}
    naive = datetime.combine(d, time.fromisoformat(hm))
    for z in ("America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles", "America/Anchorage", "Pacific/Honolulu", "America/Puerto_Rico", "Pacific/Guam"):
        if naive.replace(tzinfo=ZoneInfo(z)).utcoffset() == timedelta(minutes=mins): return {"date": d, "time": hm, "tz": z, "offset": mins}
    return {"date": d, "time": hm, "tz": "", "offset": mins}


def raw_label(raw):
    """'2:00 p.m. Eastern' for a published deadline, or the time with its offset, or ''. """
    z = zone_of_raw(raw)
    if not z: return ""
    return clock(z["time"]) + (f" {ZN[z['tz']]}" if z["tz"] else f" (UTC{z['offset'] / 60:+g})" if z["offset"] is not None else ", time zone not stated")


def zone_name(raw):
    """'Eastern' and so on for a published deadline, by the date it falls on; '' when the zone isn't known."""
    z = zone_of_raw(raw); return ZN.get(z["tz"], "") if z and z["tz"] else ""


def _utc(d, hm, tz=None, offset=None):
    if not hm or (not tz and offset is None): return ""
    n = datetime.combine(d, time.fromisoformat(hm))
    n = n.replace(tzinfo=ZoneInfo(tz)) if tz else n.replace(tzinfo=timezone(timedelta(minutes=offset)))
    return n.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def make(kind, d, hm="", tz="", *, offset=None, note="", zstat="", mandatory=None, quote="", source="notice_text", label="", revision="", cancelled=False, superseded=None, end="", key="1"):
    """One event. status: confirmed (published field, or stated in full), inferred (zone worked out from 'local time'), unresolved."""
    why = []
    if hm and note == "ampm": why.append("The source gives the time without a.m. or p.m.")
    if hm and note == "midnight": why.append("The source says midnight. Ask whether that is the start or the end of the day.")
    if hm and not tz and offset is None: why.append("The source gives the time as \u201clocal time\u201d without saying which zone." if zstat == "local" else "The source doesn't state a time zone.")
    status = "unresolved" if why else "inferred" if zstat == "inferred" else "confirmed"
    if status == "inferred": why.append(f"\u201cLocal time\u201d was read as {ZN.get(tz, tz)} from the place of performance.")
    ok = hm and note not in ("ampm", "midnight")
    return {"kind": kind, "label": label or KINDS[kind], "date": d.isoformat(), "time": hm, "end": end, "tz": tz, "zone": ZN.get(tz, "") or (f"UTC{offset / 60:+g}" if offset is not None else ""), "utc": _utc(d, hm, tz, offset) if ok else "",
            "when": _when(hm, tz, offset, note), "mandatory": mandatory, "status": status, "confirm": " ".join(why), "quote": (quote or "")[:360], "source": source, "revision": revision, "cancelled": cancelled, "superseded": superseded or [], "key": key}


def _when(hm, tz, offset, note):
    if not hm: return ""
    t = "midnight" if note == "midnight" else (f"{int(hm[:2])}:{hm[3:5]} (a.m. or p.m. not stated)" if note == "ampm" else clock(hm))
    return t + (f" {ZN.get(tz, tz)}" if tz else f" (UTC{offset / 60:+g})" if offset is not None else ", time zone not stated")


SUBJ = [("pre_bid", r"pre-?\s?(?:bid|proposal|quote)\s+(?:conference|meeting|walk(?:[- ]?through)?|call)|bidders'? conference|industry day"),
        ("site_visit", r"(?:organized |mandatory |optional )?site[- ](?:visit|walk(?:[- ]?through)?|inspection|tour)s?|job walk|walk[- ]through"),
        ("questions", r"(?:questions?|inquir(?:y|ies)|RFIs?|requests? for information)\b"),
        ("registration", r"\b(?:register|registration|RSVP|sign up|base access (?:request|form)s?|visitor (?:request|form)s?)\b"),
        ("amendment_ack", r"acknowledg\w*[^.]{0,40}amendments?|amendments?[^.]{0,40}acknowledg\w*"),
        ("submittal", r"\bbid samples?\b|past performance questionnaires?|\bPPQs?\b")]
CUE = r"\b(?:due|by|no later than|NLT|not later than|deadline|before|until|on|at|scheduled|held|conducted|must|shall|will|close[sd]?|until|submitted|received|is|:)\b|:"
SENT = re.compile(r"(?<=[a-z0-9)\]][.!?;])\s+(?=[A-Z0-9(])|(?<=\b[AP]M[.;])\s+(?=[A-Z])|(?<=\b[AP]M \.)\s+(?=[A-Z])|\n+")
ABB = re.compile(r"\b(?:[ap]\.m|no|sept|jan|feb|mar|apr|aug|oct|nov|dec|st|ft|approx|u\.s)\.$", re.I)


def sentences(text):
    out = []
    for s in SENT.split(text or ""):
        s = re.sub(r"\s+", " ", s).strip()
        if not s: continue
        # "at 10:00 a.m. Eastern time" is one sentence even though it holds a period
        if out and ABB.search(out[-1]) and not re.match(r"(?:the|a|an|all|any|offer|quote|proposal|question|contractor|vendor)\w*\b", s, re.I): out[-1] += " " + s
        else: out.append(s)
    return out


def _mandatory(ctx):
    c = re.sub(r"\b(?:not|isn't|is not|non-?)\s*(?:a\s+|be\s+)?(?:mandatory|required)\b", " \x00 ", ctx, flags=re.I)
    if re.search(r"\bmandatory\b|attendance (?:is |will be )?(?:required|mandatory)|must attend|shall attend|required to attend|failure to attend", c, re.I): return True
    if "\x00" in c or re.search(r"\b(?:optional|encouraged|recommended|strongly (?:advised|urged)|voluntary)\b", c, re.I): return False
    return None


OFFER_DUE = ("bid_deadline", r"\b(?:offers?|proposals?|quotes?|quotations?|bids?|responses?|submissions?)\s+(?:\w+\s+){0,3}?(?:due|received|submitted|accepted|close[sd]?|reach|arrive|delivered|uploaded|emailed)\b|\b(?:send|submit|deliver|upload|email)\s+(?:your\s+|all\s+|one\s+|the\s+)?(?:\w+\s+)?(?:offers?|proposals?|quotes?|quotations?|bids?)\b|(?:closing|due|response|bid opening) date\b|receipt of (?:offers?|proposals?|quotes?|quotations?|bids?)\b|bid opening\b")


def from_text(text, state="", today=None, offers=False):
    """See _from_text. The same text is asked about several times while one screen is built, so the last few thousand readings are kept."""
    return [{**e, "superseded": [dict(z) for z in e["superseded"]]} for e in _from_text(text or "", state or "", bool(offers))]


GONE = re.compile(r"\b(?:cancel+ed|cancellation|will not be held|no longer (?:be )?(?:held|required)|postponed indefinitely)\b", re.I)
@functools.lru_cache(maxsize=4096)
def _from_text(text, state, offers):
    """Dated events in free text. Each needs a date in the same sentence as what it is about; nothing is carried across."""
    S = sentences(text); found = []
    rev = ""
    for i, s in enumerate(S):
        m = re.search(r"\bamendment\s*(?:no\.?\s*)?0*(\d{1,4})\b", s, re.I)
        here = f"{int(m.group(1)):04d}" if m and 0 < int(m.group(1)) < 1000 else ""
        ds = list(re.finditer(DPAT, s, re.I))
        gone = GONE.search(s)
        if not ds and not gone: continue
        for kind, pat in ([OFFER_DUE] if offers else []) + SUBJ:
            if kind == "bid_deadline" and (any(re.search(p, s, re.I) for k, p in SUBJ if k in ("questions", "site_visit", "pre_bid", "registration", "submittal")) or not re.search(CUE, s, re.I) or re.search(r"\b(?:within|valid|remain|expire|award(?:ed)?)\b", s, re.I)): continue
            sm = [x for x in re.finditer(pat, s, re.I)]
            if not sm: continue
            if kind == "questions" and re.search(r"\b(?:answers?|responses?) to (?:the )?questions?\b", s, re.I) and not re.search(r"questions?[^.]{0,60}\b(?:due|submitted|no later|by|deadline)\b", s, re.I): continue
            if kind == "site_visit" and any(k == "registration" and re.search(p, s, re.I) for k, p in SUBJ) and re.search(r"\b(?:register|registration|RSVP|sign up|base access)\b[^.]{0,80}\b(?:by|no later than|NLT|before|due)\b", s, re.I) and len(ds) < 2: continue
            if not ds:
                if gone and kind in ("site_visit", "pre_bid"): found.append({"kind": kind, "gone": True, "rev": here, "quote": s})
                continue
            # the date closest after the subject, else the closest before it
            st = sm[0].start(); after = [d for d in ds if d.start() >= st]; before = [d for d in ds if d.end() <= st]
            # "changed from January 5 to January 9": the last date is the new one
            chg = re.search(r"\b(?:changed|moved|extended|rescheduled|revised|postponed)\b", s, re.I)
            dm = (after[-1] if chg and len(after) > 1 else after[0]) if after else before[-1]
            d = p_date(dm.group(0))
            if not d: continue
            if not after and kind not in ("site_visit", "pre_bid") and not re.search(CUE, s, re.I): continue
            nxt = next((x.start() for x in ds if x.start() > dm.start()), len(s)); prv = max((x.end() for x in ds if x.end() <= dm.start()), default=0)
            seg = s[dm.end():nxt]; t = re.search(rf"({TPAT})(?:\s*(?:-|\u2013|to|until|and)\s*({TPAT}))?[\s,(]*({ZPAT})?(?![a-z])", seg, re.I)
            if not t or t.start() > 60:
                bseg = s[prv:dm.start()]; ts = list(re.finditer(rf"({TPAT})(?:\s*(?:-|\u2013|to)\s*({TPAT}))?[\s,(]*({ZPAT})?(?![a-z])", bseg, re.I)); t = ts[-1] if ts else (t if t and t.start() <= 60 else None)
            hm = note = tz = zs = end = ""
            if t:
                hm, note = p_time(t.group(1)); tz, zs = p_zone(t.group(3) or "", state)
                if t.group(2): end = p_time(t.group(2))[0]
            ctx = " ".join(S[max(0, i - 1):i + 2]) if kind in ("site_visit", "pre_bid") else s
            found.append({"kind": kind, "d": d, "hm": hm, "note": note, "tz": tz, "zs": zs, "end": end, "mand": _mandatory(s) if _mandatory(s) is not None or kind not in ("site_visit", "pre_bid") else _mandatory(ctx), "rev": here, "chg": bool(chg or here), "gone": bool(gone), "quote": s})
    out = []
    for kind in dict.fromkeys(f["kind"] for f in found):
        live = []
        for f in (x for x in found if x["kind"] == kind):
            if f.get("gone"):
                if live: live[-1]["gone"] = True; live[-1]["rev"] = f["rev"] or live[-1]["rev"]; live[-1]["quote2"] = f["quote"]
                elif f.get("d"): live.append(f)
                continue
            same = next((x for x in live if x["d"] == f["d"] and (not x["hm"] or not f["hm"] or x["hm"] == f["hm"])), None)
            if same:
                if f["hm"] and not same["hm"]: same.update({k: f[k] for k in ("hm", "note", "tz", "zs", "end", "quote")})
                if f["tz"] and not same["tz"]: same.update(tz=f["tz"], zs=f["zs"])
                if f["mand"] is not None: same["mand"] = f["mand"]
                continue
            if live and f["chg"]: f["was"] = live[-1].get("was", []) + [{"date": live[-1]["d"].isoformat(), "when": _when(live[-1]["hm"], live[-1]["tz"], None, live[-1]["note"])}]; f["mand"] = live[-1]["mand"] if f["mand"] is None else f["mand"]; live[-1] = f
            else: live.append(f)
        for n, f in enumerate(live[:4], 1):
            if not f.get("d"): continue
            out.append(make(kind, f["d"], f["hm"], f["tz"], note=f["note"], zstat=f["zs"], mandatory=f["mand"], quote=f.get("quote2") or f["quote"], revision=f"Amendment {f['rev']}" if f["rev"] else "", cancelled=bool(f.get("gone")), superseded=f.get("was"), end=f["end"], key=str(n)))
    return out


def deadline(o, kind="bid_deadline"):
    raw = o.get("response_deadline_raw") or o.get("deadline_raw") or ""; due = (o.get("due_date") or "")[:10]
    if not due: return None
    sam = (o.get("source") or "") == "sam.gov" or bool(o.get("sam_notice_id")); src = "notice_field" if sam else "your_record"
    z = zone_of_raw(raw)
    try: d = date.fromisoformat(due)
    except ValueError: return None
    if z and z["date"] == d: e = make(kind, d, z["time"], z["tz"], offset=z["offset"], quote=f"Response date as published: {raw}" if sam else f"Deadline you recorded: {raw}", source=src)
    else: e = make(kind, d, quote=f"Response date as published: {raw or due}" if sam else "", source=src)
    vs = [v for v in o.get("versions") or [] if isinstance(v, dict) and (v.get("due_date") or "")[:10] and (v.get("due_date") or "")[:10] != due]
    e["superseded"] = [{"date": v["due_date"][:10], "when": raw_label(v.get("response_deadline_raw") or "")} for v in vs][-3:]
    return e


def for_notice(o, text, bid=True):
    st = o.get("pop_state") or o.get("location") or ""
    ev = from_text(text, st); d = deadline(o, "bid_deadline" if bid else "response_date")
    return ([d] if d else []) + ev


def sort_key(e):
    """By day, then clock order. A time with no stated zone is placed as if Eastern, for ordering only; entries without a time go last."""
    return (e["date"], e.get("utc") or (_utc(date.fromisoformat(e["date"]), e["time"], "America/New_York") if e.get("time") else "\uffff"), e.get("title") or e["label"])


def uid(owner, e):
    """Stable when the date moves, so importing again updates the same entry in calendars that match on UID."""
    return hashlib.sha256(f"{owner}|{e['kind']}|{e.get('key', '1')}".encode()).hexdigest()[:24] + "@constructbidai.com"


# ------------------------------------------------------------------ iCalendar (RFC 5545)
def _esc(s): return str(s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _fold(line):
    b = line.encode(); out = []
    while len(b) > 73:
        k = 73
        while (b[k] & 0xC0) == 0x80: k -= 1
        out.append(b[:k].decode()); b = b" " + b[k:]
    return "\r\n".join(out + [b.decode()])


def ics(events, now=None, name="ConstructBid dates"):
    """Timed entries use UTC, which every calendar converts to its own zone. No known zone: an all-day entry that keeps the time."""
    now = now or datetime.now(UTC); st = now.strftime("%Y%m%dT%H%M%SZ"); seq = max(0, int((now - datetime(2026, 1, 1, tzinfo=UTC)).total_seconds() // 60))
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ConstructBid AI//Calendar//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{_esc(name)}"]
    for e in events:
        title = e.get("title") or ""; head = ("CANCELED: " if e.get("cancelled") else "") + (("Mandatory " + e["label"][0].lower() + e["label"][1:]) if e.get("mandatory") and e["kind"] in ("site_visit", "pre_bid") else e["label"])
        L += ["BEGIN:VEVENT", f"UID:{uid(e.get('owner') or '', e)}", f"DTSTAMP:{st}", f"LAST-MODIFIED:{st}", f"SEQUENCE:{seq}"]
        if e.get("utc"):
            a = datetime.strptime(e["utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC); meet = e["kind"] in ("site_visit", "pre_bid"); b = a + timedelta(minutes=60 if meet else 15)
            if e.get("end") and e.get("tz"):
                x = _utc(date.fromisoformat(e["date"]), e["end"], e["tz"])
                if x > e["utc"]: b = datetime.strptime(x, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
            L += [f"DTSTART:{a:%Y%m%dT%H%M%SZ}", f"DTEND:{b:%Y%m%dT%H%M%SZ}"]
        else:
            d = date.fromisoformat(e["date"]); L += [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}"]
            if e.get("time"): head += f" at {e['when']}"
        desc = [f"When: {date.fromisoformat(e['date']).strftime('%A, %B')} {int(e['date'][8:])}, {e['date'][:4]}" + (f" at {e['when']}" if e.get("when") else ". No time is stated.")]
        if e.get("confirm"): desc.append("Confirm: " + e["confirm"])
        if e.get("mandatory") is True: desc.append("The source says attendance is required.")
        if e.get("revision"): desc.append(f"Set by {e['revision']}.")
        if e.get("superseded"): desc.append("Earlier date: " + ", ".join(x["date"] + (f" {x['when']}" if x.get("when") else "") for x in e["superseded"]) + ".")
        if e.get("quote"): desc.append("Source wording: " + e["quote"])
        desc.append("Source: " + (e.get("source_label") or "your record") + ". Check the official notice before relying on this.")
        if e["kind"] in ("site_visit", "pre_bid") and e.get("utc") and not e.get("end"): desc.append("The end time isn't stated; one hour is a placeholder.")
        L += [f"SUMMARY:{_esc(head + (': ' + title if title else ''))}", f"DESCRIPTION:{_esc(chr(10).join(desc))}", f"STATUS:{'CANCELLED' if e.get('cancelled') else 'CONFIRMED' if e.get('status') == 'confirmed' else 'TENTATIVE'}", "TRANSP:TRANSPARENT"]
        if e.get("url"): L.append(f"URL:{e['url']}")
        if not e.get("cancelled") and e["kind"] in ("bid_deadline", "questions", "site_visit", "pre_bid"): L += ["BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-P1D", f"DESCRIPTION:{_esc(head)}", "END:VALARM"]
        L.append("END:VEVENT")
    return "\r\n".join(_fold(x) for x in L + ["END:VCALENDAR"]) + "\r\n"
