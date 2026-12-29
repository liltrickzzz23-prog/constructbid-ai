"""Solicitation versions, as one proposal sees them.

snapshot() records what the solicitation asks for, split into named requirements. It uses only the solicitation: nothing
that depends on today's date, the company profile, AI or wording noise (spaces, case, punctuation), so importing the same
notice again never looks like a change. diff() compares two snapshots and says, for each change, what it was, what it is,
what to do and which parts of the proposal rest on it. A change stays open, and holds back the final export, until the
contractor says it is handled; only the parts it touches are reopened."""
import re, hashlib, json
from datetime import datetime, date

# aspect: (label, what to do, proposal sections it can affect)
ASPECT = {
    "deadline": ("Offer deadline", "Check your plan and upload time against the new deadline.", ("cover", "quote_letter")),
    "questions": ("Questions deadline", "Send any questions by the new date.", ()),
    "meeting": ("Site visit or pre-bid meeting", "Put the new date on your calendar and check whether you must attend.", ("understanding",)),
    "amendment": ("Amendment", "Read it, acknowledge it with your offer, and check your price and text against it.", ("cover", "quote_letter", "acknowledgments")),
    "scope": ("Scope of work", "Update your approach, schedule and price for the changed work.", ("technical", "capability", "understanding", "schedule", "pricing")),
    "constraint": ("Work conditions", "Update your approach and schedule for the changed condition.", ("technical", "capability", "schedule", "safety", "quality")),
    "forms": ("Required form", "Prepare or replace this form. A copy you already signed may be out of date.", ("acknowledgments", "documents")),
    "pricing": ("Pricing instructions", "Check your price lines against the changed instructions.", ("pricing",)),
    "evaluation": ("How offers are judged", "Check that your proposal still answers what is scored.", ("technical", "capability", "past_performance")),
    "past_performance": ("Past performance", "Check the number, age and kind of projects you selected.", ("past_performance",)),
    "bonding": ("Bonding and insurance", "Confirm the changed amount with your surety or insurer.", ("overview", "acknowledgments", "documents")),
    "submission": ("How to submit", "Change your delivery plan to match.", ("cover", "quote_letter")),
    "volumes": ("Proposal volumes", "Rearrange your sections to match the volumes now required.", ()),
    "pages": ("Page limit", "Check the length of the affected volume.", ("technical", "past_performance")),
    "format": ("Formatting", "Export again and check the finished file.", ()),
    "set_aside": ("Set-aside", "Confirm you are still eligible before doing more work.", ("overview",)),
    "eligibility": ("Who may bid", "Confirm you are still eligible before doing more work.", ("overview",)),
    "attachments": ("Attachments", "Open the solicitation and read what was added.", ()),
}
CAT = {"technical": "scope", "forms": "forms", "pricing": "pricing", "evaluation": "evaluation", "past_performance": "past_performance", "experience": "eligibility", "bonding": "bonding", "submission": "submission",
       "page_limits": "pages", "formatting": "format"}


def _norm(t): return re.sub(r"[^a-z0-9$%.]+", " ", re.sub(r"(?<=\d),(?=\d)", "", str(t or "").lower())).replace(". ", " ").strip(" .")
def _h(*v): return hashlib.sha256("|".join(str(x) for x in v).encode()).hexdigest()[:12]


RULES = 3          # raise when the reading of requirements changes, so old baselines are re-read by the new rules instead of looking changed
O_FIELDS = ("title", "set_aside", "due_date", "response_deadline_raw", "pop_state", "pop_city", "naics", "sam_notice_id", "sam_type", "source", "agency")


def reread(base, now):
    """A baseline written under older reading rules, brought up to date from the solicitation text kept with it."""
    src = (base or {}).get("_src"); cur = now.get("_src") or {}
    if not base or not src or src.get("v") == RULES: return base
    if _norm(src.get("text")) == _norm(cur.get("text")) and src.get("o") == cur.get("o"): return dict(now)
    from app import propgen as G, proposal as PR
    o, t = src.get("o") or {}, src.get("text") or ""
    return snapshot(o, t, G.requirement_items(o, {}, {}, t), PR.requirement_review(o, {}, {}, text=t).get("sections_required"))


def snapshot(o, text, req, volumes=()):
    """{key: {aspect, text, sig}}. key names the requirement so an edit pairs the old wording with the new."""
    from app import events as E
    out = {}
    def put(key, aspect, shown, sig=None): out[key] = {"aspect": aspect, "text": str(shown)[:500], "sig": _norm(sig if sig is not None else shown)}
    dl = E.deadline(o)
    put("deadline", "deadline", (date.fromisoformat(dl["date"]).strftime("%a, %b %-d, %Y") + (f" at {dl['when']}" if dl["when"] else "")) if dl else "Not published", f"{dl['date']} {dl['utc'] or dl['time']}" if dl else "none")
    put("set_aside", "set_aside", o.get("set_aside") or "None listed")
    for e in E.from_text(text or "", o.get("pop_state") or ""):
        asp = "questions" if e["kind"] == "questions" else "meeting" if e["kind"] in ("site_visit", "pre_bid", "registration") else None
        if asp: put(f"{e['kind']}_{e['key']}", asp, f"{e['label']}: " + ("canceled" if e["cancelled"] else f"{date.fromisoformat(e['date']).strftime('%a, %b %-d, %Y')}" + (f" at {e['when']}" if e["when"] else "")) + (", attendance required" if e["mandatory"] else ""), f"{e['date']} {e['utc'] or e['time']} {e['mandatory']} {e['cancelled']}")
    n = {}
    from app.propgen import scope_points
    for q in scope_points(text or "", 60): put("scope_" + _h(_norm(q)), "scope", q)      # every work sentence, not the few the screen shows
    for i in (req or {}).get("items") or []:
        if i["cat"] == "technical" and not i["id"].startswith("constraint_"): continue
        if i["source"] in ("missing", "ai") or i["cat"] in ("deadline", "questions", "site_visit", "signatures", "eligibility", "format", "disqualifiers", "attachments"): continue
        if i["cat"] == "amendments":
            if i["id"].startswith("amend_"): put(i["id"], "amendment", (f"Amendment {i['id'][6:]}: {i['quote']}" if len(i.get("quote") or "") > 20 else f"Amendment {i['id'][6:]}"), i["id"])
            continue
        asp = CAT.get(i["cat"])
        if not asp: continue
        if i["id"].startswith("constraint_"): asp = "constraint"
        q = i.get("quote") or i["text"]
        # forms and submission channels are known by name; other items by their order within the category
        k = i["id"] if asp in ("forms", "constraint") else f"{asp}_{_h(_norm(i['text']))}" if asp in ("pricing", "evaluation", "bonding", "submission") else None
        if not k: n[asp] = n.get(asp, 0) + 1; k = f"{asp}_{_h(_norm(q))}"
        put(k, asp, q if asp not in ("forms", "submission") else f"{i['text']}" + (f" ({q})" if q and q != i["text"] else ""), q)
    for v in volumes or []: put("vol_" + _h(_norm(v["name"])), "volumes", v["name"])
    out["_src"] = {"v": RULES, "text": (text or "")[:120000], "o": {k: o.get(k) or "" for k in O_FIELDS}}
    return out


def _sim(a, b):
    A, B = set(a.split()), set(b.split()); return len(A & B) / max(1, len(A | B))


def diff(old, new):
    """[{id, key, aspect, label, before, after, action}] in a sensible order. Unpaired old and new items of the same kind that read alike become one change."""
    old, new = ({k: v for k, v in (x or {}).items() if k != "_src"} for x in (old, new)); out = []
    def add(key, asp, b, a, bk=None):
        lab, act, _ = ASPECT[asp]; out.append({"id": _h(key, b and b["sig"], a and a["sig"]), "key": key, "old_key": bk or key, "aspect": asp, "label": lab, "before": b["text"] if b else "", "after": a["text"] if a else "", "action": act})
    gone = {k: v for k, v in old.items() if k not in new}; came = {k: v for k, v in new.items() if k not in old}
    for k in new:
        if k in old and old[k]["sig"] != new[k]["sig"]: add(k, new[k]["aspect"], old[k], new[k])
    # the same sentence can move from one requirement to another when a neighbor is removed; that is not a change
    sigs_old = {v["sig"] for v in old.values()}; sigs_new = {v["sig"] for v in new.values()}
    for k, v in list(came.items()):
        best = max(((g, _sim(x["sig"], v["sig"])) for g, x in gone.items() if x["aspect"] == v["aspect"]), key=lambda z: z[1], default=(None, 0))
        if best[0] and best[1] >= .34: add(k, v["aspect"], gone.pop(best[0]), v, best[0]); came.pop(k)
    for k, v in came.items():
        if v["sig"] in sigs_old: continue
        add(k, v["aspect"], None, v)
    for k, v in gone.items():
        if v["sig"] in sigs_new: continue
        add(k, v["aspect"], v, None)
    order = list(ASPECT); out.sort(key=lambda c: order.index(c["aspect"]))
    # an amendment that only announces a change already listed is still shown, because it must be acknowledged
    return out


def affected(changes, sections):
    """Which of this proposal's sections each open change touches. Only written, included sections matter."""
    from app.propgen import base_key
    for c in changes:
        want = ASPECT[c["aspect"]][2]
        c["sections"] = [{"key": s["key"], "title": s["title"]} for s in sections or [] if s.get("included", True) and (s.get("body") or "").strip() and base_key(s["key"], s.get("title", "")) in want]
        c["pack"] = c["key"] if c["aspect"] == "forms" else None
    return changes


def open_changes(p, now_snap):
    """Changes since the baseline that the contractor hasn't handled. p.baseline None: tracking starts here, nothing is claimed."""
    base = getattr(p, "baseline", None)
    return affected(diff(base, now_snap), p.sections or []) if base else []


def settle(p, now_snap, ids, note="", who=""):
    """Mark changes as handled: the baseline takes the new requirement and the history keeps both."""
    base = dict(p.baseline or {}); hist = list(p.changes or []); done = []
    for c in open_changes(p, now_snap):
        if c["id"] not in ids: continue
        base.pop(c["old_key"], None)
        if c["key"] in now_snap: base[c["key"]] = now_snap[c["key"]]
        hist.append({**{k: c[k] for k in ("id", "aspect", "label", "before", "after", "action")}, "sections": [s["title"] for s in c["sections"]], "handled_at": datetime.utcnow().isoformat(timespec="seconds"), "note": (note or "")[:300], "by": who}); done.append(c)
    if "_src" in now_snap and not diff(base, now_snap): base["_src"] = now_snap["_src"]
    p.baseline = base; p.changes = hist[-300:]
    return done
