"""The single recommendation pipeline used by every customer-facing feature (dashboard lists, details, alerts,
digests and the public market checker): the frozen engine (app/recommend.py, under benchmark) followed by the
deterministic second-stage assessment (app/assess.py). Nothing here adds AI or changes the frozen files."""
from app import recommend as REC, assess as ASSESS

def recommend(d, cd, pub=None, ca=None, text="", today=None):
    kw = {"today": today} if today else {}
    r = REC.recommend(d, cd, pub, ca, text=text or "", **kw)
    try:
        r = ASSESS.assess(d, cd, r, pub=pub, company_ai=ca, text=text or "", **kw)
    except Exception as e:
        print("[ASSESS] skipped", type(e).__name__, str(e)[:120], flush=True)
    return r
