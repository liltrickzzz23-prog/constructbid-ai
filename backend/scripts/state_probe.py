"""Staging only, read only: look at public state procurement pages for volume research. Never logs in, never
submits forms, one request at a time with a pause, honours robots.txt. Runs when STATE_PROBE=1 and
COPY_TARGET_IS_PREVIEW=1. Prints [STATEPROBE] lines. Writes nothing to any database."""
import os, re, sys, time, json, html
P = lambda *a: print("[STATEPROBE]", *a, flush=True)
UA = os.environ.get("STATE_PROBE_UA", "ConstructBid-research/0.1 (read-only market research)")

def robots_ok(c, url, cache={}):
    from urllib.parse import urlsplit
    from urllib import robotparser
    u = urlsplit(url); root = f"{u.scheme}://{u.netloc}"
    if root not in cache:
        rp = robotparser.RobotFileParser()
        try:
            r = c.get(root + "/robots.txt", timeout=20)
            txt = r.text if r.status_code == 200 else ""
            P("robots", root, r.status_code, txt[:600].replace("\n", " | "))
            rp.parse(txt.splitlines())
        except Exception as e:
            P("robots", root, "error", type(e).__name__); rp.parse([])
        cache[root] = rp
    return cache[root].can_fetch(UA, url)

def show(c, url, method="GET", data=None, headers=None, maxlen=int(os.environ.get("STATE_PROBE_MAX", "3000"))):
    if not robots_ok(c, url): P("SKIP (robots.txt disallows)", url); return None
    time.sleep(2)
    try:
        r = c.request(method, url, content=data, headers=headers or {}, timeout=45)
    except Exception as e:
        P("ERR", url, type(e).__name__, str(e)[:200]); return None
    ct = r.headers.get("content-type", "")
    P(method, url, r.status_code, ct, len(r.content))
    body = r.text
    if "json" in ct:
        P("JSON", body[:maxlen].replace("\n", " "))
    else:
        links = sorted(set(re.findall(r'''(?:href|src|action)=["']([^"']+)["']''', body)))
        keep = [l for l in links if re.search(r"(?i)json|\.ss|api|export|csv|xls|rss|search|opportun|solicit|esbd|page|paging|jsp|terms|use", l)]
        P("LINKS", json.dumps(keep[:150]))
        txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", body))))
        P("TEXT", txt[:maxlen])
        scripts = re.findall(r"(?is)<script[^>]*>(.*?)</script>", body)
        hits = sorted(set(u for s in scripts for u in re.findall(r"""["']((?:https?:)?/[^"' ]*(?:\.ss|/api/|json|service|Service)[^"' ]*)["']""", s)))
        if hits: P("SCRIPT-URLS", json.dumps(hits[:80]))
    return r

def main():
    if os.environ.get("STATE_PROBE") != "1" or os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": return
    import httpx
    urls = [u.strip() for u in os.environ.get("STATE_PROBE_URLS", "").split("||") if u.strip()]
    with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True) as c:
        for u in urls[:20]:
            if u.startswith("POST "):
                _, url, body = u.split(" ", 2)
                show(c, url, "POST", data=body.encode(), headers={"content-type": "application/json"})
            else:
                show(c, u)

if __name__ == "__main__":
    try: main()
    except Exception as e: P("failed", type(e).__name__, str(e)[:300])
