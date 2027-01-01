"""Submission package: every document the solicitation asks for, where each one stands, and a ZIP that says exactly what is in it.

"Included" has one meaning here: a real file goes into the ZIP. A form the contractor marked ready is "Confirmed by you",
never "included". ConstructBid does not fill in, sign or submit government forms, and files are never sent to an AI provider.
"""
import re, io, base64, zipfile
from datetime import datetime

# ------------------------------------------------------------------ one status per document
# standing() is the only place that decides where a document is. The Package tab, readiness list, Word file, print view,
# requirements list and ZIP contents list all take their words from STAND, so they cannot disagree.
# "dispatched" is the contractor's own record that it was sent; "delivered" needs the date it was received as well.
STAND = {
    #               label                               detail                                                                          how the proposal describes it to the agency
    "missing":     ("Missing",                          "Not ready yet",                                                                "[[ADD: not ready yet. Attach it, or say how it will be sent]]"),
    "uploaded":    ("Available, not in the package",    "A file is attached here, but it isn't set to go in the package",               "[[ADD: a file is attached in ConstructBid but isn't set to go in the package]]"),
    "prepared":    ("Prepared, not finished",           "You filled it in; it still needs a signature or a file",                       "[[ADD: prepared but not finished. It still needs a signature or a file]]"),
    "completed":   ("Completed, file not attached",     "You told us it is complete. The file isn't attached here",                     "Completed by the offeror. No copy is enclosed in this package"),
    "signed":      ("Signed, file not attached",        "You told us it is signed. The file isn't attached here",                       "Signed by the offeror. No copy is enclosed in this package"),
    "acknowledged": ("Acknowledged by you",             "You marked this amendment acknowledged. No signed copy is attached here",      "Acknowledged by the offeror. No signed copy is enclosed in this package"),
    "included":    ("In the package",                   "The attached file goes into the ZIP",                                          "Enclosed as a separate file"),
    "unsigned":    ("In the package, not marked signed", "The file goes into the ZIP, but you haven't said it is signed",               "Enclosed as a separate file. [[CONFIRM: the enclosed copy is signed]]"),
    "unplanned":   ("Separate delivery, no plan yet",   "Say how and when it will be sent",                                             "[[ADD: say how and when this will be sent]]"),
    "planned":     ("Planned for separate delivery",    "A plan only. ConstructBid doesn't count it as sent until you record that",     None),
    "dispatched":  ("Sent, delivery not confirmed",     "You recorded when and how it was sent. Nobody has confirmed it arrived",       None),
    "delivered":   ("Delivery confirmed by you",        "You recorded when it was received. ConstructBid didn't verify this",           None),
    "na":          ("Doesn't apply",                    "You explained why it isn't needed",                                            None),
    "review":      ("Needs review",                     "Check this before relying on it",                                              "[[CONFIRM: check this document before relying on it]]"),
}
STATUS = {k: v[:2] for k, v in STAND.items()}
# What a contractor can choose. Older proposals saved "separate" and "delivered"; "delivered" without a received date reads as sent.
SETTABLE = ("missing", "prepared", "signed", "confirmed", "separate", "dispatched", "delivered", "review", "na")
OPEN_STANDS = ("missing", "uploaded", "prepared", "unplanned", "unsigned", "review")          # nothing true can be told to the agency yet
OUTSIDE = ("completed", "signed")                                                # done, but the paper isn't in the package and has no route to the agency
FORM_HELP = {
    "SF 1442": "Fill in the offeror blocks (14 to 20), sign it, then attach the signed copy.",
    "SF 1449": "Fill in the quoter blocks and sign block 30, then attach the signed copy.",
    "SF 33": "Fill in the offer section, sign it, then attach the signed copy.", "SF 18": "Fill in the quotation blocks and sign it, then attach the signed copy.",
    "Bid guarantee": "Your surety issues this. Ask for it early; many agencies want the original or a verifiable electronic bond.",
    "SF 30": "Sign and return each amendment, or acknowledge it on your offer form if the solicitation allows that.",
    "Representations": "Usually completed in your SAM.gov registration. Check whether the solicitation also wants pages returned.",
}


def _short(name): return (name or "").split(" (")[0]


def _day(s):
    try: return datetime.strptime((s or "")[:10], "%Y-%m-%d").strftime("%B %-d, %Y")
    except ValueError: return ""


COMMON = re.compile(r"^(Courier|Hand|Mail|Email|E-mail|Overnight|Registered|Certified|Express|Messenger|Our|The|Personal|Commercial|Next)\b")
def _by(m):
    """'Courier, from our surety' reads as 'by courier, from our surety'. Company names keep their capital."""
    m = " ".join((m or "").split()).rstrip(".;, "); m = re.sub(r"^(by|via|sent by)\s+", "", m, flags=re.I)
    return "" if not m else " by " + (m[0].lower() + m[1:] if COMMON.match(m) else m)


def plan_text(s):
    """One sentence for a separate delivery that is only planned."""
    by = _day(s.get("by")); note = (s.get("note") or "").strip().rstrip(".")
    return "Planned for separate delivery" + _by(s.get("method")) + (f" on {by}" if by else "") + (f" ({note})" if note else "") + ". Not sent yet."


def standing(k, files, inc, planned, needs_sig, signed, group):
    """The one status shown for a document, from what is actually recorded about it."""
    if k in ("na", "review", "dispatched", "delivered"): return k
    if k == "separate": return "planned" if planned else "unplanned"
    if inc: return "included" if not needs_sig or signed or k in ("signed", "confirmed") else "unsigned"
    if files: return "uploaded"
    if k == "confirmed": return "acknowledged" if group == "amendments" else "completed"
    return k


def rows(prop, req, docs=None):
    """The checklist. docs: {id: {name, file_type, size}} for this company only."""
    docs = docs or {}; st = prop.get("package") or {}; acks = prop.get("acks") or {}; sigs = set(prop.get("signatures") or [])
    have = {f.get("name") for f in prop.get("forms") or [] if f.get("have")}
    sig_ids = {i["id"][4:]: i["id"] for i in req.get("items") or [] if i["cat"] == "signatures" and i["id"].startswith("sig_")}
    changed = {c["pack"] for c in prop.get("_changes") or [] if c.get("pack")}
    out = []
    def add(iid, name, group, quote, required, done_outside, needs_sig, signed, help=""):
        s = dict(st.get(iid) or {}); files = [{"id": f, **docs[f]} for f in s.get("files") or [] if f in docs]
        k = s.get("status") if s.get("status") in SETTABLE else None
        if k == "delivered" and not s.get("received_on"): k = "dispatched"                 # nobody has said it arrived
        if not k: k = ("signed" if signed else "prepared") if done_outside and needs_sig else "confirmed" if done_outside else "missing"
        if k == "na" and not (s.get("note") or "").strip(): k = "review"
        if k in ("dispatched", "delivered") and not s.get("sent_on"): k = "separate"        # a delivery needs a date before it counts
        if iid in changed and k != "na": k = "review"
        planned = k == "separate" and bool((s.get("method") or "").strip() or s.get("by") or (s.get("note") or "").strip())
        inc = bool(files) and s.get("include", True) and k not in ("separate", "dispatched", "delivered", "na")
        show = standing(k, bool(files), inc, planned, needs_sig, signed, group)
        settled = k in ("na", "dispatched", "delivered") or show == "acknowledged" or (inc and k != "review" and (not needs_sig or signed or k in ("signed", "confirmed")))
        need = [] if settled else ["The solicitation changed this form. Replace it if needed, then mark the change handled"] if iid in changed else [plan_text(s) + " Record it here once it has gone out"] if planned else ["Say how and when you will send it"] if k == "separate" else (["Attach the signed file, or say you're sending it separately"] if k in ("signed", "confirmed") else ["Get it signed by someone authorized to bind your company"] if (files or k == "prepared") and needs_sig else ["Review it"] if k == "review" else [help or "Prepare it, then attach the file"])
        out.append({"id": iid, "name": name, "group": group, "required": required, "quote": quote, "status": show, "state": k, "standing": show, "label": STATUS[show][0], "detail": STATUS[show][1],
                    "needs_signature": needs_sig, "signed": bool(signed or k == "signed"), "files": files, "include": s.get("include", True), "note": s.get("note") or "", "in_package": inc, "settled": settled, "planned": planned, "plan": plan_text(s) if k == "separate" else "", "method": s.get("method") or "", "by": s.get("by") or "", "sent_on": s.get("sent_on") or "", "received_on": s.get("received_on") or "", "ref": s.get("ref") or "",
                    "facts": {"required": bool(required), "available": bool(files), "completed": k in ("signed", "confirmed") or (bool(done_outside) and not needs_sig) or bool(signed), "signed": (bool(signed or k == "signed") if needs_sig else None), "included": inc, "separate": k in ("separate", "dispatched", "delivered"), "dispatched": k in ("dispatched", "delivered"), "delivered": k == "delivered"}, "next": need, "help": help})
    for i in req.get("items") or []:
        if i["cat"] == "forms":
            tail = i["id"][5:]; sid = sig_ids.get(tail); sg = sid in sigs if sid else False
            hp = next((v for k, v in FORM_HELP.items() if i["text"].startswith(k)), "")
            add(i["id"], i["text"], "forms", i.get("quote", ""), i["level"] == "required", i["text"] in have, bool(sid), sg, hp)
        elif i["cat"] == "amendments" and i["id"].startswith("amend_"):
            n = i["id"][6:]; add(i["id"], f"Acknowledgment of Amendment {n}", "amendments", i.get("quote", ""), True, n in set(acks.get("amendments") or []), False, False, "Sign and return the amendment, or acknowledge it on your offer form if the solicitation allows that.")
    for x in st.get("_extra") or []:
        add(x["id"], x.get("name") or "Supporting document", "extra", "", False, False, False, False)
    return out


def doc_choice(prop):
    """Which generated documents go in the ZIP: the whole proposal, or one file per volume when the solicitation names volumes."""
    c = (prop.get("package") or {}).get("_docs") or {}
    vols = [s for s in prop.get("sections") or [] if s.get("included", True) and s.get("origin") == "solicitation"]
    return {"mode": c.get("mode") if c.get("mode") in ("one", "volumes", "none") and (vols or c.get("mode") != "volumes") else "one", "volumes": [{"key": v["key"], "title": v["title"]} for v in vols]}


DOC_GROUPS = ("sections", "questions", "placeholders")                                # is every part written
REVIEW_GROUPS = ("claims", "consistency", "generated")                              # has the contractor checked what it says


def stages(prop, readiness, rs, elig=None):
    """Six separate facts that must not be confused with one another. Only the last two are about the offer having gone out."""
    g = {x["id"]: x["items"] for x in (readiness or {}).get("groups") or []}
    n = lambda c, w: f"{c} {w}{'' if c == 1 else 's'}"
    names = lambda xs: ", ".join(_short(r["name"]) for r in xs[:4]) + (" and more" if len(xs) > 4 else "")
    doc_open = sum(len(g.get(k) or []) for k in DOC_GROUPS); read = any("attachments" in (i.get("text") or "").lower() for i in g.get("documents") or [])
    chg = len(g.get("changes") or [])
    req = [r for r in rs if r["required"] or r["state"] != "missing" or r["files"]]
    here = [r for r in req if r["standing"] in OPEN_STANDS]; paper = [r for r in req if r["standing"] in OUTSIDE]
    planned = [r for r in req if r["standing"] == "planned"]; sent = [r for r in req if r["standing"] == "dispatched"]; got = [r for r in req if r["standing"] == "delivered"]
    ask = [e for e in elig or [] if e["blocks_submission"]]; sub = prop.get("status") == "submitted"
    pack_done = not here and not paper and not read and not chg
    out = ([f"{names(here + paper)} to finish or attach"] if here or paper else []) + ([f"{names(planned)} to be sent separately, not sent yet"] if planned else []) + ([f"{e['label']} to confirm" for e in ask])
    look = sum(len(g.get(k) or []) for k in REVIEW_GROUPS); fight = [i for i in g.get("consistency") or [] if i.get("kind") in ("contradiction", "missing")]
    ready = doc_open == 0 and pack_done and not out and not look; carried = (readiness or {}).get("carried") or []
    return [
        {"id": "document", "label": "Proposal document complete", "done": doc_open == 0, "text": "Every required section is written and no blank is left." if not doc_open else f"{n(doc_open, 'part')} still to write or fill in."},
        {"id": "package", "label": "Required files present", "done": pack_done, "text": (("Every document meant for this package is in it." if any(r["in_package"] for r in req) or not req else "No forms are meant for this package.") + (f" {n(len(planned) + len(sent) + len(got), 'document')} {'goes' if len(planned) + len(sent) + len(got) == 1 else 'go'} separately." if planned or sent or got else "")) if pack_done
            else "; ".join(x for x in (f"{n(len(here) + len(paper), 'document')} not in it yet" if here or paper else "", "solicitation attachments not marked read" if read else "", f"{n(chg, 'solicitation change')} to check" if chg else "") if x) + "."},
        {"id": "review", "label": "Your review complete", "done": not look and not ask, "text": "You have checked every drafted section and answered every question the app raised." if not look and not ask else (f"{n(len(fight), 'item')} {'disagrees' if len(fight) == 1 else 'disagree'} or {'is' if len(fight) == 1 else 'are'} missing. " if fight else "") + "; ".join(x for x in (f"{n(look, 'thing')} for you to check" if look else "", f"{', '.join(e['label'] for e in ask[:3])} to confirm" if ask else "") if x) + "."},
        {"id": "ready", "label": "Ready for you to submit", "done": ready, "text": ("Nothing is left on this list" + (f", but {n(len(carried), 'point')} {'goes' if len(carried) == 1 else 'go'} out on your own judgment. They're listed below" if carried else "") + ". That isn't a compliance check: read the whole solicitation, then send the offer yourself.") if ready else "Not yet. " + ("; ".join(out)[:1].upper() + "; ".join(out)[1:] + "." if out and not look and not doc_open else "Finish the steps above first.")},
        {"id": "submitted", "label": "Submission recorded", "done": sub, "text": (f"You recorded it as submitted on {_day(prop.get('submitted_at'))}." + (f" {n(len(out), 'item')} above {'was' if len(out) == 1 else 'were'} still open." if out else "")) if sub else "Not recorded. You submit the offer yourself, then record it here."},
        {"id": "delivered", "label": "Delivery confirmed", "done": sub and bool(prop.get("submission_ref")) and not planned and not sent,
         "text": ("Your offer has a confirmation or receipt number recorded" + (f", and {names(got)} {'is' if len(got) == 1 else 'are'} confirmed received by you" if got else "") + ". ConstructBid didn't verify this.") if sub and prop.get("submission_ref") and not planned and not sent
            else "Not confirmed. " + ("; ".join(x for x in (f"{names(sent)} sent, receipt not confirmed" if sent else "", f"{names(planned)} not sent yet" if planned else "", "no confirmation or receipt number recorded for the offer" if not prop.get("submission_ref") else "") if x).capitalize() + ".")},
    ]


def provided_as(r):
    """How the exported proposal describes one document to the agency. A plan reads as a plan, a file as enclosed."""
    st = r["standing"]
    if st == "planned":
        d = _day(r["by"]); m = _by(r["method"])
        return "Scheduled for separate delivery" + m + ((", " if "," in m else " ") + f"on {d}" if d else "") + ". Delivery not yet confirmed"
    if st == "dispatched": return "Sent separately" + _by(r["method"]) + f" on {_day(r['sent_on'])}" + (f", reference {r['ref']}" if r["ref"] else "") + ". Delivery not yet confirmed"
    if st == "delivered": return "Sent separately" + _by(r["method"]) + f" on {_day(r['sent_on'])}, received {_day(r['received_on'])}" + (f", reference {r['ref']}" if r["ref"] else "")
    if st == "na": return f"Not applicable: {r['note']}"
    return STAND[st][2]


FUTURE = re.compile(r"\b(will|to be|scheduled|planned|not yet|isn't|is not|are not|not (?:included|enclosed|attached|provided|delivered|sent|submitted)|no copy|separate(?:ly)? (?:delivery )?(?:on|by) [A-Z][a-z]+ \d|once|when|after award|upon award|if awarded)\b", re.I)
HERE = re.compile(r"\b(included|enclosed|attached|accompan\w+|listed in the package|in the package|in this package)\b", re.I)
GONE = re.compile(r"\b(provided|furnished|delivered|submitted|sent|dispatched|shipped|completed|signed|executed|received|on file)\b", re.I)


def false_included(text, rs):
    """[(document, label)] for sentences that say more about a document than its recorded status supports: 'enclosed' with no
    file in the package, or 'provided', 'delivered', 'signed' about something that is still only planned or missing."""
    out = []; lead = None
    for raw in (text or "").split("\n"):
        ln = raw.strip()
        if not ln: continue
        item = bool(re.match(r"[-*\u2022]|\d+[.)]", ln))
        if not item: lead = None
        for sent in re.split(r"(?<=[.;!?])\s+(?=[A-Z])", ln):
            if re.search(r"\btable\b[^.]*\blists?\b", sent, re.I): continue
            fut = bool(FUTURE.search(sent)); here = bool(HERE.search(sent)) and not fut; gone = bool(GONE.search(sent)) and not fut
            if sent.endswith(":") and not item: lead = "here" if here else "gone" if gone else None
            for r in rs:
                key = _short(r["name"]); am = re.search(r"Amendment (\d+)", r["name"])
                hit = (am and re.search(rf"amendment[^.]*\b0*{int(am.group(1))}\b", sent, re.I)) or (not am and key.lower() in sent.lower()) or (key.startswith("Bid guarantee") and re.search(r"bid (bond|guarantee|security)", sent, re.I))
                if not hit: continue
                says_here = here or (item and lead == "here" and not fut); says_gone = (gone or (item and lead == "gone" and not fut)) and not am
                bad = (says_here and not r["in_package"]) or (says_gone and r["standing"] in OPEN_STANDS + ("planned",))
                nm = key if not am else r["name"]
                if bad and nm not in [x[0] for x in out]: out.append((nm, r["label"]))
    return out


def _safe(n, fallback="file"):
    n = re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 ._()-]+", " ", n or "")).strip(" .")
    if len(n) > 90:                                   # cut at a word, and never inside brackets
        n = n[:90].rsplit(" ", 1)[0]
        if n.count("(") > n.count(")"): n = n[:n.rindex("(")]
    return n.strip(" .-") or fallback


EXT = {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg", "text/plain": "txt", "text/csv": "csv", "application/msword": "doc", "application/vnd.ms-excel": "xls",
       "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx"}


def decode(file_data):
    s = file_data or ""
    if s.startswith("data:") and "," in s: s = s.split(",", 1)[1]
    try: return base64.b64decode(s, validate=False)
    except Exception: return b""


def build_zip(prop, rs, generated, raw_files, title, company, final, warnings=(), stages_=None):
    """generated: [(filename, bytes, what)]. raw_files: {doc id: (name, type, bytes)}. Files go in byte for byte."""
    b = io.BytesIO(); listed = []; missing = []; used = set()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for fn, data, what in generated:
            path = f"1 Proposal documents/{fn}"; z.writestr(path, data); listed.append((path, what, len(data)))
        for r in rs:
            if not r["in_package"]: continue
            for f in r["files"]:
                nm, ty, data = raw_files.get(f["id"], ("", "", b""))
                if not data: missing.append((r["name"], "the stored file is empty or unreadable")); continue
                base = _safe(nm); ext = EXT.get((ty or "").split(";")[0], "")
                if ext and not re.search(r"\.[A-Za-z0-9]{2,4}$", base): base += "." + ext
                path = f"2 Forms and supporting files/{_safe(_short(r['name']))} - {base}"; k = 2
                while path in used: path = re.sub(r"( \(\d+\))?(\.[A-Za-z0-9]+)?$", lambda m: f" ({k}){m.group(2) or ''}", path, count=1); k += 1
                used.add(path); z.writestr(path, data); listed.append((path, r["name"] + (" (you marked it signed)" if r["signed"] else " (NOT marked signed)" if r["needs_signature"] else "") + (" (marked: needs review)" if r["state"] == "review" else ""), len(data)))
        outside = [r for r in rs if not r["in_package"]]
        L = ["PACKAGE CONTENTS", title, f"Prepared for {company} on {datetime.utcnow().strftime('%B %-d, %Y')}", "",
             "FINAL PROPOSAL DOCUMENT" if final else "WORKING DRAFT, NOT FOR SUBMISSION", "", f"IN THIS PACKAGE ({len(listed)} file{'' if len(listed) == 1 else 's'})"]
        L += [f"  {p}\n      {w}, {max(1, round(s / 1024)):,} KB" for p, w, s in listed] or ["  Nothing"]
        def block(head, rows_, line):
            if rows_: L.extend(["", f"{head} ({len(rows_)})"] + [f"  {r['name']}\n      {line(r)}" for r in rows_])
        planned = [r for r in outside if r["planned"]]; sent = [r for r in outside if r["state"] == "dispatched"]; got = [r for r in outside if r["state"] == "delivered"]; na = [r for r in outside if r["state"] == "na"]
        rest = [r for r in outside if r not in planned and r not in sent and r not in got and r not in na]
        L += ["", f"NOT IN THIS PACKAGE ({len(outside) + len(missing)})"] + ([] if outside or missing else ["  Nothing on the checklist is missing from it."])
        block("STILL NEEDED", rest, lambda r: f"{r['label']}. Next step: {r['next'][0]}." if r["next"] else r["label"] + ".")
        if missing: L += ["", f"COULD NOT BE ADDED ({len(missing)})"] + [f"  {n}\n      {w}" for n, w in missing]
        block("PLANNED TO GO SEPARATELY, NOT CONFIRMED AS SENT", planned, lambda r: r["plan"])
        block("SENT SEPARATELY, DELIVERY NOT CONFIRMED", sent, lambda r: f"You recorded it as sent on {_day(r['sent_on'])}{_by(r['method'])}" + (f". Reference: {r['ref']}" if r["ref"] else "") + ". Receipt is not confirmed.")
        block("SENT SEPARATELY, DELIVERY CONFIRMED BY YOU", got, lambda r: f"You recorded it as sent on {_day(r['sent_on'])}{_by(r['method'])} and received on {_day(r['received_on'])}" + (f". Reference: {r['ref']}" if r["ref"] else "") + ".")
        block("MARKED NOT NEEDED", na, lambda r: "Your reason: " + r["note"] + ".")
        if stages_: L += ["", "WHERE THIS SUBMISSION STANDS"] + [f"  {x['label']}: {'yes' if x['done'] else 'no'}. {x['text']}" for x in stages_]
        if warnings: L += ["", "CHECK BEFORE SENDING"] + [f"  {w}" for w in warnings]
        L += ["", "This list covers the documents found in the notice text and any you added. The full solicitation and its attachments may ask for more.",
              "ConstructBid did not fill in, sign or submit any government form, and has not checked these files for compliance.", "Your files are exact copies of what you uploaded."]
        z.writestr("Read first - package contents.txt", "\r\n".join(L))
    return b.getvalue(), listed, outside
