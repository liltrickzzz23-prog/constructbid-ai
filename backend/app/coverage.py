"""Market coverage check: before a contractor subscribes, show what ConstructBid would actually have found for them.

Uses the stored copy of public SAM.gov notices (public_notices), the same grouping production uses (amendments and
reposts of one procurement count once) and the same recommendation logic customers get. Read only; no AI, no email.

Definitions (every count is unique procurements, not notices):
  strong        a strong fit when its latest notice was posted
  review        worth reviewing, with the work in the contractor's service area (or anywhere, for nationwide firms)
  early         an early notice (sources sought, presolicitation) in the service area that isn't taking bids yet
  open_now      strong or worth reviewing as of today, and still taking bids today
Restricted work the contractor can't pursue (set-asides they don't hold, holders-only task orders, sole-source
notices, cancelled or awarded notices) is never counted. A window is only reported when the stored history covers it
with full records; otherwise the result says so.
"""
import re, time, statistics, threading
from datetime import date, datetime, timedelta
from app import recommend as REC, trades as TR, sync as SYNC, ingest as ING, geo as GEO, engine as ENGINE

POOL_DAYS = 95
CACHE_SECONDS = 6 * 3600
_cache = {"at": 0.0, "pool": None, "meta": None}
_lock = threading.Lock(); _busy = threading.Lock()
_results = {}                       # answers already worked out from the current copy of the notices

# What a prospect can pick. NAICS codes are filled in from the trades (SBA/NAICS manual codes for each trade).
TRADE_NAICS = {"general": ["236220", "236210", "236118"], "renovation": ["236220"], "newbuild": ["236220"], "hvac": ["238220"], "plumbing": ["238220"],
               "mechanical": ["238220"], "electrical": ["238210"], "roofing": ["238160"], "landscaping": ["561730"], "fencing": ["238990"],
               "paving": ["237310", "238990"], "concrete": ["238110"], "sitework": ["238910"], "demolition": ["238910"], "painting": ["238320"],
               "flooring": ["238330"], "masonry": ["238140"], "carpentry": ["238310", "238350"], "glazing": ["238150"], "structural": ["238120"],
               "fireprot": ["238220"], "firealarm": ["238210"], "abatement": ["562910"], "elevator": ["238290"], "roads": ["237310"],
               "water": ["237110"], "marine": ["237990"], "dam": ["237990"]}
TRADE_CHOICES = [{"key": k, "label": TR.NAME[k][0].upper() + TR.NAME[k][1:]} for k in TRADE_NAICS if k in TR.NAME]
CERT_CHOICES = ["8(a)", "SDVOSB", "VOSB", "WOSB", "EDWOSB", "HUBZone"]

def _construction(n):
    return SYNC.construction_scope(n.get("naics"), n.get("psc_code")) or SYNC.trade_titled(n)

def _full(d):
    return bool(d) and "agency" in d and "set_aside" in d

def build_pool(se, today=None):
    """Construction notices posted in the last POOL_DAYS days, or still active, grouped into procurements."""
    from app.database import PublicNotice
    from sqlalchemy import or_
    today = today or date.today()
    frm = (today - timedelta(days=POOL_DAYS)).isoformat()
    notices = []; stubs = []; first_stored = None
    q = se.query(PublicNotice.notice_id, PublicNotice.naics, PublicNotice.posted_date, PublicNotice.active, PublicNotice.data,
                 PublicNotice.description_text, PublicNotice.source).filter(or_(PublicNotice.posted_date >= frm, PublicNotice.active != "No"))
    archive_from = None
    for nid, na, posted, active, d, desc, src in q.yield_per(2000):
        d = dict(d or {})
        if not _full(d):
            if (posted or "") >= frm and ((na or "").startswith("23") or na in SYNC.CONSTRUCTION_EXTRA_NAICS): stubs.append((posted or "")[:10])
            continue
        if ING.stage_key(d.get("sam_type"), d.get("title")) == "award": continue
        if not _construction(d): continue
        d["sam_notice_id"] = nid; d["sam_active"] = active or d.get("sam_active"); d["_desc"] = " ".join((desc or d.get("hist_desc") or "").split())[:3000]
        d["sam_posted_date"] = d.get("sam_posted_date") or posted or ""
        notices.append(d)
    from app.database import PublicNotice as PN
    fs = se.query(PN.first_seen_at).filter(or_(PN.source.is_(None), PN.source != "archive")).order_by(PN.first_seen_at).first()
    from sqlalchemy import func
    af = se.query(func.min(PN.posted_date)).filter(PN.source == "archive").scalar()
    archive_from = af[:10] if af else None
    first_stored = fs[0].date() if fs and fs[0] else None
    # group the way production does: same office and number with agreeing titles; the latest notice stands for the group
    by = {}
    for n in sorted(notices, key=lambda x: x.get("sam_posted_date") or ""):
        k = ING.group_key(n); g = by.setdefault(k, [])
        for grp in g:
            if ING.same_procurement(grp[-1], n): grp.append(n); break
        else: g.append([n])
    procs = [grp for gs in by.values() for grp in gs]
    # History is complete from the later of: when storing began, and the last week where pruned stub records exist.
    # With SAM.gov's archived notices filled in, history is complete from the earliest archived week; otherwise only
    # from the day central storage began (older notices that were archived before then would be missing).
    hist_from = first_stored or today
    if archive_from:
        try: hist_from = min(hist_from, date.fromisoformat(archive_from) + timedelta(days=7))
        except ValueError: pass
    if stubs:
        last_stub = max(stubs)
        try: hist_from = max(hist_from, date.fromisoformat(last_stub) + timedelta(days=1))
        except ValueError: pass
    meta = {"built": datetime.utcnow().isoformat() + "Z", "notices": len(notices), "procurements": len(procs), "stub_records": len(stubs),
            "history_from": hist_from.isoformat(), "archive_from": archive_from, "first_stored": first_stored.isoformat() if first_stored else None}
    return procs, meta

def _rebuild(se):
    p, m = build_pool(se); _cache["pool"], _cache["meta"] = p, m; _cache["at"] = time.time(); _results.clear()

def _refresh_later():
    """Rebuild while visitors keep getting the copy they have. Only one rebuild at a time."""
    if not _busy.acquire(blocking=False): return
    def go():
        from app import database as D
        se = None
        try: se = D.SessionLocal(); _rebuild(se)
        except Exception as e: print("[COVERAGE] refresh failed", type(e).__name__, flush=True); _cache["at"] = time.time() - CACHE_SECONDS + 600     # try again in ten minutes
        finally:
            if se: se.close()
            _busy.release()
    threading.Thread(target=go, daemon=True).start()

def get_pool(se, force=False):
    if not force and _cache["pool"] is not None:
        if time.time() - _cache["at"] > CACHE_SECONDS: _refresh_later()
        return _cache["pool"], _cache["meta"]
    with _lock:
        if force or _cache["pool"] is None: _rebuild(se)
        return _cache["pool"], _cache["meta"]

def place(n, today):
    """Every state the notice's work could be in, or None when it is abroad. The same reading recommend() does, kept
    with the notice because it doesn't depend on who is asking."""
    if "_place" not in n:
        st, foreign, _, many = REC.locate(_opp(n, today), n.get("_desc") or "", None); n["_place"] = None if foreign else tuple(many or ([st] if st else []))
    return n["_place"]

def _scope(n):
    if "_scope" not in n: n["_scope"] = TR.notice_scope({"title": n.get("title"), "naics": n.get("naics")}, "")
    return n["_scope"]

def profile_from(inp):
    """Clean a prospect's answers into the company profile shape recommend() uses."""
    trades = [t for t in (inp.get("trades") or []) if t in TRADE_NAICS][:8]
    services = [s.strip()[:60] for s in re.split(r"[,;\n]", inp.get("services") or "") if s.strip()][:12]
    naics = sorted({c for t in trades for c in TRADE_NAICS[t]})
    regions = [str(r).strip().upper()[:20] for r in (inp.get("states") or []) if str(r).strip()][:60]
    if inp.get("nationwide"): regions = ["NATIONWIDE"]
    certs = [c for c in (inp.get("certifications") or []) if c in CERT_CHOICES]
    try: bond = max(0.0, min(float(inp.get("bonding_capacity") or 0), 5e9))
    except (TypeError, ValueError): bond = 0.0
    sb = inp.get("small_business")
    zipc = re.sub(r"\D", "", str(inp.get("business_zip") or ""))[:5]
    return {"name": "Coverage check", "naics": naics, "services": [TR.NAME[t] for t in trades] + services, "certifications": certs,
            "certs_confirmed": True, "regions": regions, "bonding_capacity": bond,
            "small_business": sb if isinstance(sb, bool) else None, "business_zip": zipc if len(zipc) == 5 else ""}, trades

def _opp(n, today):
    o = {"title": n.get("title") or "", "naics": n.get("naics") or "", "set_aside": n.get("set_aside") or "", "due_date": n.get("due_date") or "",
         "location": n.get("pop_state") or "", "pop_state": n.get("pop_state") or "", "pop_city": n.get("pop_city") or "", "pop_zip": n.get("pop_zip") or "",
         "pop_country": n.get("pop_country") or "", "value": n.get("value") or 0, "sam_type": n.get("sam_type") or "", "sam_active": n.get("sam_active") or "",
         "sam_posted_date": n.get("sam_posted_date") or "", "psc_code": n.get("psc_code") or "", "scope": "", "agency": n.get("agency") or ""}
    k = ING.stage_key(o["sam_type"], o["title"]); st = ING.STAGES[k]
    o["stage"] = {"key": k, "label": st["label"], "means": st["means"], "action": st["action"], "accepting": st["accepting"],
                  "open": ING.is_open(o, today), "cancelled": bool(re.search(r"\bcancel+ed\b|\bcancellation\b", o["title"], re.I))}
    return o

def _tier(r, cd):
    k = r["key"]; g = r["geo"]["class"]
    if k == "strong": return "strong"
    if k == "review" and (g == "in_area" or (GEO.is_nationwide(cd) and g not in ("foreign",))): return "review"
    if k == "watch" and g == "in_area": return "early"
    return None

def _d(s):
    try: return date.fromisoformat((s or "")[:10])
    except ValueError: return None

def assess(procs, meta, inp, today=None):
    import json as _j
    cd, trades = profile_from(inp); day = today or date.today()
    k = _j.dumps([cd, trades, bool(inp.get("nationwide")), day.isoformat(), meta.get("built")], sort_keys=True, default=str)
    if k not in _results or procs is not _cache["pool"]:
        out = _assess(procs, meta, inp, cd, trades, day)
        if procs is not _cache["pool"]: return out
        if len(_results) > 300: _results.clear()
        _results[k] = out
    return _j.loads(_j.dumps(_results[k], default=str))

def _assess(procs, meta, inp, cd, trades, today):
    if not trades and not cd["services"]: return {"error": "Pick at least one trade."}
    if not cd["regions"]: return {"error": "Pick the states you work in, or choose nationwide."}
    ct = {k for k, v in TR.company_trades(cd).items() if v[0] == "service"}
    found = []; anywhere = GEO.is_nationwide(cd)
    for grp in procs:
        n = grp[-1]
        by_naics = SYNC._naics_match(n.get("naics") or "", cd["naics"])
        prim, _, src = _scope(n)
        by_trade = src.startswith("the title") and bool(prim) and TR.title_covers(ct, prim)
        if not (by_naics or by_trade): continue
        first = _d(grp[0].get("sam_posted_date")); last = _d(n.get("sam_posted_date"))
        if not first or not last or first > today: continue
        if not anywhere:                      # only work in the contractor's own states is ever counted, so nothing else needs the full reading
            pl = place(n, today)
            if not pl or not any(GEO.geo_class(x, cd) == "in_area" for x in pl): continue
        then = ENGINE.recommend(_opp(n, last), cd, text=n.get("_desc") or "", today=last)     # as it looked when posted
        t_then = _tier(then, cd)
        may = (not n.get("due_date") or (_d(n.get("due_date")) or today) >= today) and (n.get("sam_active") or "").lower() != "no" and ING.is_open(_opp(n, today), today) is not False
        now = ENGINE.recommend(_opp(n, today), cd, text=n.get("_desc") or "", today=today) if may else None    # as it stands today (same pipeline as the app)
        t_now = _tier(now, cd) if may else None; open_now = may and t_now in ("strong", "review") and now["key"] != "closed"
        if not t_then and not open_now: continue
        found.append({"first": first, "tier": t_then, "open_now": bool(open_now), "now_tier": t_now, "n": n, "r": now if open_now else then, "versions": len(grp)})
    hist_from = _d(meta.get("history_from")) or today
    windows = {}
    for w in (30, 60, 90):
        start = today - timedelta(days=w)
        if start < hist_from:
            windows[str(w)] = {"available": False, "days_stored": max(0, (today - hist_from).days)}; continue
        inw = [f for f in found if f["first"] > start and f["tier"]]
        c = {t: sum(1 for f in inw if f["tier"] == t) for t in ("strong", "review", "early")}
        windows[str(w)] = {"available": True, **c, "relevant": c["strong"] + c["review"]}
    open_now = [f for f in found if f["open_now"]]
    best = max((w for w in ("90", "60", "30") if windows[w].get("available")), key=int, default=None)
    rate = None
    if best:
        w = windows[best]; days = int(best)
        rel_dates = sorted(f["first"] for f in found if f["tier"] in ("strong", "review") and f["first"] > today - timedelta(days=days))
        gaps = [(b - a).days for a, b in zip(rel_dates, rel_dates[1:])]
        rate = {"window_days": days, "strong_per_month": round(w["strong"] * 30 / days, 1), "relevant_per_month": round(w["relevant"] * 30 / days, 1),
                "median_days_between": statistics.median(gaps) if gaps else None}
    if rate and windows["30"].get("available"):
        rate["strong_per_month_30d"] = float(windows["30"]["strong"])
    verdict = _verdict(rate, len(open_now), windows)
    ex = sorted(open_now, key=lambda f: (f["now_tier"] != "strong", f["n"].get("due_date") or "9999"))[:3]
    since = today - timedelta(days=int(best)) if best else today
    hist = sorted([f for f in found if f["tier"] == "strong" and not f["open_now"] and f["first"] > since], key=lambda f: f["first"], reverse=True)
    seen_t = set(); picked = []
    for f in ex + hist:                     # one example per title: repeated notices for similar work aren't separate examples
        t = _clean_title(f["n"].get("title") or "").lower()[:60]
        if t in seen_t: continue
        seen_t.add(t); picked.append(f)
    ex, hist = [f for f in picked if f["open_now"]][:3], [f for f in picked if not f["open_now"]]
    hist = hist[:max(0, 4 - len(ex))]
    def card(f):
        n = f["n"]; r = f["r"]
        return {"title": _clean_title(n.get("title") or "")[:140], "agency": (n.get("agency") or "").split(".")[-1].strip()[:80] or (n.get("agency") or "")[:80],
                "place": ", ".join(x for x in (n.get("pop_city"), n.get("pop_state") or n.get("pop_country")) if x), "posted": f["first"].isoformat(),
                "due": (n.get("due_date") or "")[:10], "status": "open" if f["open_now"] else "past", "fit": "strong" if (f["now_tier"] if f["open_now"] else f["tier"]) == "strong" else "review",
                "headline": r.get("headline") or r.get("label") or "", "set_aside": n.get("set_aside") or "", "sam_url": f"https://sam.gov/opp/{n.get('sam_notice_id')}/view",
                "versions": f["versions"], "eligibility": (r.get("assess") or {}).get("eligibility") or "",
                "confirm": next((c["text"] for c in (r.get("assess") or {}).get("checks") or [] if c["status"] in ("check", "unknown") and c["dim"] in ("eligibility", "location")), "")[:220]}
    return {"profile": {"trades": [TR.NAME[t] for t in trades], "services": cd["services"][len(trades):], "states": cd["regions"], "certifications": cd["certifications"],
                        "bonding_capacity": cd["bonding_capacity"], "naics": cd["naics"], "trade_keys": trades},
            "windows": windows, "rate": rate, "open_now": {"total": len(open_now), "strong": sum(1 for f in open_now if f["now_tier"] == "strong"),
                         "to_confirm": sum(1 for f in open_now if ((f["r"].get("assess") or {}).get("eligibility") == "unconfirmed"))},
            "limits": ("The checker uses the same matching as the app, but knows less about you: unless you answered them here, it doesn't know "
                       "your business location or whether you are small under each NAICS size standard, so opportunities that depend on those show as "
                       "'to confirm'. It reads notice text only, not attachments, and covers federal SAM.gov notices only."),
            "verdict": verdict, "examples": [card(f) for f in ex + hist], "data": {"history_from": meta.get("history_from"), "as_of": today.isoformat(),
            "source": "SAM.gov contract opportunities (federal only)"}}

def _clean_title(t):
    t = re.sub(r"^[A-Z0-9]{1,4}\s*--\s*", "", t)
    t = re.sub(r"^\W*(\*+[^*]*\*+|(amendment|amd|mod(ification)?)\s*#?\s*\d*\s*[-:\u2013]|update[d]?\s*[-:])\s*", "", t, flags=re.I)
    return t.strip(" -*") or t

def _verdict(rate, open_n, windows):
    if not rate:
        return {"level": "unknown", "title": "Not enough history yet to judge your market",
                "text": "We haven't stored enough past notices to give you a fair monthly number. Join the list and we'll send you the result once we have it."}
    s = min(rate["strong_per_month"], rate.get("strong_per_month_30d", rate["strong_per_month"]))   # the more cautious of recent and longer history
    if s >= 4:
        return {"level": "good", "title": "There's steady federal work in your market",
                "text": "Recent history shows a steady flow of strong matches. That's enough for ConstructBid to be worth trying."}
    if s >= 1:
        return {"level": "limited", "title": "Your market is limited right now",
                "text": "You'd see a few good leads a month, not a steady flow. A trial will show whether they're worth it to you, or you can wait until we cover more of your market."}
    return {"level": "thin", "title": "Very little federal work matches you right now",
            "text": "We found fewer than one strong match a month. We don't recommend subscribing yet. Join the list and we'll tell you when we cover more of your market, including state and local work."}
