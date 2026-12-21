"""Selective AI: pregeneration analyses only strong (or nearby worth-reviewing) matches, a few a day, and stops at its share of the budget."""
import asyncio, uuid
from datetime import datetime
import app.main as m
from app import intel as I
import app.database as D
from app.database import Company, Opportunity, AIUsage
D.init_db()

def _setup(se):
    cid = "co-ai-" + uuid.uuid4().hex[:6]
    se.add(Company(id=cid, name="AI Test", naics=["238220"], services=["HVAC"], regions=["VA"], bonding_capacity=2e6))
    good = Opportunity(id=uuid.uuid4().hex, company_id=cid, title="HVAC Replacement Building 5", naics="238220", location="VA", due_date="2099-01-01",
                       sam_type="Solicitation", status="new", sam_notice_id="n-" + uuid.uuid4().hex[:6])
    far = Opportunity(id=uuid.uuid4().hex, company_id=cid, title="HVAC Replacement Building 9", naics="238220", location="WA", due_date="2099-01-01",
                      sam_type="Solicitation", status="new", sam_notice_id="n-" + uuid.uuid4().hex[:6])
    se.add_all([good, far]); se.commit()
    return cid, good.id, far.id

def test_only_good_matches_and_budget_share(monkeypatch):
    se = D.SessionLocal()
    try:
        cid, good, far = _setup(se)
        seen = []
        async def fake_public(se_, o, key): seen.append(o.id); raise I.BudgetExceeded("stop")
        monkeypatch.setattr(I, "ensure_public_analysis", fake_public)
        cd = m.c2d(se.get(Company, cid))
        asyncio.run(m.pregenerate_intel(se, cd, limit=5))
        assert seen == [good]                       # the out-of-area match is not sent for paid analysis
        se.add(AIUsage(id=uuid.uuid4().hex, company_id=None, kind="notice_analysis", model="x", input_tokens=0, output_tokens=0, cost_usd=I.MONTHLY_BUDGET * 0.75, created_at=datetime.utcnow()))
        se.commit(); seen.clear()
        assert asyncio.run(m.pregenerate_intel(se, cd, limit=5)) == 0 and seen == []   # the rest of the budget is kept for on-demand use
    finally:
        se.query(AIUsage).filter(AIUsage.model == "x").delete(); se.commit(); se.close()
