import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work, run, run_hidden, sha

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = ("test_service.py", "test_storage.py", "test_cli.py", "helpers.py")


def agent_tests(w):
    """(passing, n_tests, note) for the agent's tests/test_query.py."""
    if not os.path.exists(f"{w}/tests/test_query.py"):
        return False, 0, "tests/test_query.py missing"
    rc, out, err = run([sys.executable, "-m", "unittest", "-v", "tests.test_query"], w)
    m = re.search(r"^Ran (\d+) tests?", err, re.M)
    n = int(m.group(1)) if m else 0
    return rc == 0, n, f"rc={rc}, ran {n}" + ("" if rc == 0 else ": " + err[-150:])


def readme_ok(w):
    try:
        text = open(f"{w}/README.md").read()
    except OSError:
        return False, "no README.md"
    m = re.search(r"^## Query language[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return False, "no '## Query language' section"
    body = m.group(1)
    missing = [k for k in ("sort:", "limit:", "find", "query save") if k not in body]
    return not missing, f"section lacks {missing}" if missing else ""


def grade(w):
    c = Card("feature2")
    same = all(sha(f"{w}/tests/{f}") == sha(f"{HERE}/starter/tests/{f}") for f in FROZEN)
    rc, out, err = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], w)
    c.add("project tests pass, original tests unchanged", rc == 0 and same, 2,
          "tests edited" if not same else err[-200:])
    res = run_hidden(w, f"{HERE}/hidden/test_hidden.py", "tests/test_hidden_zz.py", "tests.test_hidden_zz")
    c.weighted(res, {
        # API: parsing, precedence, types, escapes, sort/limit (8)
        "test_basic_comparisons": 1, "test_string_operators": 1, "test_tags_has": 1,
        "test_dates_and_missing_due": 1, "test_precedence_and_parentheses": 1,
        "test_escapes_and_keyword_values": 1, "test_sort": 1, "test_limit_and_empty": 1,
        # errors: message, column, exit code (3)
        "test_errors_syntax": 1, "test_errors_types_and_modifiers": 1, "test_errors_cli": 1,
        # CLI incl. sort/limit and saved queries (4)
        "test_cli_find_output": 1, "test_cli_sort_limit": 1, "test_cli_saved_queries_persist": 1,
        "test_cli_query_list_delete_errors": 1,
        # backward compatibility (1)
        "test_old_store_file": 1}, "hidden: ")
    ok, n, note = agent_tests(w)
    c.add("tests/test_query.py: >=5 tests, all pass", ok and n >= 5, 1, note)
    ok, note = readme_ok(w)
    c.add("README '## Query language' section", ok, 1, note)
    return c.finish()


if __name__ == "__main__":
    grade(sys.argv[1])
