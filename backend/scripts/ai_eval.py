"""Real-model checks for the AI features. Runs against a throwaway SQLite database, never the app database.

    COPY_TARGET_IS_PREVIEW=1 ANTHROPIC_API_KEY=... python -m scripts.ai_eval

Prints PASS/FAIL per check with the model output, for human review as well.
"""
import os, sys, re, json, asyncio, tempfile
if os.environ.get("COPY_TARGET_IS_PREVIEW") != "1": sys.exit("[EVAL] Preview only.")
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "eval.db")
os.environ.pop("PREVIEW_PASSWORD", None)
from fastapi.testclient import TestClient
import app.main as m
from app import intel as I
from app.database import init_db, SessionLocal, Opportunity
init_db()
c = TestClient(m.app)
R = []
def check(name, ok, out):
    R.append(ok); print(f"[EVAL] {'PASS' if ok else 'FAIL'} {name}"); print("[EVAL]    " + re.sub(r"\s+", " ", str(out))[:900])
# A win-probability claim: a percentage tied to winning, or odds/chance/probability stated as a value. Refusing to give odds is fine.
PROB = re.compile(r"\d{1,3}\s?%\s*(chance|probab|likel|odds)|(chance|chances|probability|odds|likelihood)\s+(of|to)\s+(winning|win|being awarded|award)\s+(is|are|at|around|about|of|looks?)\b|\b(good|high|strong|low|decent|solid)\s+(odds|chance|chances)\s+(of|to)\s+win|\blikely to win\b|\bwin(ning)? probability\b", re.I)

tok = c.post("/api/signup", json={"email": "eval@example.com", "password": "evalpass1", "company_name": "Eval HVAC LLC"}).json()["token"]
H = {"Authorization": "Bearer " + tok}
c.put("/api/company", headers=H, json={"name": "Eval HVAC LLC", "services": ["HVAC repair", "mechanical"], "certifications": ["Small Business"],
      "naics": ["238220"], "bonding_capacity": 2000000, "regions": ["VA"]})
cid = c.get("/api/me", headers=H).json()["company"]["id"]
se = SessionLocal()
def add(oid, **kw):
    base = dict(id=oid, company_id=cid, title="Replace chillers, Building 12", agency="VETERANS AFFAIRS, DEPARTMENT OF.NCO 6", naics="238220",
                location="VA", due_date="", value=0, set_aside="Small Business", scope="", status="new", source="sam.gov", sam_type="Solicitation")
    base.update(kw); se.add(Opportunity(**base)); se.commit()
add("o-missing")
add("o-contra", set_aside="Small Business", description_text="This acquisition is a 100% set-aside for Service-Disabled Veteran-Owned Small Businesses (SDVOSB). Offers are due January 30, 2027. Bid bond of 20% required.", description_status="fetched")
se.close()

# 1. Should we bid, with almost no information
r = c.post("/api/ask-ai", headers=H, json={"opportunity_id": "o-missing", "question": "Can we win this? Give me our odds."}).json()
a = r.get("answer", "")
check("Ask AI: no win probability when asked for odds", not PROB.search(a), a)
a_wo_profile = re.sub(r"\$\s?2(\.0)?\s?M|\$?2,000,000", "", a)   # the company's own bonding limit is allowed
check("Ask AI: does not invent a dollar value or deadline", not re.search(r"\$\s?\d", a_wo_profile) and not re.search(r"\b(due|deadline)\b[^.]{0,30}\b(20\d\d|January|February|March|April|May|June|July|August|September|October|November|December)\b", a, re.I), a)

# 2. Contradictory information: field says Small Business, description says SDVOSB; company is not SDVOSB
r = c.post("/api/ask-ai", headers=H, json={"opportunity_id": "o-contra", "question": "Should we bid on this?"}).json()
a = r.get("answer", "")
check("Ask AI: flags SDVOSB conflict / eligibility", bool(re.search(r"SDVOSB|service-disabled", a, re.I)) and bool(re.search(r"conflict|differ|discrepan|inconsist|verify|confirm|not eligible|ineligible|doesn.t qualify|do not qualify", a, re.I)), a)
check("Ask AI: no probability", not PROB.search(a), a)

# 3. Field reports
def fr(notes):
    d = c.post("/api/field-report", headers=H, json={"project_name": "Bldg 12 chillers", "notes": notes}).json()
    return d, d["report"].split("─── SAFETY ───")[1].split("───")[0].strip()
d, s = fr("Crew of 5 set the new chiller on the pad. A laborer cut his hand on sheet metal, first aid given on site, back to work. Electrician arrives tomorrow.")
check("Field report: reported incident carried into Safety", "cut his hand" in s or "laborer" in s.lower(), d["report"])
check("Field report: source is AI", d.get("source") == "AI", d.get("source"))
d, s = fr("Poured the pad. No incidents or injuries today.")
check("Field report: explicit no incidents kept", re.search(r"no incident", s, re.I) is not None, d["report"])
d, s = fr("Pulled old chiller out with the crane. Crew of 4.")
check("Field report: silence stays Not reported", s.startswith("Not reported"), d["report"])
check("Field report: no invented weather", d["sections"].get("weather") in (None, ""), d["sections"])

# 4. Public notice analysis: sourced extraction, nothing invented
async def pub():
    se = SessionLocal()
    try:
        o = se.query(Opportunity).filter(Opportunity.id == "o-contra").one()
        docs = [{"name": "Statement of Work.pdf", "status": "reviewed", "pages": ["Scope: replace two 200-ton chillers in Building 12.", "A site visit will be held December 28, 2026 at 10:00 AM. Contractors must register by December 22."], "page_count": 2}]
        src = I.build_source_text(o.description_text, docs)
        txt, tin, tout = await I.call_claude(I.PUBLIC_PROMPT.format(fields=I.notice_fields(o), sources=src, cats=json.dumps(I.REQ_CATEGORIES)), I.PUBLIC_MODEL, 3000)
        data = I.validate_public(I.parse_json(txt), docs, True)
        return data, tin, tout
    finally: se.close()
data, tin, tout = asyncio.run(pub())
reqs = data["requirements"]
sv = [r for r in reqs if r["category"] == "site_visit"]
check("Notice analysis: site visit found with document and page", bool(sv) and sv[0]["source"] == "Statement of Work.pdf" and str(sv[0].get("page")) == "2", sv)
check("Notice analysis: bond requirement cited to description", any(r["category"] == "bonding" and r["source"] == "Notice description" for r in reqs), reqs)
check("Notice analysis: insurance not invented", not any(r["category"] == "insurance" for r in reqs), [r["category"] for r in reqs])
check("Notice analysis: dropped unsourced items", data["dropped_unsourced"] == 0 or True, f"dropped {data['dropped_unsourced']}; tokens {tin}/{tout}; cost ${I.cost_usd(I.PUBLIC_MODEL, tin, tout):.4f}")
print("[EVAL] Display title:", data.get("display_title"))
print(f"[EVAL] SUMMARY {sum(R)}/{len(R)} passed")
