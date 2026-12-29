"""Approximate straight-line distance between two ZIP codes, from a static table of ZIP reference points
(app/data/zip_points.json.gz, see ZIP_POINTS_SOURCE.md). No network, no paid service.

These are distances between ZIP reference points, not between real buildings and not driving distances. Callers must
label them as approximate and must never treat them as proof of a solicitation's distance requirement."""
import os, json, gzip, math, re

_P = None

def _points():
    global _P
    if _P is None:
        try: _P = json.load(gzip.open(os.path.join(os.path.dirname(__file__), "data", "zip_points.json.gz"), "rt"))
        except Exception: _P = {}
    return _P

def norm(z):
    m = re.match(r"\s*(\d{5})", str(z or ""))
    return m.group(1) if m else ""

def point(z):
    return _points().get(norm(z))

def miles(z1, z2):
    a, b = point(z1), point(z2)
    if not a or not b: return None
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return round(3958.8 * 2 * math.asin(math.sqrt(h)))

def phrase(m):
    return f"about {m} {'mile' if m == 1 else 'miles'} in a straight line between ZIP areas (approximate, not a driving distance)"
