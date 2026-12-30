"""Staging container only (REAL_DOCS=1). Collects real, public SAM.gov construction solicitation files for testing the attachment reader.

Rule, fixed before any file was opened: notices first posted before December 22, 2026, so nothing from
either benchmark window (December 22 onward) can be included. Solicitations and combined synopses in four trade codes, shuffled with a
fixed seed. Uses attachment links already stored with older SAM.gov notices, and solicitation files agencies publish on their own websites, one at a time.
Writes nothing to any database. Prints file details and page text as [REALDOC] lines."""
import os, sys, re, io, json, time, random, hashlib, gzip, base64
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: print("[REALDOC]", *a, flush=True)
WANT = (("238160", "roofing", 5), ("238220", "hvac", 5), ("238210", "electrical", 5), ("236220", "general", 7))
FIRST, LAST, CLOSED = "03/01/2026", "08/31/2026", "2026-12-01"

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1" or os.environ.get("REAL_DOCS") != "1": return
    import httpx
    from app import attach as A, intel as I
    c = httpx.Client(timeout=60, follow_redirects=True, headers={"user-agent": "ConstructBid AI document test (constructbidai.com)"}); rnd = random.Random(20261230); st = {"docs": 0, "chars": 0}
    # The platform's SAM.gov search keys are all refused (expired), so the search route is closed. Attachment links already stored with older notices still open without a key.
    from sqlalchemy import text as T
    from app.database import engine
    with engine.connect() as db:
        for t in ("opportunities", "public_notices"):
            try: P("LINKS", t, [list(r) for r in db.execute(T(f"SELECT left(coalesce(naics,''),6) n, count(*) FROM {t} WHERE resource_links IS NOT NULL AND length(resource_links::text) > 20 AND coalesce(sam_posted_date,'') BETWEEN '2026-01-01' AND '2026-12-21' GROUP BY 1 ORDER BY 2 DESC LIMIT 14"))])
            except Exception as e: P("LINKS", t, type(e).__name__, str(e)[:160]); db.rollback()
        rows = []
        try: rows = db.execute(T("SELECT DISTINCT ON (sam_notice_id) sam_notice_id, title, agency, sam_type, sam_sol_number, sam_posted_date, due_date, naics, resource_links, sam_link, set_aside FROM opportunities WHERE source='sam.gov' AND resource_links IS NOT NULL AND length(resource_links::text) > 20 AND sam_posted_date BETWEEN '2026-01-01' AND '2026-12-21' ORDER BY sam_notice_id")).all()
        except Exception as e: P("rows", type(e).__name__, str(e)[:200])
    ops = [dict(r._mapping) for r in rows]; P("OLDER NOTICES WITH LINKS", len(ops)); rnd.shuffle(ops); seen = set()
    for code, trade, want in WANT:
        got = 0
        for o in [x for x in ops if (x["naics"] or "")[:6] == code and re.search("solicitation|synopsis", x["sam_type"] or "", re.I) and not re.search("presol|sources|special", x["sam_type"] or "", re.I)]:
            if got >= want: break
            b = re.sub(r"\W", "", o["sam_sol_number"] or o["title"] or "").upper()
            if b in seen: continue
            seen.add(b); l = o["resource_links"]; l = json.loads(l) if isinstance(l, str) else l
            meta = {"source": "SAM.gov", "trade": trade, "notice": o["sam_notice_id"], "number": o["sam_sol_number"], "title": o["title"], "agency": o["agency"], "posted": o["sam_posted_date"], "due": o["due_date"], "type": o["sam_type"], "link": o["sam_link"], "set_aside": o["set_aside"]}
            got += send(c, meta, (l or [])[:9], st, A, I)
    for w in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "real_docs_web.json"))):
        if not w.get("collected"): send(c, {k: v for k, v in w.items() if k != "urls"}, w["urls"], st, A, I)
    P("DONE", st["docs"], "documents read"); time.sleep(75)

def send(c, meta, urls, st, A, I):
    files = []; scrub = lambda s: re.sub(r"api_key=[^&\s]+", "api_key=…", str(s))
    for u in urls:
        try: f = c.get(u); time.sleep(.8)
        except Exception as e: files.append({"name": u[-60:], "url": u, "status": type(e).__name__}); continue
        nm = I._filename(f, u); m = {"name": nm, "url": scrub(u), "bytes": len(f.content), "sha256": hashlib.sha256(f.content).hexdigest()[:16], "http": f.status_code}
        if f.status_code != 200 or len(f.content) > 15 << 20: m["status"] = "not used: over 15 MB" if f.status_code == 200 else f"not available, HTTP {f.status_code}"; files.append(m); continue
        kind, why = A.sniff(nm, f.content)
        if kind not in ("pdf", "docx", "xlsx"): m["status"] = f"not supported: {why}"; files.append(m); continue
        x = A.extract(kind, f.content); tx = sum(len(p.get("text") or "") for p in x.get("pages") or []); m.update(kind=kind, total_pages=x.get("total_pages") or len(x.get("pages") or []), error=x.get("error"), chars=tx)
        if tx > 600000 or st["chars"] > 9000000: m["status"] = "not used: too long for this study"; files.append(m); continue
        m["status"] = "read"; m["x"] = x; files.append(m); st["chars"] += tx
    if not any(f.get("status") == "read" and f.get("chars", 0) > 1500 for f in files): P("PASSED OVER", meta.get("trade"), meta.get("notice"), [f.get("status") for f in files]); return 0
    meta["files"] = files; st["docs"] += sum(f.get("status") == "read" for f in files); s = base64.b64encode(gzip.compress(json.dumps(meta).encode(), 9)).decode(); n = (len(s) + 3499) // 3500; P("NOTICE", meta["trade"], meta["notice"], [(f.get("name", "")[:40], f.get("status", "")[:30], f.get("total_pages")) for f in files], n, "lines")
    for i in range(n): print(f"[REALDOCB] {meta['notice']} {i + 1}/{n} {s[i * 3500:(i + 1) * 3500]}", flush=True); time.sleep(.06)
    return 1

if __name__ == "__main__": main()
