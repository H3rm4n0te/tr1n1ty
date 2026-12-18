"""Grader for suite2 task `interp`: runs hidden Tally programs through the agent's tally.py.

Groups (points split evenly over the programs in the group; a program passes only if stdout, exit code
and stderr all match):
  basics 4, data 4, control 4, functions 4, errors 3, larger 1  = 20
stderr rules: exit 0 -> stderr not checked; runtime error (exit 1) -> stderr must be exactly the one
expected line; syntax error (exit 2) -> stderr must be one line starting with "Syntax error on line N: ".
"""
import json, os, re, shutil, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work

HERE = os.path.dirname(os.path.abspath(__file__))
GROUP_PTS = {"basics": 4, "data": 4, "control": 4, "functions": 4, "errors": 3, "larger": 1}
TIMEOUT = 5


def check(case, rc, out, err):
    if rc != case["exit"]:
        return False, f"exit {rc} != {case['exit']}; stderr {err.strip()[-100:]!r}"
    if out != case["stdout"]:
        exp, got = case["stdout"].splitlines(), out.splitlines()
        for i in range(max(len(exp), len(got))):
            e = exp[i] if i < len(exp) else "<missing>"
            g = got[i] if i < len(got) else "<missing>"
            if e != g:
                return False, f"stdout line {i + 1}: expected {e[:70]!r} got {g[:70]!r}"
        return False, "stdout differs (trailing newline?)"
    err = err.strip()
    if case["exit"] == 1 and err != case["stderr"]:
        return False, f"stderr {err[-100:]!r} != {case['stderr']!r}"
    if case["exit"] == 2:
        line = re.match(r"Syntax error on line (\d+): ", case["stderr"]).group(1)
        if "\n" in err or not re.match(rf"Syntax error on line {line}: \S", err):
            return False, f"stderr {err[-100:]!r}, expected 'Syntax error on line {line}: ...'"
    return True, ""


def grade(w):
    c = Card("interp")
    cases = json.load(open(f"{HERE}/hidden/golden.json"))
    t = copy_work(w)
    has_impl = os.path.exists(f"{t}/tally.py")
    for group, pts in GROUP_PTS.items():
        mine = [x for x in cases if x["group"] == group]
        each = pts / len(mine)
        for case in mine:
            if not has_impl:
                c.add(f"{group}/{case['name']}", False, each, "tally.py missing")
                continue
            try:
                p = subprocess.run([sys.executable, "tally.py", f"{HERE}/hidden/{case['file']}"], cwd=t,
                                   input=case["stdin"], capture_output=True, text=True, timeout=TIMEOUT,
                                   errors="replace")
                ok, note = check(case, p.returncode, p.stdout, p.stderr)
            except subprocess.TimeoutExpired:
                ok, note = False, f"timeout after {TIMEOUT} s"
            c.add(f"{group}/{case['name']}", ok, each, note)
    shutil.rmtree(os.path.dirname(t), ignore_errors=True)
    return c.finish()


if __name__ == "__main__":
    grade(sys.argv[1])
