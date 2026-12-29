"""Document formatting the solicitation asks for: reading it, estimating pages with it, and checking finished files.

- spec(): font, size, margins, spacing, page limit and any exception the notice text explicitly allows (tables,
  headers and footers). Without an explicit exception the stated size applies to everything, tables and headers included.
- estimate(): page counts using real character widths of the requested font (or its metric twin) at the requested size.
- check_pdf() / check_docx(): what a finished file actually contains. Nothing is stored and nothing is certified.
"""
import re, io

NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20,
       "twenty-five": 25, "thirty": 30, "forty": 40, "fifty": 50}
FONTS = (("times new roman", "Times New Roman"), ("arial", "Arial"), ("calibri", "Calibri"), ("courier new", "Courier New"), ("garamond", "Garamond"), ("cambria", "Cambria"))
# Fonts whose letters are the same width as the named font. The page count holds; the font itself is still a substitution.
TWINS = {"Times New Roman": ("liberationserif", "tinos", "nimbusroman", "times-roman", "times"), "Arial": ("liberationsans", "arimo", "helvetica", "nimbussans"),
         "Calibri": ("carlito",), "Cambria": ("caladea",), "Courier New": ("liberationmono", "cousine", "courier")}


def clip(t, n):
    """Shortened at a word, with an ellipsis, so a note never stops mid-word."""
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(" ,;:.") + "\u2026"


def _n(w):
    w = (w or "").lower()
    return int(w) if w.isdigit() else NUM.get(w)


def spec(req):
    items = (req or {}).get("items") or []
    q = " ".join(i["quote"] for i in items if i["cat"] == "formatting" and i.get("quote")); low = q.lower()
    font = next((lab for k, lab in FONTS if k in low), None)
    # a size said to be allowed for tables or headers is an exception, not the body size
    exc = {}
    for m in re.finditer(r"([^.;]*\b(tables?|charts?|graphics|headers?|footers?)\b[^.;]*?\b(\d{1,2})[- ]?(?:point|pt)\b[^.;]*)", low):
        clause = m.group(1)
        if re.search(r"\b(may|can|permitted|allowed|no smaller than|not (?:be )?(?:smaller|less) than|minimum of|at least)\b", clause):
            part = clause[clause.index(m.group(2)):]; sz = re.search(r"\b(\d{1,2})[- ]?(?:point|pt)\b", part)
            if not sz: continue
            if re.search(r"\b(tables?|charts?|graphics)\b", part): exc["table"] = int(sz.group(1))
            if re.search(r"\b(headers?|footers?)\b", part): exc["header"] = int(sz.group(1))
    body = low
    for m in re.finditer(r"[^.;,]*\b(tables?|charts?|graphics|headers?|footers?)\b[^.;]*", low): body = body.replace(m.group(0), " ") if exc else body
    m = re.search(r"\b(9|1[0-4])[- ]?(point|pt)\b", body); size = int(m.group(1)) if m else None
    m = re.search(r"\b(one|1|1\.0|half|0?\.5|0?\.75|1\.25)(?:[- ]?inch|\"| in\.?)\s*(?:\(1\"\)\s*)?margins?|margins?[^.;]{0,30}?\b(one|1|1\.0|0?\.5|0?\.75|1\.25)[- ]?(?:inch|\")", low)
    mg = None
    if m: v = m.group(1) or m.group(2); mg = {"one": 1.0, "half": .5}.get(v) or float(v)
    spacing = 2.0 if re.search(r"double[- ]spaced", low) else 1.0 if re.search(r"single[- ]spaced", low) else None
    limit = None
    for i in items:
        if i["cat"] == "page_limits" and i.get("quote"):
            s = i["quote"]; mm = re.search(r"(?:exceed|more than|maximum of|limited to|limit(?:ation)? (?:of|is))\s+([\w-]+)\s*(?:\(\d+\)\s*)?(?:single[- ]sided |double[- ]sided )?pages?", s, re.I)
            n = _n(mm.group(1)) if mm else None
            if n:
                scope = "technical" if re.search(r"technical", s, re.I) else "past_performance" if re.search(r"past performance", s, re.I) else "pricing" if re.search(r"price (volume|proposal)", s, re.I) else "all"
                limit = {"pages": n, "scope": scope, "quote": s[:240]}; break
    stated = bool(font or size or mg or spacing)
    sz = size or 11
    return {"font": font or "Calibri", "size": sz, "margin": mg or 1.0, "spacing": spacing or 1.1, "table_size": exc.get("table", sz), "header_size": exc.get("header", sz if size else 8.5),
            "stated": {"font": bool(font), "size": bool(size), "margin": bool(mg), "spacing": bool(spacing)}, "exceptions": exc, "limit": limit, "source": "solicitation" if stated else "default", "quote": q[:400]}


def describe(sp):
    st = sp["stated"]
    if sp["source"] == "default": return "The notice text names no font, size or margins, so the export uses 11-point Calibri with 1-inch margins. Check the full solicitation."
    given = [x for x in (f"{sp['size']}-point" if st["size"] else "", sp["font"] if st["font"] else "") if x]
    t = f"The solicitation asks for {' '.join(given) or 'specific formatting'}" + (f"{' with ' if given else ': '}{sp['margin']:g}-inch margins" if st["margin"] else "") + "."
    t += " The Word file uses it for the text, lists, headings, price table" + (", headers and footers." if sp["header_size"] == sp["size"] else ".")
    if sp["exceptions"]: t += " Exception the solicitation allows: " + ", ".join(f"{'tables' if k == 'table' else 'headers and footers'} at {v}-point" for k, v in sp["exceptions"].items()) + "."
    return t


# ------------------------------------------------------------------ page estimate
def _face(font, bold=False):
    f = {"Times New Roman": "Times", "Garamond": "Times", "Cambria": "Times", "Courier New": "Courier"}.get(font, "Helvetica")
    return {"Times": "Times-Bold" if bold else "Times-Roman", "Courier": "Courier", "Helvetica": "Helvetica-Bold" if bold else "Helvetica"}[f], (.92 if font == "Calibri" else .94 if font == "Garamond" else 1.0)


def _lines(text, font, size, width):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    face, k = _face(font); n, cur = 1, 0.0; sp = stringWidth(" ", face, size) * k
    for w in text.split():
        x = stringWidth(w, face, size) * k
        if cur and cur + sp + x > width: n += 1; cur = x
        else: cur += (sp if cur else 0) + x
    return n


def _height(sec, sp, price_lines=None, docs=0, home=None):
    from app.propgen import base_key
    W = (8.5 - 2 * sp["margin"]) * 72; lh = sp["size"] * 1.15 * sp["spacing"]; h = (sp["size"] + 4) * 1.2 + 18
    for raw in (sec.get("body") or "").split("\n"):
        s = raw.strip()
        if not s: continue
        if s.startswith("##"): h += (sp["size"] + 1) * 1.2 + 14; continue
        li = re.match(r"([-*\u2022]|\d+[.)])\s+", s)
        h += _lines(s[li.end():] if li else s, sp["font"], sp["size"], W - (18 if li else 0)) * lh + (3 if li else 6)
    base = base_key(sec["key"], sec.get("title", ""))
    if base == "pricing" and price_lines: h += sum(_lines(l.get("description") or "", sp["font"], sp["table_size"], 2.3 * 72) * sp["table_size"] * 1.25 + 4 for l in price_lines) + 3 * sp["table_size"] * 1.4
    if docs and sec["key"] == home: h += docs * sp["table_size"] * 2.6
    return h


def estimate(prop, sp, docs=0):
    """Pages by volume with the requested font and size. A volume starts on a new page, as it does in the export."""
    from app.propgen import base_key
    P = (11 - 2 * sp["margin"]) * 72
    secs = [s for s in prop.get("sections") or [] if s.get("included", True)]
    from app.proposal import docs_home
    home = docs_home(prop); kind = prop.get("kind") or "proposal"; vols = []; cur = None
    for i, s in enumerate(secs):
        new = i == 0 or (kind == "proposal" and (s.get("origin") == "solicitation" or s["key"] == "cover" or secs[i - 1]["key"] == "cover"))
        if new: cur = {"title": s["title"], "kind": base_key(s["key"], s["title"]), "h": 0.0}; vols.append(cur)
        cur["h"] += _height(s, sp, prop.get("price_lines"), docs, home)
    out = [{"title": v["title"], "kind": v["kind"], "pages": max(1, int(-(-v["h"] // P)))} for v in vols]
    total = sum(v["pages"] for v in out) + (1 if kind == "proposal" else 0)
    lim = sp.get("limit"); L = None
    if lim:
        n = total if lim["scope"] == "all" else sum(v["pages"] for v in out if v["kind"] == lim["scope"])
        L = {**lim, "estimate": n, "over": n > lim["pages"], "close": n >= lim["pages"] - 1}
    return {"total": total, "volumes": out, "limit": L, "basis": f"{sp['size']}-point {sp['font']}, {sp['margin']:g}-inch margins"}


# ------------------------------------------------------------------ checking finished files
def _norm(f): return re.sub(r"[^a-z]", "", re.sub(r"^[A-Z]{6}\+", "", str(f or "").lstrip("/")).lower())


def _is(fontname, want):
    n = _norm(fontname); w = _norm(want)
    return n.startswith(w) or (want == "Times New Roman" and n.startswith("timesnewroman")) or (want == "Arial" and n.startswith("arial"))


def _twin(fontname, want):
    n = _norm(fontname); return any(n.startswith(re.sub(r"[^a-z]", "", t)) for t in TWINS.get(want, ()))


def manual(sp, kind):
    """What this check can't settle, in plain words."""
    out = []
    if kind == "docx": out.append("Page count. A Word file has no fixed page count; save it as a PDF and check that file.")
    if not sp["stated"]["font"] and not sp["stated"]["size"]: out.append("Font and size. The text ConstructBid has names none, so there is nothing to compare with. Check the full solicitation.")
    if not sp.get("limit"): out.append("Page limit. None was found in the text ConstructBid has. It may be in an attachment.")
    elif sp["limit"]["scope"] != "all": out.append("Which pages count toward the limit. Solicitations often leave out covers, resumes or past performance.")
    if kind == "pdf": out.append("Margins and line spacing. A PDF doesn't record them reliably; check the Word file.")
    out.append("File name, file size, volume labels and how to upload. Follow the solicitation's instructions.")
    return out


def check_pdf(data, sp):
    """Fonts in the file (and whether they are embedded), text sizes, page size and count, against the requested format."""
    from pypdf import PdfReader
    rd = PdfReader(io.BytesIO(data)); fonts = {}; sizes = {}; pages = len(rd.pages); paper = set()
    for pg in rd.pages:
        paper.add((round(float(pg.mediabox.width) / 72, 1), round(float(pg.mediabox.height) / 72, 1)))
        for f in ((pg.get("/Resources") or {}).get("/Font") or {}).values():
            f = f.get_object(); d = f; name = str(f.get("/BaseFont") or "").lstrip("/")
            if f.get("/DescendantFonts"): d = f["/DescendantFonts"][0].get_object()
            de = d.get("/FontDescriptor"); de = de.get_object() if de else {}
            emb = any(k in de for k in ("/FontFile", "/FontFile2", "/FontFile3")) or f.get("/Subtype") == "/Type3"
            nm = re.sub(r"^[A-Z]{6}\+", "", name) or "Unnamed (drawn shapes)"
            fonts[nm] = fonts.get(nm, False) or emb
        def seen(t, cm, tm, fd, fs):
            if t.strip():
                k = abs(tm[3] or 1) * abs(cm[3] or 1); s = round(fs * k * 2) / 2
                sizes[s] = sizes.get(s, 0) + len(t.strip())
        try: pg.extract_text(visitor_text=seen)
        except Exception: pass
    want = sp["font"]; main = [f for f in fonts]
    exact = [f for f in main if _is(f, want)]; twins = [f for f in main if not _is(f, want) and _twin(f, want)]
    other = [f for f in main if f not in exact and f not in twins and not re.search(r"symbol|wingding|dingbat|drawn shapes", f, re.I)]
    out = []
    def add(ok, t): out.append({"ok": ok, "text": t})
    if sp["stated"]["font"]:
        if exact and not twins and not other: add(True, f"{want} is the only text font in the file.")
        elif exact: add(False, f"{want} is used, but the file also contains {', '.join(twins + other)}.")
        elif twins: add(False, f"{want} is not in this file. {', '.join(twins)} was substituted. It has the same letter widths, so the page count holds, but an agency that checks fonts will see a different name.")
        elif main: add(False, f"{want} is not in this file. It uses {', '.join(other) or ', '.join(main)}.")
        else: add(False, "No text fonts were found. The file may be a scanned image.")
    not_emb = [f for f, e in fonts.items() if not e]
    if fonts: add(not not_emb, "Every font is embedded in the file." if not not_emb else f"Not embedded: {', '.join(not_emb)}. Another computer may show a different font.")
    tot = sum(sizes.values()) or 1; small = {s: n for s, n in sizes.items() if s < min(sp["size"], sp["table_size"], sp["header_size"]) - .25 and n > 3}
    if sp["stated"]["size"] and sizes:
        add(not small, f"No text smaller than {sp['size']}-point." if not small and not sp["exceptions"] else "Text sizes are within what the solicitation allows." if not small else f"About {max(1, round(100 * sum(small.values()) / tot))}% of the text is smaller than {sp['size']}-point (smallest {min(small):g}).")
    add(paper <= {(8.5, 11.0)}, "Every page is 8.5 by 11 inches." if paper <= {(8.5, 11.0)} else "Page size: " + ", ".join(f"{a:g} by {b:g}" for a, b in paper) + " inches.")
    return {"kind": "pdf", "pages": pages, "manual": manual(sp, "pdf"), "fonts": [{"name": f, "embedded": e} for f, e in sorted(fonts.items())], "sizes": sorted(sizes), "results": out, "substituted": bool(sp["stated"]["font"] and not exact), "ok": all(r["ok"] for r in out)}


NOTE_STYLE = "ConstructBid Draft Note"      # text only a working draft has; never in a final export


def check_docx(data, sp):
    """Every font and size named in a Word file's text, tables, headers and footers, and its margins."""
    from docx import Document
    d = Document(io.BytesIO(data)); fonts = {}; sizes = {}
    base = d.styles["Normal"]
    def eff(run, para, attr):
        v = getattr(run.font, attr)
        st = para.style
        while v is None and st is not None: v = getattr(st.font, attr); st = st.base_style
        return v if v is not None else getattr(base.font, attr)
    notes = [0]
    def scan(paras, where):
        for p in paras:
            if p.style is not None and p.style.name == NOTE_STYLE:                      # our own draft reminders are not the contractor's proposal
                notes[0] += bool(p.text.strip()); continue
            for r in p.runs:
                if not r.text.strip(): continue
                f = eff(r, p, "name") or "(theme font)"; s = eff(r, p, "size"); s = s.pt if s else None
                fonts.setdefault(f, set()).add(where)
                if s: sizes.setdefault(s, set()).add(where)
    scan(d.paragraphs, "the text")
    for t in d.tables:
        for row in t.rows:
            for c in row.cells: scan(c.paragraphs, "tables")
    for s in d.sections:
        scan(s.header.paragraphs, "headers"); scan(s.footer.paragraphs, "footers")
        if s.different_first_page_header_footer: scan(s.first_page_footer.paragraphs, "footers")
    out = []; st = sp["stated"]
    def add(ok, t): out.append({"ok": ok, "text": t})
    if st["font"]:
        bad = {f: w for f, w in fonts.items() if not _is(f, sp["font"])}
        add(not bad, f"All proposal text is set in {sp['font']}, including tables, headers and footers." if not bad else "Other fonts: " + "; ".join(f"{f} in {' and '.join(sorted(w))}" for f, w in bad.items()) + ".")
    if st["size"]:
        lim = lambda x: {"tables": sp["table_size"], "headers": sp["header_size"], "footers": sp["header_size"]}.get(x, sp["size"])
        bad = {s: sorted(x for x in w if s < lim(x)) for s, w in sizes.items()}; bad = {s: w for s, w in bad.items() if w}
        add(not bad, f"No proposal text is smaller than {sp['size']}-point." if not bad and not sp["exceptions"] else "Text sizes are within what the solicitation allows." if not bad else "Smaller text: " + "; ".join(f"{s:g}-point in {' and '.join(w)}" for s, w in sorted(bad.items())) + ".")
    if st["spacing"]:
        def ls(p):
            v = p.paragraph_format.line_spacing; z = p.style
            while v is None and z is not None: v = z.paragraph_format.line_spacing; z = z.base_style
            return v if isinstance(v, float) else base.paragraph_format.line_spacing if v is None else None
        got = {round(v, 2) for p in d.paragraphs if p.text.strip() and (p.style is None or p.style.name != NOTE_STYLE) and not p.style.name.startswith("Heading") for v in [ls(p)] if v}
        if got: add(max(got) <= sp["spacing"] + .01 if sp["spacing"] == 1.0 else min(got) >= sp["spacing"] - .01, f"Line spacing is {'single' if got == {1.0} else 'double' if got == {2.0} else ', '.join(f'{x:g}' for x in sorted(got))}.")
    xml = "".join(x._element.xml for s in d.sections for x in (s.footer, s.header))
    num = bool(re.search(r"\bPAGE\b", re.sub(r"<[^>]+>", " ", xml))) or 'w:instr=" PAGE' in xml
    add(True if num else None, "Pages are numbered in the footer." if num else "No page numbers were found in the header or footer.")
    mg = {round(x.inches, 2) for s in d.sections for x in (s.left_margin, s.right_margin, s.top_margin, s.bottom_margin)}
    add(min(mg) >= sp["margin"] - .01, f"Margins are {min(mg):g} inch{'es' if min(mg) != 1 else ''} on every side." if len(mg) == 1 else f"Margins range from {min(mg):g} to {max(mg):g} inches.")
    if notes[0]: out.append({"ok": None, "text": f"{notes[0]} ConstructBid draft note{'s' if notes[0] != 1 else ''} left out of these checks. They are removed from the final file."})
    return {"kind": "docx", "pages": None, "draft_notes": notes[0], "manual": manual(sp, "docx"), "fonts": [{"name": f, "embedded": None} for f in sorted(fonts)], "sizes": sorted(sizes), "results": out, "substituted": False, "ok": all(r["ok"] is not False for r in out)}
