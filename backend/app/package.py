"""Submission package: every document the solicitation asks for, where each one stands, and a ZIP that says exactly what is in it.

"Included" has one meaning here: a real file goes into the ZIP. A form the contractor marked ready is "Confirmed by you",
never "included". ConstructBid does not fill in, sign or submit government forms, and files are never sent to an AI provider.
"""
import re, io, base64, zipfile
from datetime import datetime

STATUS = {
    "missing": ("Missing", "Not ready yet"),
    "uploaded": ("Uploaded", "A file is attached, but it isn't set to go in the package"),
    "prepared": ("Prepared outside ConstructBid", "You filled it in; it still needs a signature or a file"),
    "signed": ("Signed outside ConstructBid", "You told us it is signed. The file isn't attached here"),
    "confirmed": ("Confirmed by you", "You told us it is ready. The file isn't attached here"),
    "separate": ("To be sent separately", "Planned. ConstructBid doesn't count it as sent until you confirm it"),
    "delivered": ("Sent, confirmed by you", "You recorded when and how it was sent"),
    "review": ("Needs review", "Check this before relying on it"),
    "na": ("Doesn't apply", "You explained why it isn't needed"),
    "included": ("In the package", "The attached file goes into the ZIP"),
}
SETTABLE = ("missing", "prepared", "signed", "confirmed", "separate", "delivered", "review", "na")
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


def plan_text(s):
    """One sentence for a separate delivery that is only planned."""
    how = (s.get("method") or "").strip(); by = _day(s.get("by")); note = (s.get("note") or "").strip().rstrip(".")
    return "To be sent separately" + (f" by {how}" if how else "") + (f", planned for {by}" if by else "") + (f" ({note})" if note else "") + "."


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
        if not k: k = ("signed" if signed else "prepared") if done_outside and needs_sig else "confirmed" if done_outside else "missing"
        if k == "na" and not (s.get("note") or "").strip(): k = "review"
        if k == "delivered" and not s.get("sent_on"): k = "separate"                       # a delivery needs a date before it counts
        if iid in changed and k != "na": k = "review"
        planned = k == "separate" and bool((s.get("method") or "").strip() or s.get("by") or (s.get("note") or "").strip())
        inc = bool(files) and s.get("include", True) and k not in ("separate", "delivered", "na")
        show = "included" if inc else "uploaded" if files and k in ("missing", "prepared") else k
        settled = k in ("na", "delivered") or (inc and k != "review" and (not needs_sig or signed or k in ("signed", "confirmed")))
        need = [] if settled else ["The solicitation changed this form. Replace it if needed, then mark the change handled"] if iid in changed else [plan_text(s) + " Confirm here once it has gone out"] if planned else ["Say how and when you will send it"] if k == "separate" else (["Attach the signed file, or say you're sending it separately"] if k in ("signed", "confirmed") else ["Get it signed by someone authorized to bind your company"] if (files or k == "prepared") and needs_sig else ["Review it"] if k == "review" else [help or "Prepare it, then attach the file"])
        out.append({"id": iid, "name": name, "group": group, "required": required, "quote": quote, "status": show, "state": k, "label": STATUS[show][0], "detail": STATUS[show][1],
                    "needs_signature": needs_sig, "signed": bool(signed or k == "signed"), "files": files, "include": s.get("include", True), "note": s.get("note") or "", "in_package": inc, "settled": settled, "planned": planned, "plan": plan_text(s) if k == "separate" else "", "method": s.get("method") or "", "by": s.get("by") or "", "sent_on": s.get("sent_on") or "", "ref": s.get("ref") or "",
                    "facts": {"required": bool(required), "available": bool(files), "completed": k in ("prepared", "signed", "confirmed", "delivered") or bool(signed), "signed": (bool(signed or k == "signed") if needs_sig else None), "included": inc, "separate": k == "separate", "delivered": k == "delivered"}, "next": need, "help": help})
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


DOC_GROUPS = ("sections", "questions", "placeholders", "claims", "generated", "consistency")


def stages(prop, readiness, rs):
    """Four separate facts that must not be confused with one another."""
    g = {x["id"]: x["items"] for x in (readiness or {}).get("groups") or []}
    doc_open = sum(len(g.get(k) or []) for k in DOC_GROUPS); req = [r for r in rs if r["required"] or r["state"] != "missing" or r["files"]]
    out = [r for r in req if not r["settled"]]; sep = [r for r in req if r["planned"]]; out = [r for r in out if not r["planned"]]; sent = [r for r in req if r["state"] == "delivered"]; read = any("attachments" in (i.get("text") or "").lower() for i in g.get("documents") or [])
    n = lambda c, w: f"{c} {w}{'' if c == 1 else 's'}"
    return [
        {"id": "document", "label": "Proposal document", "done": doc_open == 0, "text": "Written and reviewed. It can be exported." if not doc_open else f"{n(doc_open, 'item')} still open in the text."},
        {"id": "package", "label": "Submission package", "done": doc_open == 0 and not out and not read, "text": ("Every document meant for this package is in it." + (f" {n(len(sep), 'document')} still to be sent separately." if sep else "") + (f" {n(len(sent), 'document')} sent separately, confirmed by you." if sent else "")) if not out and not doc_open and not read else (f"{n(len(out), 'required document')} not in the package yet." if out else "Read the solicitation's attachments first." if read else "Finish the proposal document first.")},
        {"id": "external", "label": "Left to do outside ConstructBid", "done": not out and not sep, "text": "Nothing recorded as outstanding." if not out and not sep else "; ".join(x for x in (f"{', '.join(_short(r['name']) for r in out[:4])}{' and more' if len(out) > 4 else ''} to finish" if out else "", f"{', '.join(_short(r['name']) for r in sep[:4])} to send separately" if sep else "") if x) + "."},
        {"id": "submitted", "label": "Submission", "done": prop.get("status") == "submitted", "text": f"You recorded it as submitted on {prop.get('submitted_at')}." if prop.get("status") == "submitted" else "Not recorded. You submit the offer yourself, then record it here."},
    ]


def provided_as(r):
    """How the exported proposal describes one document. Never says enclosed without a file."""
    if r["in_package"]: return "Enclosed as a separate file"
    if r["state"] == "na": return f"Not applicable: {r['note']}"
    if r["state"] == "delivered": return f"Sent separately on {_day(r['sent_on'])}" + (f" by {r['method']}" if r["method"] else "")
    if r["planned"]: return "Provided separately" + (f" by {r['method']}" if r["method"] else "")
    if r["state"] in ("signed", "confirmed"): return "Provided by the offeror as a separate document"
    return "[[ADD: not ready yet]]"


def false_included(text, rs):
    """Sentences that say a document is included, enclosed or attached when no file is in the package."""
    out = []; lead = False
    for raw in (text or "").split("\n"):
        ln = raw.strip()
        if not ln: lead = False if not lead else lead; continue
        says = bool(re.search(r"\b(included|enclosed|attached|accompan\w+)\b", ln, re.I)) and not re.search(r"\b(table|listed|separately|not (included|enclosed|attached)|to be)\b", ln, re.I)
        if says and ln.endswith(":"): lead = True
        elif not re.match(r"[-*\u2022]|\d+[.)]", ln) and not says: lead = False
        if says or (lead and re.match(r"[-*\u2022]|\d+[.)]", ln)):
            for r in rs:
                key = _short(r["name"]); am = re.search(r"Amendment (\d+)", r["name"])
                hit = (am and re.search(rf"amendment[^.]*\b{am.group(1)}\b", ln, re.I)) or (not am and key.lower() in ln.lower()) or (key.startswith("Bid guarantee") and re.search(r"bid (bond|guarantee)", ln, re.I))
                if hit and not r["in_package"] and key not in [x[0] for x in out]: out.append((key if not am else r["name"], r["label"]))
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


def build_zip(prop, rs, generated, raw_files, title, company, final, warnings=()):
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
                used.add(path); z.writestr(path, data); listed.append((path, r["name"] + (" (you marked it signed)" if r["signed"] else ""), len(data)))
        outside = [r for r in rs if not r["in_package"]]
        L = ["PACKAGE CONTENTS", title, f"Prepared for {company} on {datetime.utcnow().strftime('%B %-d, %Y')}", "",
             "FINAL PROPOSAL DOCUMENT" if final else "WORKING DRAFT, NOT FOR SUBMISSION", "", f"IN THIS PACKAGE ({len(listed)} file{'' if len(listed) == 1 else 's'})"]
        L += [f"  {p}\n      {w}, {max(1, round(s / 1024)):,} KB" for p, w, s in listed] or ["  Nothing"]
        def block(head, rows_, line):
            if rows_: L.extend(["", f"{head} ({len(rows_)})"] + [f"  {r['name']}\n      {line(r)}" for r in rows_])
        planned = [r for r in outside if r["planned"]]; sent = [r for r in outside if r["state"] == "delivered"]; na = [r for r in outside if r["state"] == "na"]
        rest = [r for r in outside if r not in planned and r not in sent and r not in na]
        L += ["", f"NOT IN THIS PACKAGE ({len(outside) + len(missing)})"] + ([] if outside or missing else ["  Nothing on the checklist is missing from it."])
        block("STILL NEEDED", rest, lambda r: f"{r['label']}. Next: {r['next'][0]}." if r["next"] else r["label"] + ".")
        if missing: L += ["", f"COULD NOT BE ADDED ({len(missing)})"] + [f"  {n}\n      {w}" for n, w in missing]
        block("PLANNED TO GO SEPARATELY, NOT CONFIRMED AS SENT", planned, lambda r: r["plan"])
        block("SENT SEPARATELY, CONFIRMED BY YOU", sent, lambda r: f"Sent {_day(r['sent_on'])}" + (f" by {r['method']}" if r["method"] else "") + (f". Reference: {r['ref']}" if r["ref"] else "") + ".")
        block("MARKED NOT NEEDED", na, lambda r: "Your reason: " + r["note"] + ".")
        if warnings: L += ["", "CHECK BEFORE SENDING"] + [f"  {w}" for w in warnings]
        L += ["", "This list covers the documents found in the notice text and any you added. The full solicitation and its attachments may ask for more.",
              "ConstructBid did not fill in, sign or submit any government form, and has not checked these files for compliance.", "Your files are exact copies of what you uploaded."]
        z.writestr("Read first - package contents.txt", "\r\n".join(L))
    return b.getvalue(), listed, outside
