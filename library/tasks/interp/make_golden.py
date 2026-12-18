#!/usr/bin/env python3
"""Regenerate hidden/golden.json by running the reference interpreter on hidden/cases/*/*.tl.
Review every output by hand after changing a case:  python3 make_golden.py && git diff hidden/golden.json"""
import glob, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "..", "reference", "interp", "tally.py")
cases = []
for path in sorted(glob.glob(f"{HERE}/hidden/cases/*/*.tl")):
    group = os.path.basename(os.path.dirname(path))
    name = os.path.basename(path)[:-3]
    inp = path[:-3] + ".in"
    stdin = open(inp).read() if os.path.exists(inp) else ""
    p = subprocess.run([sys.executable, REF, path], input=stdin, capture_output=True, text=True, timeout=30)
    cases.append({"group": group, "name": name, "file": os.path.relpath(path, f"{HERE}/hidden"),
                  "stdin": stdin, "stdout": p.stdout, "stderr": p.stderr.strip(), "exit": p.returncode})
    print(f"{group:<10} {name:<22} exit {p.returncode}  {p.stderr.strip()}")
json.dump(cases, open(f"{HERE}/hidden/golden.json", "w"), indent=1)
print(len(cases), "cases")
