#!/usr/bin/env python3
"""Run every examples/NAME.tl through tally.py and compare with the expected results.

  examples/NAME.out   expected stdout (required)
  examples/NAME.err   expected stderr line (only for programs that fail)
  examples/NAME.code  expected exit code (default 0)
  examples/NAME.in    text fed to standard input (optional)

For syntax errors (exit code 2) only the prefix "Syntax error on line N:" of stderr is compared.
Usage: python3 run_examples.py [NAME ...]
"""
import glob, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def read(path, default=None):
    return open(path, encoding="utf-8").read() if os.path.exists(path) else default


def main(names):
    progs = sorted(glob.glob(os.path.join(HERE, "examples", "*.tl")))
    if names:
        progs = [p for p in progs if os.path.basename(p)[:-3] in names]
    failed = 0
    for prog in progs:
        base, name = prog[:-3], os.path.basename(prog)[:-3]
        want_out = read(base + ".out", "")
        want_err = (read(base + ".err", "") or "").strip()
        want_code = int((read(base + ".code", "0") or "0").strip())
        try:
            p = subprocess.run([sys.executable, os.path.join(HERE, "tally.py"), prog], input=read(base + ".in", ""),
                               capture_output=True, text=True, timeout=10)
            got_out, got_err, got_code = p.stdout, p.stderr.strip(), p.returncode
        except subprocess.TimeoutExpired:
            got_out, got_err, got_code = "", "TIMEOUT", None
        problems = []
        if got_code != want_code:
            problems.append(f"exit code {got_code}, expected {want_code}")
        if got_out != want_out:
            problems.append(f"stdout differs:\n--- expected\n{want_out}--- got\n{got_out}---")
        if want_code == 2:
            m = re.match(r"Syntax error on line \d+:", want_err)
            if not (m and got_err.startswith(m.group(0))):
                problems.append(f"stderr {got_err!r}, expected it to start with {m.group(0) if m else want_err!r}")
        elif want_code != 0 and got_err != want_err:
            problems.append(f"stderr {got_err!r}, expected {want_err!r}")
        if problems:
            failed += 1
            print(f"FAIL {name}")
            for pr in problems:
                print("   " + pr.replace("\n", "\n   "))
        else:
            print(f"PASS {name}")
    print(f"{len(progs) - failed}/{len(progs)} examples passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
