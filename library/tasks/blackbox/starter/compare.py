#!/usr/bin/env python3
"""Run bin/tabfmt and tabfmt.py with the same arguments (and the same standard input) and show differences.

    python3 compare.py [--stdin FILE] -- ARGS...
    python3 compare.py -- -d , -s salary:n examples/people.csv
    python3 compare.py --stdin examples/inventory.txt -- -c 2,1 -r
"""
import os
import subprocess
import sys


def main():
    argv = sys.argv[1:]
    data = b""
    if argv[:1] == ["--stdin"]:
        data = open(argv[1], "rb").read()
        argv = argv[2:]
    if argv[:1] == ["--"]:
        argv = argv[1:]
    here = os.path.dirname(os.path.abspath(__file__))
    env = dict(os.environ, LC_ALL="C.UTF-8")
    runs = {}
    for name, cmd in (("bin/tabfmt", [os.path.join(here, "bin", "tabfmt")]),
                      ("tabfmt.py", [sys.executable, os.path.join(here, "tabfmt.py")])):
        p = subprocess.run(cmd + argv, input=data, capture_output=True, env=env, timeout=30)
        runs[name] = (p.returncode, p.stdout, p.stderr)
    a, b = runs["bin/tabfmt"], runs["tabfmt.py"]
    same = True
    for i, what in enumerate(("exit code", "stdout", "stderr")):
        if a[i] != b[i]:
            same = False
            print(f"--- {what} differs")
            print(f"bin/tabfmt: {a[i]!r}")
            print(f"tabfmt.py:  {b[i]!r}")
    print("SAME" if same else "DIFFERENT")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
