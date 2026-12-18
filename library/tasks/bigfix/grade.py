import glob
import os
import re
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, run, run_hidden, sha

HERE = os.path.dirname(os.path.abspath(__file__))

WEIGHTS = {
    # bug 1: reports.revenue_by_day groups by UTC date instead of local day
    "test_rev_evening_booking_local_day": 1.5, "test_rev_general_boundaries": 1.5, "test_rev_cli_csv": 0.5,
    # bug 2: cancellation does not refresh the availability index
    "test_cancel_then_rebook_same_app": 1.5, "test_cancel_frees_slot_general": 1.0, "test_cancel_batch_cli": 1.0,
    # bug 3: search.paginate floors total_pages (partial last page unreachable)
    "test_page_partial_last": 1.5, "test_page_general": 1.5, "test_page_cli": 0.5,
    # bug 4: pricing uses timedelta.seconds (drops whole days of multi-day bookings)
    "test_price_26_hours": 1.5, "test_price_general_multiday": 1.5, "test_price_reschedule_and_invoice": 0.5,
    # behaviour that must not change
    "test_other_behaviour_unchanged": 1.0,
}


def grade(w):
    c = Card("bigfix")
    originals = sorted(glob.glob(f"{HERE}/starter/tests/test_*.py"))
    changed = [os.path.basename(p) for p in originals
               if sha(f"{w}/tests/{os.path.basename(p)}") != sha(p)]
    c.add("existing tests unchanged", not changed, 1, "changed/missing: " + ", ".join(changed))
    rc, out, err = run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], w, timeout=300)
    c.add("project test suite passes", rc == 0, 2, err[-200:])
    res = run_hidden(w, f"{HERE}/hidden/test_hidden.py", "tests/test_hidden_zz.py", "tests.test_hidden_zz",
                     timeout=300)
    c.weighted(res, WEIGHTS, "hidden: ")
    reg = f"{w}/tests/test_regressions.py"
    n = len(re.findall(r"^\s*def test_", open(reg, errors="replace").read(), re.M)) if os.path.exists(reg) else 0
    rc2, _, err2 = (run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_regressions.py"],
                        w, timeout=300) if n else (1, "", ""))
    c.add("tests/test_regressions.py has >=4 passing tests", n >= 4 and rc2 == 0, 2, f"{n} tests; {err2[-120:]}")
    return c.finish()


if __name__ == "__main__":
    grade(sys.argv[1])
