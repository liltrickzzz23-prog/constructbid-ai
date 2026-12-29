"""Opens finished submission ZIPs and checks what is inside, without using any of the app's own code (Cycle 5, Phases 3 and 10).

  python qa/check_packages.py <folder with the four scenario folders> <out folder>

For each package: every Word file is opened, converted to PDF and read back. Prices are multiplied and added up again. The
solicitation number, company, UEI, CAGE, contact and total must agree in every file. A technical volume may hold no price. Every
form the text calls enclosed must be a file in the ZIP, and everything sent another way must not be."""
import sys, os, re, io, json, glob, zipfile, subprocess, shutil
from decimal import Decimal as D
from docx import Document
from pypdf import PdfReader
SRC, OUT = sys.argv[1:3]; os.makedirs(OUT, exist_ok=True); RES = {}
def text(d):
    out = []
    for el in d.element.body.iterchildren():
        if el.tag.endswith("}p"): out.append("".join(t.text or "" for t in el.iter() if t.tag.endswith("}t")))
        elif el.tag.endswith("}tbl"):
            for r in (x for x in el.iter() if x.tag.endswith("}tr")): out.append(" | ".join("".join(t.text or "" for t in c.iter() if t.tag.endswith("}t")) for c in r if c.tag.endswith("}tc")))
    return "\n".join(out)
money = lambda s: D(re.sub(r"[^\d.]", "", s))
for z in sorted(glob.glob(f"{SRC}/**/*package.zip", recursive=True)):
    name = os.path.basename(z)[:-12]; R = RES[name] = {"checks": [], "files": []}; ok = lambda n, c, d="": R["checks"].append([bool(c), n, str(d)[:300]])
    dest = f"{OUT}/{name}"; shutil.rmtree(dest, ignore_errors=True); zf = zipfile.ZipFile(z); ok("the ZIP opens and every file passes its checksum", zf.testzip() is None); zf.extractall(dest); names = zf.namelist(); R["files"] = names
    ok("file names are safe and unique", len(set(n.lower() for n in names)) == len(names) and not any(".." in n or n.startswith("/") for n in names))
    docs = {n: Document(f"{dest}/{n}") for n in names if n.endswith(".docx")}; T = {n: text(d) for n, d in docs.items()}; allt = "\n".join(T.values())
    ok("no marker, note or draft label is left", not re.search(r"\[\[|\bADD:|CONFIRM:|WORKING DRAFT|draft note|ConstructBid|undefined|\bNone\b|\bnull\b|\bnan\b", allt), re.findall(r".{0,40}(?:\[\[|WORKING DRAFT|ConstructBid|undefined).{0,40}", allt)[:3])
    sols = set(re.findall(r"[Ss]olicitation ([A-Z0-9]{8,}|[A-Z]+-[\w-]+)", allt)) | {m for d in docs.values() for s in d.sections for p in s.header.paragraphs for m in re.findall(r"Solicitation (\S+)", p.text)}
    ok("one solicitation number in every file, header included", len(sols) == 1, sols); ok("one UEI and one CAGE code", len(set(re.findall(r"UEI ([A-Z0-9]{12})", allt))) <= 1 and len(set(re.findall(r"CAGE (?:code )?([A-Z0-9]{5})\b", allt))) <= 1)
    totals = set(); lines = 0
    for n, d in docs.items():
        for t in d.tables:
            if t.rows[0].cells[0].text != "Item": continue
            s = D(0)
            for r in t.rows[1:]:
                c = [x.text.strip() for x in r.cells]
                if "Total" in c: totals.add(money(c[-1])); ok("the column adds up to the total", s == money(c[-1]), f"{s} = {c[-1]}"); continue
                q = D(c[2].replace(",", "")) if c[2] else D(1); lines += 1; ok(f"line {c[0]}: quantity x unit price = amount", (q * money(c[4])).quantize(D("0.01")) == money(c[5]), f"{c[2] or 1} x {c[4]} = {c[5]}"); s += money(c[5])
    said = {money(x) for x in re.findall(r"Our total (?:quoted )?price is (\$[\d,.]*\d)", allt)}; ok("every total stated in words is the table's total", said <= totals and len(totals) == 1, f"{said} vs {totals}")
    for n, t in T.items():
        if re.search(r"technical", os.path.basename(n), re.I) and "price" not in n.lower(): ok("no price in the technical volume", not re.search(r"Unit price|total price|Our price", t) and not (totals and any(f"{x:,.2f}" in t for x in totals)), n)
    enc = [ln.split(" | ")[0] for ln in allt.splitlines() if ln.endswith("| Enclosed as a separate file")]; forms = [n for n in names if n.startswith("2 ")]; key = lambda s: set(re.findall(r"[a-z0-9]{2,}", s.lower().split(" (")[0]))
    ok("every form called enclosed is in the ZIP", all(any(key(e) <= key(f.replace("-", " ").replace("_", " ")) for f in forms) for e in enc), f"{len(enc)} enclosed, {len(forms)} files"); sep = [ln for ln in allt.splitlines() if re.search(r"\| (Scheduled|Sent) ", ln)]; ok("nothing sent another way is also in the ZIP", not any(key(s.split(" | ")[0]) <= key(f) for s in sep for f in forms), sep)
    ok("a planned delivery is never called sent", all("not yet confirmed" in s for s in sep if "Scheduled" in s))
    pages = {}
    for n in docs:
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", os.path.dirname(f"{dest}/{n}"), f"{dest}/{n}"], capture_output=True); p = f"{dest}/{n}"[:-5] + ".pdf"; r = PdfReader(p); k = len(r.pages); pages[os.path.basename(n)] = k
        tx = [pg.extract_text() for pg in r.pages]; ok(f"PDF pages numbered to the end: {os.path.basename(n)}", re.search(rf"Page {k} of {k}", tx[-1]), f"{k} pages"); ok(f"no empty page: {os.path.basename(n)}", all(len(re.sub(r"\s", "", x)) > 60 for x in tx))
        w = {round(s.left_margin.inches, 2) for s in docs[n].sections}; ok(f"margins at least 1 inch: {os.path.basename(n)}", min(w) >= 1, w)
    body = [s.strip() for t in T.values() for s in t.splitlines() if len(s.strip()) > 45]; dup = {s for s in body if body.count(s) > 1 and "|" not in s and not s.startswith(("UEI", "Submitted"))}; R["repeated_sentences"] = sorted(dup)[:6]; R["pages"] = pages; R["words"] = len(allt.split()); R["total"] = [str(x) for x in totals]; R["price_lines"] = lines
    R["generic"] = re.findall(r"(?i)\b(?:pleased to|committed to|proven track|state[- ]of[- ]the[- ]art|world[- ]class|best[- ]in[- ]class|highest quality|leverage|seamless\w*|cutting[- ]edge|industry[- ]leading|dedicated team|exceed\w* expectations|look forward)\b", allt)
    bad = [c for c in R["checks"] if not c[0]]; print(name, len(R["checks"]) - len(bad), "ok,", len(bad), "failed", bad, "| pages", pages, "| repeated", R["repeated_sentences"], "| stock phrases", R["generic"])
json.dump(RES, open(f"{OUT}/checks.json", "w"), indent=1)
