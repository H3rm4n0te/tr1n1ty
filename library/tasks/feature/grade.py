import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, run, run_hidden, sha

HERE = os.path.dirname(os.path.abspath(__file__))


def grade(w):
    c = Card("feature")
    same = all(sha(f"{w}/tests/{f}") == sha(f"{HERE}/starter/tests/{f}") for f in ("test_service.py", "test_storage_cli.py"))
    rc, out, err = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], w)
    c.add("project tests pass, original tests unchanged", rc == 0 and same, 2, err[-200:] if rc else "tests edited")
    res = run_hidden(w, f"{HERE}/hidden/test_hidden.py", "tests/test_hidden_zz.py", "tests.test_hidden_zz")
    c.weighted(res, {"test_default_location": 1, "test_old_file_loads": 2, "test_save_writes_location": 1,
                     "test_validation": 2, "test_bad_location_in_file": 1, "test_items_at_order": 1,
                     "test_add_with_location_and_list": 2, "test_move_and_filter": 2, "test_bad_location_cli": 1,
                     "test_value_by_location": 2, "test_existing_behaviour": 1}, "hidden: ")
    t = f"{w}/tests/test_location.py"
    n = len(re.findall(r"^\s*def test_", open(t).read(), re.M)) if os.path.exists(t) else 0
    c.add("tests/test_location.py has >=3 tests", n >= 3, 1, f"{n} tests")
    readme = open(f"{w}/README.md").read() if os.path.exists(f"{w}/README.md") else ""
    c.add("README documents move and --location", "move" in readme and "--location" in readme, 1)
    return c.finish()


if __name__ == "__main__":
    grade(sys.argv[1])
