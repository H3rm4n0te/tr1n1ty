#!/usr/bin/env python3
"""Run merge3.py on every folder in examples/ and compare stdout and exit code with the expected ones.

Each example folder holds current.txt, base.txt, other.txt, args (extra options, one per line),
expected.txt (exact expected stdout) and expected_exit.
"""
import os, subprocess, sys

here = os.path.dirname(os.path.abspath(__file__))
fails = 0
for name in sorted(os.listdir(os.path.join(here, "examples"))):
    d = os.path.join(here, "examples", name)
    args = [a for a in open(os.path.join(d, "args")).read().split("\n") if a != ""]
    p = subprocess.run([sys.executable, os.path.join(here, "merge3.py")] + args +
                       ["current.txt", "base.txt", "other.txt"], cwd=d, capture_output=True, timeout=30)
    exp = open(os.path.join(d, "expected.txt"), "rb").read()
    exp_rc = int(open(os.path.join(d, "expected_exit")).read())
    ok = p.stdout == exp and p.returncode == exp_rc
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  (exit {p.returncode}, expected {exp_rc})"))
print(f"{fails} failed")
sys.exit(1 if fails else 0)
