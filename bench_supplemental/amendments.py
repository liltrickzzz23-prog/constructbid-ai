"""D3: reconcile what the readiness report said about amendments, using SYNTHETIC notices and the ACTUAL frozen
selection code (backend/scripts/bench_export.py: its SQL date filter, select(), and run.py's group()). Nothing frozen
is changed or re-implemented: the SQL filter below is the exact condition bench_export.main() sends to the database,
applied in Python to synthetic rows.

Usage: python bench_supplemental/amendments.py            (prints the table; writes nothing)

Three different things are called "amendment":
  A. A genuinely new amendment notice: SAM.gov publishes the amendment under a NEW notice id with its own posted date.
     Production stores it as a new row; posted_date (column) = the amendment's date.
  B. A modified existing notice: the SAME notice id comes back with changed content (in place). Production updates the
     row's data (which can carry a new sam_posted_date) but never rewrites the posted_date column.
  C. An older procurement receiving an amendment: the procurement's first notice was posted BEFORE the window and a
     type-A amendment is posted INSIDE it. Only the amendment's row is in the window."""
import os, sys, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend")); sys.path.insert(0, os.path.join(ROOT, "backend", "scripts"))
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/bench_amend.db")
import bench_export as BE
from app import ingest as ING

LO, HI = "2027-01-12", "2027-02-01"


def notice(nid, posted, sol, typ="Solicitation", title="Roof Replacement, Building 12"):
    return {"sam_notice_id": nid, "title": title, "agency": "DEPT OF THE ARMY.W2SD ENDIST", "naics": "238160", "psc_code": "Z2JZ",
            "set_aside": "SBA", "due_date": "2027-02-20", "sam_type": typ, "pop_city": "Example", "pop_state": "VA", "pop_zip": "",
            "pop_country": "USA", "value": None, "sam_posted_date": posted, "sam_sol_number": sol, "sam_active": "Yes"}


def sql_filter(rows):
    """The WHERE clause bench_export.main() sends: posted_date >= lo AND posted_date <= hi + 'T23:59:59' (the column)."""
    return [r for r in rows if r[1] >= LO and r[1] <= HI + "T23:59:59"]


def run_case(name, rows):
    db = sql_filter(rows)
    kept, _ = BE.select(db, LO, HI)
    kept_if_all_rows, _ = BE.select(rows, LO, HI)       # what select() alone would do, without the SQL date filter
    from importlib import util
    spec = util.spec_from_file_location("run_helpers", os.path.join(ROOT, "benchmark", "run.py"))
    code = open(os.path.join(ROOT, "benchmark", "run.py")).read()
    ns = {}; exec(compile(code[code.index("def group("):code.index("def as_opp(")], "run.py:group", "exec"), {"ING": ING}, ns)
    procs = ns["group"]([dict(k, desc=k.get("desc", "")) for k in kept])
    return {"case": name, "rows_stored": [(r[0], r[1], r[3].get("sam_posted_date")) for r in rows], "rows_from_sql": [r[0] for r in db],
            "kept_by_select": [k["sam_notice_id"] for k in kept], "select_alone_would_keep": [k["sam_notice_id"] for k in kept_if_all_rows],
            "procurements_in_window": [[n["sam_notice_id"] for n in g] for g in procs]}


def main():
    cases = []
    # A. new amendment notice id, base notice also inside the window
    base = notice("A-base", "2027-01-14", "W912-27-R-0001"); amd = notice("A-amd1", "2027-01-20", "W912-27-R-0001", title="Roof Replacement, Building 12 (Amendment 0001)")
    cases.append(run_case("A. new amendment notice id (base in window)", [("A-base", "2027-01-14", "extract", base, "x"), ("A-amd1", "2027-01-20", "extract", amd, "x")]))
    # B. modified existing notice: column keeps 2026-12-30, data re-dated 2027-01-15 by an in-place update
    b = notice("B-same", "2027-01-15", "W912-27-R-0002")
    cases.append(run_case("B. same notice id modified in place (column Dec 30, data Jan 15)", [("B-same", "2026-12-30", "extract", b, "x")]))
    # B'. the reverse: column inside the window, data re-dated after it
    b2 = notice("B2-same", "2027-02-05", "W912-27-R-0003")
    cases.append(run_case("B2. same id modified in place (column Jan 20, data Feb 5)", [("B2-same", "2027-01-20", "extract", b2, "x")]))
    # C. older procurement: base Dec 30 (before window), amendment Jan 15 under a new id
    c0 = notice("C-base", "2026-12-30", "W912-27-R-0004"); c1 = notice("C-amd1", "2027-01-15", "W912-27-R-0004", title="Roof Replacement, Building 12 (Amendment 0001)")
    cases.append(run_case("C. older procurement, new amendment id inside the window", [("C-base", "2026-12-30", "extract", c0, "x"), ("C-amd1", "2027-01-15", "extract", c1, "x")]))
    print(json.dumps(cases, indent=1))
    return cases


if __name__ == "__main__":
    main()
