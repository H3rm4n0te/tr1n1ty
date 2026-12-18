import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, run, run_hidden, sha

HERE = os.path.dirname(os.path.abspath(__file__))


def grade(w):
    c = Card("bugfix")
    c.add("existing tests/test_invoice.py unchanged",
          sha(f"{w}/tests/test_invoice.py") == sha(f"{HERE}/starter/tests/test_invoice.py"), 2)
    rc, out, err = run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], w)
    c.add("project test suite passes", rc == 0, 3, err[-200:])
    res = run_hidden(w, f"{HERE}/hidden/test_hidden.py", "tests/test_hidden_zz.py", "tests.test_hidden_zz")
    c.weighted(res, {"test_to_cents_exact": 4, "test_tax_half_up_tx": 2, "test_tax_half_up_ca": 2,
                     "test_discount_half_up": 2, "test_normal_rounding_unchanged": 1, "test_sample_invoice": 1,
                     "test_unknown_region": 1}, "hidden: ")
    reg = f"{w}/tests/test_regressions.py"
    n = len(re.findall(r"^\s*def test_", open(reg).read(), re.M)) if os.path.exists(reg) else 0
    rc2, _, _ = run([sys.executable, "-m", "unittest", "tests.test_regressions"], w) if n else (1, "", "")
    c.add("tests/test_regressions.py has >=2 passing tests", n >= 2 and rc2 == 0, 2, f"{n} tests")
    return c.finish()


if __name__ == "__main__":
    grade(sys.argv[1])
