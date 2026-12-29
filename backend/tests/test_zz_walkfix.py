"""Regressions found by the Dec 25 contractor walkthrough (scripts/staging_walk.py)."""
import os
from tests.test_zz_v3 import client, _acct, _opp
import app.assess as A


def test_bonding_amount_without_single_or_aggregate_is_reported():
    b = A.bonding_requirements("Roof work. Bonding capacity of $3,000,000 required. Bid bond 20%.")
    assert b and b[0]["unspecified"] == 3_000_000 and b[0]["single"] is None
    h = _acct(bonding_capacity=2_000_000)
    oid = _opp(h, text="Roof replacement at Building 70. Bonding capacity of $3,000,000 required. Bid bond required 20%.")
    x = next(o for o in client.get("/api/opportunities", headers=h).json() if o["id"] == oid)
    checks = (x["rec"].get("assess") or {}).get("checks") or []
    t = " ".join(c["text"] for c in checks)
    assert "doesn't state a bonding requirement" not in t
    bond = [c for c in checks if c["text"].startswith("Bonding required: $3M")]
    assert bond and bond[0]["status"] == "check"          # unclear which limit: confirm, never a hard "can't bid"


def test_bid_bond_without_amount_is_not_called_no_requirement():
    h = _acct()
    oid = _opp(h, text="Replace the roof. A bid bond of 20% and performance and payment bonds are required.")
    x = next(o for o in client.get("/api/opportunities", headers=h).json() if o["id"] == oid)
    t = " ".join(c["text"] for c in (x["rec"].get("assess") or {}).get("checks") or [])
    assert "no bonding capacity amount was found" in t and "doesn't state a bonding requirement" not in t


def test_missing_bonding_never_becomes_a_blocker():
    h = _acct(bonding_capacity=0)
    oid = _opp(h, text="Bonding capacity of $3,000,000 required.")
    x = next(o for o in client.get("/api/opportunities", headers=h).json() if o["id"] == oid)
    assert all(c["status"] != "blocker" for c in (x["rec"].get("assess") or {}).get("checks") or [] if "Bonding" in c["text"])


def test_analyze_without_ai_is_not_a_server_error(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    h = _acct(); oid = _opp(h)
    r = client.post(f"/api/opportunities/{oid}/analyze", headers=h)
    assert r.status_code == 200 and r.json()["ai_unavailable"] in ("not_configured", "off") and r.json()["rec"]


def test_ai_switched_off_with_a_key_present_is_an_answer_and_not_an_error(monkeypatch):
    """What production has on the day of a release: a key, and AI not switched on."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-present"); monkeypatch.delenv("AI_ENABLED", raising=False)
    async def never(*a, **k): raise AssertionError("called the provider")
    import httpx; monkeypatch.setattr(httpx.AsyncClient, "post", never)
    h = _acct(); oid = _opp(h); r = client.post(f"/api/opportunities/{oid}/analyze", headers=h)
    assert r.status_code == 200 and r.json()["ai_unavailable"] == "off" and r.json()["rec"]
    r = client.post("/api/ask-ai", headers=h, json={"opportunity_id": oid, "question": "Is this for us?"}); assert r.status_code == 503 and "turned off" in r.json()["detail"]


def test_empty_copy_is_judged_by_the_stored_notice_text():
    """NIH MACC on staging: the company's copy had no text, the stored notice had the bonding paragraph."""
    import app.database as D, uuid
    h = _acct(bonding_capacity=2_000_000)
    oid = _opp(h, title="NIH Multiple-Award Construction Contract (fictional)", text="")
    nid = "walk-" + uuid.uuid4().hex[:8]
    se = D.SessionLocal()
    se.add(D.PublicNotice(notice_id=nid, description_text="BONDING CAPACITY Offerors competing under a small business reserve shall demonstrate "
                          "bonding capacity of: $3 million for a single project; and $10 million aggregate bonding capacity."))
    row = se.get(D.Opportunity, oid); row.sam_notice_id = nid; row.description_text = None; se.commit(); se.close()
    x = next(o for o in client.get("/api/opportunities", headers=h).json() if o["id"] == oid)
    t = " ".join(c["text"] for c in (x["rec"].get("assess") or {}).get("checks") or [])
    assert "$3M single project" in t
