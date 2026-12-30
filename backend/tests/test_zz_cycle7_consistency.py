"""Cycle 7: the finished proposal is compared with its own price lines, files, answers and the solicitation."""
import os, sys
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/cb_c7.db")
HERE = os.path.dirname(__file__); sys.path[:0] = [HERE, os.path.join(HERE, "..", "qa")]
import pytest, copy
import consistency_eval as E, consistency_cases as K
from app import propgen as G, crosscheck as X

@pytest.mark.parametrize("which,least,most", [("FIRST", 28, 0), ("SECOND", 24, 0), ("THIRD", 24, 0), ("FOURTH", 21, 0)])
def test_planted_mistakes_are_found_and_good_sentences_left_alone(which, least, most):
    clean = {"FIRST": K.CLEAN, "SECOND": K.CLEAN2, "THIRD": K.CLEAN3, "FOURTH": K.CLEAN4}[which]
    hit, n, false, m, miss, extra = E.evaluate([c for c in getattr(K, which) if c[0] not in K.NOT_A_MISTAKE], clean, show=False); assert hit >= least and false <= most, (miss, extra)

def test_a_promised_unit_price_without_a_line_is_found_and_never_filled_in():
    p, req, c, pps, docs = E.build("small_roof"); before = copy.deepcopy(p); f = [x for x in E.run(p, req, c, pps, docs) if "unit price" in x["text"]]
    assert len(f) == 1 and f[0]["kind"] == "missing" and "wet insulation" in f[0]["text"].lower() and f[0]["go"]["field"] == "price_lines" and f[0]["a"]["quote"] and f[0]["b"]["quote"]
    assert p["price_lines"] == before["price_lines"] and p["sections"] == before["sections"]
    p["price_lines"].append({"clin": "0003", "description": "Wet insulation beyond what the scan shows (unit price)", "qty": "100", "unit": "SF", "unit_price": "7"}); assert not [x for x in X.review(p, req, c["company"], c["text"], [], pps) if "unit price" in x["text"]]

def test_a_contradiction_needs_a_reason_and_a_confirmation_does_not():
    p, req, c, pps, docs = E.build("small_roof"); R = lambda: {x["id"]: x for x in X.review(p, req, c["company"], c["text"], [], pps)}
    miss = next(x for x in R().values() if x["kind"] == "missing"); conf = next(x for x in R().values() if x["kind"] == "confirm")
    p["acks"] = {"checked": [miss["id"], conf["id"]]}; assert not R()[miss["id"]]["answered"] and R()[conf["id"]]["answered"]
    p["acks"]["reasons"] = {miss["id"]: "The base price already covers it"}; assert R()[miss["id"]]["answered"]

def test_every_finding_says_where_and_how_to_fix_it():
    for n in E.KEY:
        p, req, c, pps, docs = E.build(n)
        for x in X.review(p, req, c["company"], c["text"], [], pps): assert x["a"] and x["a"]["where"] and x["go"] and x["kind"] in {k for k, _, _ in X.KINDS}, x


def test_superintendent_and_job_year_from_the_final_read_through():
    """Two mistakes the first corrected renovation proposal still had, found by reading it from start to finish."""
    p, req, c, pps, docs = E.build([k for k in E.KEY if "reno" in k][0]); f = X.review(p, req, c["company"], c["text"], [], pps); t = [(x["kind"], x["text"]) for x in f]
    assert any(k == "contradiction" and "finished in 2024" in s and "2025" in s for k, s in t), t
    assert any(k == "confirm" and "second shift" in s for k, s in t), t
