"""Staging only, read-only: reproduce what Mac saw in his walkthrough (company "Atlantic Mechanical & Construction").
Prints the profile (no personal data), how every page counts its records, and the notice text and saved analysis
behind the DSCR Building 70 roof and the NIH MACC examples. Writes nothing. Prints [WALK] lines."""
import os, sys, re, json, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def P(*a): print("[WALK]", *a, flush=True)

def ui_bucket(x):
    s = x.get("status") or "new"
    if s in ("pursuing", "submitted", "passed"): return s
    if s in ("won", "lost"): return "done"
    if x.get("closed"): return "closed"
    k = x["rec"]["key"]
    if k in ("ineligible", "outside", "weak"): return "notfit"
    if k == "noloc": return "checkloc"
    if k == "sub": return "sub"
    return "review"

def window(text, pat, w=220):
    out = []
    for m in re.finditer(pat, text or "", re.I):
        a = max(0, m.start() - w); b = min(len(text), m.end() + w)
        out.append(re.sub(r"\s+", " ", text[a:b]))
        if len(out) >= 3: break
    return out

def main():
    if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": P("not staging"); return
    from fastapi.testclient import TestClient
    import app.main as M
    from app.database import SessionLocal, Company, User, Opportunity, NoticeAnalysis, CompanyAnalysis
    se = SessionLocal()
    # Holdout guard (benchmark/HOLDOUT2.md): development data must stop before Dec 22, 2026.
    late = se.query(Opportunity).filter(Opportunity.sam_posted_date >= "2026-12-22").count()
    P("holdout guard: notices posted on or after 2026-12-22 in staging:", late)
    if late: P("STOP: staging holds holdout-period notices; development must not read them."); se.close(); return
    cos = [c for c in se.query(Company).all() if "atlantic mechanical" in (c.name or "").lower()]
    if not cos: P("company not found"); return
    co = cos[-1]; u = se.query(User).filter(User.company_id == co.id).first()
    cd = M.c2d(co)
    P("company", co.id, "| trial ends", co.trial_ends_at, "| created", co.created_at if hasattr(co, "created_at") else "")
    P("profile", json.dumps({k: cd.get(k) for k in ("naics", "services", "regions", "certifications", "bonding_capacity")}))
    st = se.get(M.CompanySetting, co.id)
    P("geo scope", M.geo_scope(se, cd), "| saved", bool(st and st.geo_scope), "| default", M.GEO.default_scope(cd))
    se.close()
    c = TestClient(M.app, base_url="https://" + (os.environ.get("RAILWAY_PUBLIC_DOMAIN") or "testserver"))
    c.cookies.set("cb_preview", M._hash_pw(os.environ.get("PREVIEW_PASSWORD", "")))
    h = {"Authorization": "Bearer " + M.ct(u.id, co.id, getattr(u, "session_version", 0) or 0)}
    opps = c.get("/api/opportunities", headers=h).json()
    from datetime import date
    for x in opps:
        x["closed"] = (x.get("fit") or {}).get("label") in ("Closed", "Appears cancelled") or (x.get("due_date") and x["due_date"][:10] < date.today().isoformat()) or x["rec"]["key"] == "closed"
    P("records", len(opps))
    P("buckets", dict(collections.Counter(ui_bucket(x) for x in opps)))
    P("rec keys (all)", dict(collections.Counter(x["rec"]["key"] for x in opps)))
    # Before/after the second-stage assessment: frozen_key is what the frozen engine alone said.
    def before(x): return ((x["rec"].get("assess") or {}).get("frozen_key")) or x["rec"]["key"]
    def ui_bucket_before(x):
        y = dict(x); y["rec"] = dict(x["rec"], key=before(x)); return ui_bucket(y)
    P("BEFORE buckets", dict(collections.Counter(ui_bucket_before(x) for x in opps)))
    P("AFTER buckets", dict(collections.Counter(ui_bucket(x) for x in opps)))
    P("assessed", sum(1 for x in opps if x["rec"].get("assess")), "of", len(opps))
    for x in [x for x in opps if before(x) != x["rec"]["key"] and not x["closed"]][:30]:
        P("changed:", before(x), "->", x["rec"]["key"], "|", x["title"][:70], "|", (x["rec"].get("blocker") or {}).get("text", "")[:110])
        P("   because:", ((x["rec"].get("blocker") or {}).get("quote") or "")[:400])
    P("server summary", json.dumps(c.get("/api/summary", headers=h).json()))
    # The actionable leads one by one: eligibility status and what is still open (Mac's Dec 24 audit request).
    for x in opps:
        if x.get("insight_group") != "actionable": continue
        a = x["rec"].get("assess") or {}
        open_q = [ck["text"][:150] for ck in a.get("checks") or [] if ck.get("status") in ("check", "unknown", "blocker") and ck.get("dim") in ("eligibility", "location", "size")]
        P("actionable:", x["rec"]["key"], "|", a.get("eligibility"), "|", x["title"][:60], "|", x.get("pop_state") or x.get("location"), "| due", x.get("due_date"),
          "| set-aside", x.get("set_aside") or "none", "| stage", (x.get("stage") or {}).get("label") or (x.get("stage") or {}).get("key"), "| open:", " || ".join(open_q) or "none")
    for x in opps:
        g = x.get("insight_group")
        if g in ("uncertain", "blocked", "subcontract"):
            P("group:", g, "|", x["rec"]["key"], "|", x["title"][:60], "| stage", (x.get("stage") or {}).get("key"), "| due", x.get("due_date"))
    P("server buckets match probe", all(x.get("bucket") == ui_bucket(x) for x in opps), "| mismatches", [(x["title"][:40], x.get("bucket"), ui_bucket(x)) for x in opps if x.get("bucket") != ui_bucket(x)][:8])
    me = c.get("/api/me", headers=h).json() if c.get("/api/me", headers=h).status_code == 200 else {}
    rc = c.get("/api/recompetes?refresh=true", headers=h).json()
    rr = rc.get("recompetes") or []
    P("recompetes", len(rr), "| cap", (rc.get("filters") or {}).get("max_value"), "| complete", (rc.get("retrieval") or {}).get("complete"), "| note", rc.get("note"))
    P("recompete values by band", dict(collections.Counter(next(lab for lim, lab in ((150e3, "<150K"), (350e3, "150-350K"), (750e3, "350-750K"), (1.5e6, "750K-1.5M"), (3e6, "1.5-3M"), (9e18, "3M+")) if (x.get("value") or 0) < lim) for x in rr)))
    P("recompetes with description", sum(1 for x in rr if x.get("description")), "| with recurrence label", sum(1 for x in rr if x.get("recurrence")))
    for x in rr[:5]: P("  rc:", x.get("end_date"), "|", round(x.get("value") or 0), "|", (x.get("description") or "")[:90], "|", x.get("length"), "|", x.get("recurrence"))
    P("trial shown", json.dumps({k: (me.get("company") or me).get(k) for k in ("plan_status", "trial_days_left", "trial_ends_at")}))
    P("scope kinds (open)", dict(collections.Counter(((x["rec"].get("assess") or {}).get("scope") or {}).get("kind") for x in opps if not x["closed"])))
    op = [x for x in opps if not x["closed"]]
    P("rec keys (not closed)", dict(collections.Counter(x["rec"]["key"] for x in op)))
    P("fit.practical among not closed", sum(1 for x in op if (x.get("fit") or {}).get("practical")), "| practical & strong", sum(1 for x in op if (x.get("fit") or {}).get("practical") and x["rec"]["key"] == "strong"))
    P("insights 'where' (not closed, by state)", collections.Counter((x.get("pop_state") or "?") for x in op).most_common(10))
    rel = [x for x in op if ui_bucket(x) in ("review", "pursuing", "submitted", "sub", "checkloc")]
    P("relevant open by state", collections.Counter((x.get("pop_state") or "?") for x in rel).most_common(10))
    P("geo classes among strong", collections.Counter((x["rec"].get("geo") or {}).get("class") for x in op if x["rec"]["key"] == "strong"))
    strong = [x for x in op if x["rec"]["key"] == "strong" and (x.get("status") or "new") == "new"]
    for x in strong[:14]:
        P("strong:", x["title"][:70], "|", x.get("pop_state"), "|", x.get("naics"), "|", x["rec"]["trade"].get("score"), "|", (x["rec"].get("blocker") or {}).get("text", "")[:80])
    for x in [x for x in opps if re.search(r"rental|rent\b|lease", x["title"] or "", re.I)][:8]:
        P("rental-like:", x["title"][:80], "|", x["rec"]["key"], "|", x.get("naics"), "| psc", x.get("psc_code"))
    se = SessionLocal()
    # 4D (Dec 24 assignment): every notice with a mileage rule, with its own wording, amendments and place of performance.
    from app import assess as ASSESS
    for o in se.query(Opportunity).filter(Opportunity.company_id == co.id).all():
        t = o.description_text or ""
        lim = ASSESS.distance_limits(t)
        if not lim: continue
        P("distance:", o.title[:70], "| sol", o.sam_sol_number, "| notice", o.sam_notice_id, "| posted", o.sam_posted_date, "| type", o.sam_type,
          "| pop", o.pop_city, o.pop_state, o.pop_zip, "| rules", [(d["miles"], d["of"], d["mandatory"]) for d in lim])
        for d in lim: P("   quote:", d["quote"][:400])
        for m in re.finditer(r"amendment[^.]{0,200}(mile|place of business)[^.]{0,120}", t, re.I): P("   amendment mention:", m.group(0)[:300])
    for pat in (r"DSCR.*(B70|Building 70|BLDG 70)|Building 70 Roof", r"NIH.*(MACC|MULTIPLE.AWARD)"):
        hits = [o for o in se.query(Opportunity).filter(Opportunity.company_id == co.id).all() if re.search(pat, o.title or "", re.I)]
        for o in hits[:2]:
            P("== notice", o.title[:90], "| sol", o.sam_sol_number, "| naics", o.naics, "| type", o.sam_type, "| due", o.response_deadline_raw or o.due_date, "| set-aside", o.set_aside, "| value", o.value)
            t = o.description_text or ""
            P("   text length", len(t), "| attachments", len(o.resource_links or []))
            for lab, pat2 in (("miles", r"\b\d{2,4}[- ]?(mile|mi\.)"), ("site visit", r"site visit|pre-?bid"), ("bond", r"\bbond"), ("naics", r"\b23\d{4}\b"), ("size", r"size standard|small business"),
                              ("award", r"multiple award|MATOC|MACC|seed project|task order|IDIQ|minimum guarantee|capacity"), ("past perf", r"past performance")):
                for wtxt in window(t, pat2, 160): P("  ", lab, ":", wtxt[:330])
            na = se.query(NoticeAnalysis).filter(NoticeAnalysis.notice_id == o.sam_notice_id).order_by(NoticeAnalysis.created_at.desc()).first()
            ca = se.query(CompanyAnalysis).filter(CompanyAnalysis.opportunity_id == o.id, CompanyAnalysis.company_id == co.id).first()
            if na and na.data:
                for r in (na.data.get("requirements") or [])[:18]:
                    P("   AI req", r.get("category"), "|", (r.get("text") or "")[:150], "| quote:", (r.get("quote") or r.get("evidence") or "")[:120])
                P("   AI attachments reviewed?", json.dumps({k: na.data.get(k) for k in ("attachments_reviewed", "sources", "documents") if k in na.data})[:200])
            if ca and ca.data:
                P("   company verdict", ca.data.get("verdict"), "|", (ca.data.get("headline") or "")[:200])
                for k in ("blockers", "gaps", "risks", "checks"):
                    if ca.data.get(k): P("   company", k, json.dumps(ca.data.get(k))[:400])
            rec = next((x["rec"] for x in opps if x["id"] == o.id), None)
            if rec:
                P("   rec now", rec["key"], "| blocker", json.dumps(rec.get("blocker"))[:200])
                P("   headline", rec.get("headline"))
                for ck in ((rec.get("assess") or {}).get("checks") or []):
                    P("   check", ck.get("dim"), ck.get("status"), "|", (ck.get("text") or "")[:170])
            for wtxt in window(t, r"BONDING CAPACITY", 0)[:1]:
                i = t.find("BONDING CAPACITY"); P("   bonding paragraph:", re.sub(r"\s+", " ", t[i:i + 900]))
    se.close()

if __name__ == "__main__":
    try: main()
    except Exception as e:
        import traceback; P("ERROR", type(e).__name__, str(e)[:300]); traceback.print_exc()
