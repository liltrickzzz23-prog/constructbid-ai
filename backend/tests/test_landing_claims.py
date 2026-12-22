"""The landing page only claims what the product does (Mac's rules: no state or local coverage, no unavailable
features, no guaranteed results, no unverified savings, no hard-coded price)."""
import os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def page():
    return open(os.path.join(ROOT, "landing.html")).read()

def test_no_unsupported_claims():
    t = page().lower()
    for bad in ["every 6 hours", "what they bid", "guarantee", "dominate", "save hours", "save time", "win rate increase",
                "ai recommends the best", "teaming partner directory", "0-100", "0 to 100", "email alert"]:
        assert bad not in t, bad
    assert "state, county or city" in t and "federal notices on sam.gov only" in t   # coverage limit stated plainly
    assert not re.search(r"state (and|&amp;|&) local (support|opportunit|coverage)", t)

def test_brand_and_price_placeholder():
    t = page()
    assert "#EA580C" in t and "#16191E" in t and "M4 20V9l8-5 8 5v11" in t     # orange, charcoal, the app's building mark
    assert t.count("$299") >= 2                                                  # replaced at runtime by advertised_price()
    assert "<p>© 2026 ConstructBid AI. All rights reserved.</p>" in t           # legal pages reuse this footer

def test_root_copy_matches_deployed_copy():
    assert open(os.path.join(ROOT, "..", "landing.html")).read() == page()
