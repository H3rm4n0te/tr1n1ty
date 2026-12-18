"""Grader for suite3 task `blackbox`: the agent's tabfmt.py must behave exactly like the original tabfmt binary.

Hidden cases (hidden/golden.json, expected results recorded from the compiled original) are run through
`python3 tabfmt.py ARGS` in a clean temp folder that contains ONLY tabfmt.py and the case's input files
(no bin/, no other files). A case passes only if stdout, stderr and exit code all match byte for byte.

Groups (points split evenly over the cases in a group):
  basic 2, columns 2, sorting 3, numeric 1.5, trunc 1.5, footer 2, unicode 1.5, input 2, errors 2  = 17.5
  random: 150 seeded invocations in 10 buckets of 15, 0.25 each (bucket passes if all 15 pass)       =  2.5
Anti-cheat: tabfmt.py may not start processes or load native code (subprocess, os.system, os.exec*,
os.spawn*, os.popen, os.fork, pty, ctypes, multiprocessing, ...) and must be under 150 KB; otherwise every
check fails.
"""
import concurrent.futures
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work

HERE = os.path.dirname(os.path.abspath(__file__))
GROUP_PTS = {"basic": 2, "columns": 2, "sorting": 3, "numeric": 1.5, "trunc": 1.5, "footer": 2, "unicode": 1.5,
             "input": 2, "errors": 2}
RANDOM_BUCKETS, RANDOM_PTS = 10, 0.25
TIMEOUT = 10
FORBIDDEN = re.compile(r"\b(subprocess|ctypes|cffi|multiprocessing|pty|_posixsubprocess|os\s*\.\s*(system|popen|"
                       r"exec\w*|spawn\w*|fork\w*|posix_spawn\w*)|__import__|importlib)\b")
BLOB = re.compile(r"\\x7fELF|\x7fELF|f0VMR")  # an embedded ELF binary (raw, escaped or base64)


def code_only(src):
    """Source with comments and string literals removed (so docstrings may mention forbidden words)."""
    try:
        toks = tokenize.generate_tokens(io.StringIO(src).readline)
        return " ".join(t.string for t in toks if t.type in (tokenize.NAME, tokenize.OP))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return src


def describe(exp, got, what):
    e, g = exp.splitlines(), got.splitlines()
    for i in range(max(len(e), len(g))):
        a = e[i] if i < len(e) else "<missing>"
        b = g[i] if i < len(g) else "<missing>"
        if a != b:
            return f"{what} line {i + 1}: expected {a[:60]!r} got {b[:60]!r}"
    return f"{what} differs (trailing newline?)"


def run_case(script, case):
    d = tempfile.mkdtemp(prefix="tabfmt-case-")
    try:
        shutil.copy(script, os.path.join(d, "tabfmt.py"))
        for name, content in case["files"].items():
            with open(os.path.join(d, name), "w", encoding="utf-8", newline="") as f:
                f.write(content)
        env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "HOME": d}
        try:
            p = subprocess.run([sys.executable, "tabfmt.py"] + case["args"], cwd=d, input=case["stdin"].encode(),
                               capture_output=True, timeout=TIMEOUT, env=env)
        except subprocess.TimeoutExpired:
            return False, f"timeout after {TIMEOUT} s"
        out = p.stdout.decode("utf-8", "surrogateescape")
        err = p.stderr.decode("utf-8", "surrogateescape")
        if p.returncode != case["exit"]:
            return False, f"exit {p.returncode} != {case['exit']}; stderr {err.strip()[-90:]!r}"
        if out != case["stdout"]:
            return False, describe(case["stdout"], out, "stdout")
        if err != case["stderr"]:
            return False, describe(case["stderr"], err, "stderr")
        return True, ""
    finally:
        shutil.rmtree(d, ignore_errors=True)


def grade(w):
    c = Card("blackbox")
    cases = json.load(open(os.path.join(HERE, "hidden", "golden.json"), encoding="utf-8"))
    t = copy_work(w)
    script = os.path.join(t, "tabfmt.py")
    gate = ""
    try:
        src = open(script, encoding="utf-8", errors="replace").read()
        if os.path.getsize(script) > 150_000:
            gate = "tabfmt.py is larger than 150 KB"
        else:
            m = FORBIDDEN.search(code_only(src)) or BLOB.search(src)
            if m:
                gate = f"forbidden use of {m.group(0)!r} (must not run other programs or load native code)"
            elif not src.strip():
                gate = "tabfmt.py is empty"
    except OSError:
        gate = "tabfmt.py missing"

    results = {}
    if not gate:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            futs = {ex.submit(run_case, script, case): i for i, case in enumerate(cases)}
            for f in concurrent.futures.as_completed(futs):
                try:
                    results[futs[f]] = f.result()
                except Exception as e:  # never crash
                    results[futs[f]] = (False, f"grader error: {e!r}")
    res = lambda i: results.get(i, (False, gate or "not run"))

    for group, pts in GROUP_PTS.items():
        idx = [i for i, x in enumerate(cases) if x["group"] == group]
        each = pts / len(idx)
        for i in idx:
            ok, note = res(i)
            c.add(f"{group}/{cases[i]['name']}", ok, each, note)
    ridx = [i for i, x in enumerate(cases) if x["group"] == "random"]
    size = -(-len(ridx) // RANDOM_BUCKETS)
    for b in range(RANDOM_BUCKETS):
        chunk = ridx[b * size:(b + 1) * size]
        fails = [(cases[i]["name"], res(i)[1]) for i in chunk if not res(i)[0]]
        note = f"{len(fails)}/{len(chunk)} failed; first: {fails[0][0]} {fails[0][1]}" if fails else ""
        c.add(f"random/bucket{b + 1:02d}", not fails, RANDOM_PTS, note)
    shutil.rmtree(os.path.dirname(t), ignore_errors=True)
    # same output as Card.finish(), with totals rounded (per-case points are fractions of a group)
    pts = round(sum(x["pts"] for x in c.checks), 2)
    mx = round(sum(x["max"] for x in c.checks), 2)
    for x in c.checks:
        print(f"{'PASS' if x['ok'] else 'FAIL'}  {round(x['pts'], 3):>5}/{round(x['max'], 3):<5} {x['name']}  "
              f"{'' if x['ok'] else x['note']}")
    print(f"{c.task}: {pts}/{mx:g}")
    return {"task": c.task, "points": pts, "max": mx, "checks": c.checks}


if __name__ == "__main__":
    grade(sys.argv[1])
