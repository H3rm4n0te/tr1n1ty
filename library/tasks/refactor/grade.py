import ast, glob, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, run, run_hidden, sha

HERE = os.path.dirname(os.path.abspath(__file__))


def src_files(w):
    fs = [f for f in glob.glob(f"{w}/**/*.py", recursive=True) if "/tests/" not in f and "/test_" not in f]
    return fs


def grade(w):
    c = Card("refactor")
    same = sha(f"{w}/tests/test_reports.py") == sha(f"{HERE}/starter/tests/test_reports.py")
    rc, out, err = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], w)
    c.add("project tests pass, test_reports.py unchanged", rc == 0 and same, 2, err[-200:] if rc else "edited")
    res = run_hidden(w, f"{HERE}/hidden/test_hidden.py", "tests/test_hidden_zz.py", "tests.test_hidden_zz")
    # behaviour points only count once the code was actually refactored (otherwise the starter scores them)
    pre_fs = src_files(w)
    pre_text = "".join(open(f).read() for f in pre_fs)
    refactored = os.path.isdir(f"{w}/shopreport") and pre_text.count("strptime") == 1
    if not refactored:
        res = {k: ("not refactored" if k.endswith("identical") or k == "test_old_api_still_importable" else v)
               for k, v in res.items()}
    c.weighted(res, {"test_sample_outputs_identical": 4, "test_edge_outputs_identical": 3,
                     "test_usage_error_identical": 1, "test_old_api_still_importable": 1,
                     "test_parse_date": 1, "test_parse_amount": 1, "test_render_table": 1}, "hidden: ")
    behaviour_ok = res.get("test_sample_outputs_identical") == "pass"
    fs = src_files(w)
    text = "".join(open(f).read() for f in fs)
    has_pkg = os.path.isdir(f"{w}/shopreport") and len(glob.glob(f"{w}/shopreport/*.py")) >= 3
    c.add("shopreport/ package with >=3 modules", has_pkg, 1)
    n_lines = len(open(f"{w}/reports.py").read().splitlines()) if os.path.exists(f"{w}/reports.py") else 999
    c.add("reports.py <= 30 lines", n_lines <= 30 and behaviour_ok, 1, f"{n_lines} lines")
    c.add("strptime appears once", text.count("strptime") == 1 and behaviour_ok, 1, text.count("strptime"))
    c.add("$-stripping appears once", len(re.findall(r"""replace\(\s*["']\$["']""", text)) <= 1 and "$" in text, 1)
    longest = 0
    for f in fs:
        try:
            for n in ast.walk(ast.parse(open(f).read())):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    longest = max(longest, n.end_lineno - n.lineno + 1)
        except SyntaxError:
            longest = 999
    c.add("no function longer than 30 lines", longest <= 30 and behaviour_ok, 1, f"longest {longest}")
    t = f"{w}/tests/test_parsing.py"
    n = len(re.findall(r"^\s*def test_", open(t).read(), re.M)) if os.path.exists(t) else 0
    c.add("tests/test_parsing.py has >=3 tests", n >= 3, 1, f"{n} tests")
    return c.finish()


if __name__ == "__main__":
    grade(sys.argv[1])
