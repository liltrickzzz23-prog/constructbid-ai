"""Reads the text out of one untrusted file. Run as its own process by app/attach.py: no environment (so no secrets), hard
memory, time and file limits, input on stdin, JSON on stdout. It opens no other file and no network connection, runs no
macro, script, form action or embedded object, and never interprets what the text says."""
import sys, io, json, re


def limits():
    try:
        import resource as R
        R.setrlimit(R.RLIMIT_AS, (768 << 20, 768 << 20)); R.setrlimit(R.RLIMIT_CPU, (25, 25)); R.setrlimit(R.RLIMIT_FSIZE, (0, 0)); R.setrlimit(R.RLIMIT_NOFILE, (64, 64)); R.setrlimit(R.RLIMIT_CORE, (0, 0))
    except Exception: pass


MAX_PAGES, MAX_CHARS, MAX_PAGE_CHARS = 400, 2_000_000, 60_000


def pdf(data):
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data), strict=False)
    if r.is_encrypted:
        try: ok = r.decrypt("")
        except Exception: ok = 0
        if not ok: return {"error": "password", "pages": []}
    n = len(r.pages); out = []; total = 0
    for i in range(min(n, MAX_PAGES)):
        note = ""; t = ""; big = False; imgs = 0
        try:
            p = r.pages[i]; w, h = float(p.mediabox.width), float(p.mediabox.height); big = max(w, h) > 1300        # larger than 11 x 17: usually a drawing sheet
            t = (p.extract_text() or "")[:MAX_PAGE_CHARS]
            try: imgs = sum(1 for _, o in ((p.get("/Resources") or {}).get("/XObject") or {}).items() if o.get_object().get("/Subtype") == "/Image")
            except Exception: imgs = 0
        except MemoryError: raise
        except Exception as e: note = type(e).__name__
        total += len(t); out.append({"n": i + 1, "text": t if total <= MAX_CHARS else "", "big": big, "images": imgs, "note": note or ("too much text" if total > MAX_CHARS else "")})
    return {"pages": out, "total_pages": n, "paged": True}


def docx(data):
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(data)); infos = z.infolist()
    if len(infos) > 5000 or sum(i.file_size for i in infos) > 200 << 20 or any(i.file_size > 60 << 20 for i in infos): return {"error": "too_large_inside", "pages": []}
    names = {i.filename for i in infos}
    if "word/document.xml" not in names: return {"error": "not_word", "pages": []}
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    d = Document(io.BytesIO(data)); blocks = [[]]; total = 0
    def put(t):
        nonlocal total
        t = re.sub(r"[ \t]+", " ", t or "").strip()
        if t and total < MAX_CHARS: blocks[-1].append(t); total += len(t)
    for el in d.element.body.iterchildren():
        if el.tag.endswith("}p"):
            p = Paragraph(el, d); 
            if p.style is not None and re.match(r"heading [12]$", p.style.name or "", re.I) and sum(len(x) for x in blocks[-1]) > 200: blocks.append([])
            put(p.text)
        elif el.tag.endswith("}tbl"):
            for row in Table(el, d).rows: put(" | ".join(dict.fromkeys(c.text.replace("\n", " ").strip() for c in row.cells)))
    imgs = sum(1 for n in names if n.startswith("word/media/"))
    return {"pages": [{"n": i + 1, "text": "\n".join(b)[:MAX_PAGE_CHARS * 4], "big": False, "images": 0, "note": "", "head": b[0][:90]} for i, b in enumerate(blocks) if b][:MAX_PAGES],
            "total_pages": len(blocks), "paged": False, "images": imgs, "macros": any(n.lower().endswith("vbaproject.bin") for n in names)}


def xlsx(data):
    """Each worksheet as rows of text. Formulas are not calculated: only values Excel saved are read. Hidden sheets, rows and columns are read and said to be hidden."""
    import zipfile
    from xml.etree import ElementTree as E
    z = zipfile.ZipFile(io.BytesIO(data)); infos = z.infolist(); names = {i.filename for i in infos}
    if len(infos) > 5000 or sum(i.file_size for i in infos) > 200 << 20 or any(i.file_size > 60 << 20 for i in infos): return {"error": "too_large_inside", "pages": []}
    if "xl/workbook.xml" not in names: return {"error": "not_excel", "pages": []}
    def tree(n):
        b = z.read(n)
        if b"<!DOCTYPE" in b[:4000] or b"<!ENTITY" in b: raise ValueError("entities")
        return E.fromstring(b)
    tag = lambda e: e.tag.rsplit("}", 1)[-1]; txt = lambda e: "".join(t.text or "" for t in e.iter() if tag(t) == "t")
    ss = [txt(x) for x in tree("xl/sharedStrings.xml") if tag(x) == "si"] if "xl/sharedStrings.xml" in names else []
    rel = {r.get("Id"): r.get("Target") for r in tree("xl/_rels/workbook.xml.rels")}; pages = []; total = 0; hidden = []; formulas = 0
    sheets = [x for x in tree("xl/workbook.xml").iter() if tag(x) == "sheet"]
    for i, sh in enumerate(sheets[:40]):
        rid = next((v for k, v in sh.attrib.items() if k.endswith("}id")), None); t = (rel.get(rid) or "").lstrip("/"); path = t if t.startswith("xl/") else "xl/" + t
        if sh.get("state") in ("hidden", "veryHidden"): hidden.append(sh.get("name") or "")
        grid = []; note = ""
        try:
            for r in [x for x in tree(path).iter() if tag(x) == "row"][:3000]:
                cells = {}
                for c in r:
                    col = re.match(r"[A-Z]+", c.get("r") or ""); v = next((x.text for x in c if tag(x) == "v"), None); f = any(tag(x) == "f" for x in c); formulas += f and v is None
                    if c.get("t") == "s" and v is not None and v.isdigit() and int(v) < len(ss): v = ss[int(v)]
                    elif c.get("t") == "inlineStr": v = txt(c)
                    if col and v not in (None, ""): cells[col.group(0)] = re.sub(r"\s+", " ", str(v)).strip()[:1500]
                if cells and total < MAX_CHARS: grid.append(cells); total += sum(map(len, cells.values()))
        except (KeyError, ValueError, E.ParseError) as e: note = type(e).__name__
        pages.append({"n": i + 1, "text": "\n".join(" | ".join(g[k] for k in sorted(g, key=lambda k: (len(k), k))) for g in grid)[:MAX_PAGE_CHARS * 4], "big": False, "images": 0, "note": note, "head": (sh.get("name") or "")[:90], "grid": grid[:600]})
    return {"pages": pages, "total_pages": len(sheets), "paged": False, "sheets": True, "hidden": hidden, "uncalculated": formulas, "images": sum(1 for n in names if n.startswith("xl/media/")), "macros": any(n.lower().endswith("vbaproject.bin") for n in names)}


def main():
    limits(); kind = sys.argv[1]; data = sys.stdin.buffer.read()
    try: out = {"pdf": pdf, "docx": docx, "xlsx": xlsx}[kind](data)
    except MemoryError: out = {"error": "memory", "pages": []}
    except Exception as e: out = {"error": "unreadable", "why": type(e).__name__, "pages": []}
    sys.stdout.write(json.dumps(out))


if __name__ == "__main__": main()
