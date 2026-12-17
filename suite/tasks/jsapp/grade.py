"""Grader for suite2 task jsapp (JavaScript). Runs Node's built-in test runner via subprocess."""
import glob
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work, run, sha

HERE = os.path.dirname(os.path.abspath(__file__))
STARTER_TESTS = ("store.test.js", "cli.test.js", "helpers.js")
OK_RE = re.compile(r"^(\s*)(not ok|ok) \d+ - (.*?)(?: # (?:SKIP|TODO).*)?$")


def parse_tap(text):
    """Return list of (name, passed, kind) for every test point; kind is 'test' or 'suite'."""
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        m = OK_RE.match(line)
        if not m:
            continue
        kind = "test"
        for nxt in lines[i + 1:i + 8]:
            if re.match(r"^\s*type: 'suite'", nxt):
                kind = "suite"
                break
            if re.match(r"^\s*\.\.\.\s*$", nxt):
                break
        name = m.group(3).replace("\\#", "#")
        out.append((name, m.group(2) == "ok", kind))
    return out


def node_test(cwd, files, timeout=110):
    cmd = ["node", "--test", "--test-reporter=tap", "--test-timeout=30000"] + files
    rc, out, err = run(cmd, cwd, timeout=timeout)
    return rc, out, err


def run_hidden_node(w):
    """Copy the work dir, drop hidden tests into test/zz_hidden/, run them; return {name: pass|fail}."""
    tmp = copy_work(w)
    try:
        dst = os.path.join(tmp, "test", "zz_hidden")
        os.makedirs(dst, exist_ok=True)
        files = []
        for f in sorted(os.listdir(f"{HERE}/hidden")):
            shutil.copy(f"{HERE}/hidden/{f}", dst)
            if f.endswith(".test.js"):
                files.append(f"test/zz_hidden/{f}")
        rc, out, err = node_test(tmp, files)
        if rc == 124:
            return {"__load__": "timeout"}
        res = {}
        for name, ok, kind in parse_tap(out):
            if kind == "test":
                res[name] = "pass" if ok else "fail"
        return res if res else {"__load__": (err or out)[-300:]}
    finally:
        shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)


def own_tests(w):
    """Count passing tests in the agent's own test files (test/**/*.test.js|mjs not in the starter)."""
    files = sorted(set(glob.glob(f"{w}/test/**/*.test.js", recursive=True) +
                       glob.glob(f"{w}/test/**/*.test.mjs", recursive=True)))
    files = [os.path.relpath(f, w) for f in files]
    files = [f for f in files if f not in ("test/store.test.js", "test/cli.test.js")]
    if not files:
        return 0, "no new test files"
    tmp = copy_work(w)
    try:
        rc, out, err = node_test(tmp, files)
        res = parse_tap(out)
        n = sum(1 for name, ok, kind in res if ok and kind == "test" and name not in files)
        bad = sum(1 for name, ok, kind in res if not ok and kind == "test")
        return n, f"{n} passing, {bad} failing in {len(files)} files"
    finally:
        shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)


def grade(w):
    c = Card("jsapp")
    same = all(sha(f"{w}/test/{f}") == sha(f"{HERE}/starter/test/{f}") for f in STARTER_TESTS)
    tmp = copy_work(w)
    try:
        rc, out, err = run(["node", "--test", "--test-reporter=tap", "--test-timeout=30000"], tmp, timeout=110)
    finally:
        shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)
    failing = [name for name, ok, kind in parse_tap(out) if not ok and kind == "test"]
    note = "starter tests edited" if not same else ("failing: " + "; ".join(failing) if failing else (out + err)[-200:])
    c.add("node --test passes, starter tests unchanged", rc == 0 and same, 2, note)

    res = run_hidden_node(w)
    c.weighted(res, {
        # transactions / optimistic concurrency (4)
        "txn_expected_version": 1, "txn_conflict_error_shape": 1, "txn_atomic": 1, "txn_rules": 1,
        # snapshot + compaction (4)
        "compact_replay_equivalence": 1, "compact_continues": 1, "compact_tmp_files_ignored": 1,
        "compact_crash_between_renames": 1,
        # async iterator (3)
        "iter_order_and_filters": 1, "iter_fixed_at_start": 1, "iter_args_break_copies": 1,
        # write queue (3)
        "concur_puts_same_key": 1, "concur_conflicts_and_failures": 1, "concur_with_compact": 1,
        # CLI (3)
        "cli_expect": 1, "cli_history_compact_stats": 1, "cli_exit_codes": 1,
    }, "hidden: ")

    n, note = own_tests(w)
    c.add("agent wrote >= 5 passing tests in new test/*.test.js files", n >= 5, 1, note)
    return c.finish()


if __name__ == "__main__":
    grade(sys.argv[1])
