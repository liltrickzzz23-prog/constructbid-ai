"""Staging container only (REAL_DOCS=1). Collects real, public SAM.gov construction solicitation files for testing the attachment reader.

Rule, fixed before any file was opened: notices posted March 1 to August 31, 2026 and closed before December 1, 2026, so nothing from
either benchmark window (December 22 onward) can be included. Solicitations and combined synopses in four trade codes, shuffled with a
fixed seed. Uses the published SAM.gov Opportunities API and its own resource links: four searches and about 60 files, one at a time.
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
    c0 = httpx.Client(timeout=40); key = ""
    for slot in ("SAM_ENTITY_API_KEY", "PROD_SAM_KEY", "SAM_PROBE_KEY"):               # the platform's own keys only, never a customer's
        v = os.environ.get(slot) or ""
        if not v: P("KEY", slot, "empty"); continue
        r = c0.get("https://api.sam.gov/opportunities/v2/search", params={"api_key": v, "limit": 1, "postedFrom": FIRST, "postedTo": LAST, "ptype": "o"}); P("KEY", slot, "accepted" if r.status_code == 200 else f"refused, HTTP {r.status_code}", re.sub(r"<[^>]+>", " ", r.text)[:60] if r.status_code != 200 else "")
        if r.status_code == 200: key = v; break
    if not key: P("DONE no working key"); time.sleep(20); return
    c = httpx.Client(timeout=60, follow_redirects=True); rnd = random.Random(20261230); n_doc = 0; chars = 0
    scrub = lambda s: re.sub(r"api_key=[^&\s]+", "api_key=…", str(s))
    for code, trade, want in WANT:
        r = c.get("https://api.sam.gov/opportunities/v2/search", params={"api_key": key, "limit": 400, "postedFrom": FIRST, "postedTo": LAST, "ncode": code, "ptype": "o,k"})
        P("SEARCH", trade, r.status_code, {k: v for k, v in r.headers.items() if k.lower().startswith("x-ratelimit")})
        if r.status_code != 200: P("body", scrub(r.text[:200])); continue
        ops = [o for o in r.json().get("opportunitiesData") or [] if 2 <= len(o.get("resourceLinks") or []) <= 14 and (o.get("responseDeadLine") or "9")[:10] < CLOSED and "2026-03-01" <= (o.get("postedDate") or "")[:10] <= "2026-08-31"]
        ops.sort(key=lambda o: o["noticeId"]); rnd.shuffle(ops); P("CANDIDATES", trade, len(ops), "of", r.json().get("totalRecords")); got = 0; seen = set()
        for o in ops:
            if got >= want: break
            base = re.sub(r"\W", "", (o.get("solicitationNumber") or "")).upper()
            if base in seen: continue
            seen.add(base); files = []
            for u in (o["resourceLinks"] or [])[:9]:
                try: f = c.get(u); time.sleep(.6)
                except Exception as e: files.append({"name": "?", "status": type(e).__name__}); continue
                nm = I._filename(f, u); m = {"name": nm, "url": scrub(u), "bytes": len(f.content), "sha256": hashlib.sha256(f.content).hexdigest()[:16], "http": f.status_code}
                if f.status_code != 200 or len(f.content) > 12 << 20: m["status"] = "not used: over 12 MB" if f.status_code == 200 else "not available"; files.append(m); continue
                kind, why = A.sniff(nm, f.content)
                if kind not in ("pdf", "docx", "xlsx"): m["status"] = f"not supported ({kind or why})"; files.append(m); continue
                x = A.extract(kind, f.content); m.update(kind=kind, total_pages=x.get("total_pages") or len(x.get("pages") or []), error=x.get("error")); tx = sum(len(p.get("text") or "") for p in x.get("pages") or []); m["chars"] = tx
                if tx > 260000 or chars > 6500000: m["status"] = "not used: too long for this study"; files.append(m); continue
                m["status"] = "read"; m["x"] = x; files.append(m); chars += tx
            if not any(f.get("status") == "read" and f.get("chars", 0) > 1500 for f in files): P("PASSED OVER", trade, o["noticeId"], [f.get("status") for f in files]); continue
            got += 1; meta = {"trade": trade, "notice": o["noticeId"], "number": o.get("solicitationNumber"), "title": o.get("title"), "agency": o.get("fullParentPathName"), "posted": o.get("postedDate"), "due": o.get("responseDeadLine"), "type": o.get("type"), "link": o.get("uiLink"), "set_aside": o.get("typeOfSetAsideDescription"), "files": files}
            n_doc += sum(f.get("status") == "read" for f in files); s = base64.b64encode(gzip.compress(json.dumps(meta).encode(), 9)).decode(); m_ = (len(s) + 3499) // 3500; P("NOTICE", trade, o["noticeId"], len(files), "files", m_, "lines")
            for i in range(m_): print(f"[REALDOCB] {o['noticeId']} {i + 1}/{m_} {s[i * 3500:(i + 1) * 3500]}", flush=True); time.sleep(.06)
    P("DONE", n_doc, "documents read"); time.sleep(75)

if __name__ == "__main__": main()
