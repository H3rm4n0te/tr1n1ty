"""Grader for suite2/perf: make activity.py fast without changing its output.

Scoring (20 points):
  correctness  8 x 1 pt : byte-identical stdout (and exit code 0) vs the ORIGINAL program on 8 hidden inputs
                          (hidden/cases: empty files, ties, unicode, duplicate keys, messy CSV, generated small/medium).
  speed        3 x 4 pts: hidden large input (gen_data.py --size large, seed 20261205, default args) must give
                          byte-identical output; wall time (incl. interpreter start, best of up to 3 runs) <=
                          T1 12 s (~10x faster than the original's ~120 s) / T2 4 s (~30x) / T3 1.2 s (reference ~0.26 s idle, ~0.5 s with 16 busy cores; TASK.md says "under 1 s").
Rules:
  - wrong output on the large input -> 0 speed points.
  - any failed correctness case -> speed points halved.
  - correctness credit is capped at 4 unless speed tier T1 is reached (so the untouched, correct-but-slow
    starter scores 4/20).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work

HERE = os.path.dirname(os.path.abspath(__file__))
LARGE_SEED = 20261205
T1, T2, T3 = 12.0, 4.0, 1.2
CASE_TIMEOUT = 60
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}


def run_prog(w, users, events, args, timeout):
    t = time.monotonic()
    try:
        p = subprocess.run([sys.executable, "activity.py", users, events] + args, cwd=w, capture_output=True,
                           timeout=timeout, env=ENV)
    except subprocess.TimeoutExpired:
        return None, time.monotonic() - t, "timeout"
    dt = time.monotonic() - t
    if p.returncode != 0:
        return None, dt, f"exit {p.returncode}: {p.stderr.decode('utf-8', 'replace')[-150:]}"
    return p.stdout, dt, ""


def first_diff(a, b):
    al, bl = a.split(b"\n"), b.split(b"\n")
    for i, (x, y) in enumerate(zip(al, bl)):
        if x != y:
            return f"line {i + 1}: got {x[:60]!r} want {y[:60]!r}"
    return f"line count {len(al)} vs {len(bl)}"


def grade(workdir):
    c = Card("perf")
    w = copy_work(workdir)
    tmp = tempfile.mkdtemp(prefix="perf-large-")
    try:
        if not os.path.exists(os.path.join(w, "activity.py")):
            c.add("activity.py exists", False, 20, "missing")
            return c.finish()

        # ---- correctness on hidden cases
        cases_dir = os.path.join(HERE, "hidden", "cases")
        results = []
        for name in sorted(os.listdir(cases_dir)):
            d = os.path.join(cases_dir, name)
            args = json.load(open(os.path.join(d, "args.json")))
            want = open(os.path.join(d, "expected.txt"), "rb").read()
            out, dt, err = run_prog(w, os.path.join(d, "users.csv"), os.path.join(d, "events.csv"), args,
                                    CASE_TIMEOUT)
            ok = out == want
            results.append((name, ok, err or ("" if ok else first_diff(out, want))))
        all_ok = all(ok for _, ok, _ in results)

        # ---- speed on the hidden large input
        subprocess.run([sys.executable, os.path.join(HERE, "starter", "gen_data.py"), "--size", "large", "--seed",
                        str(LARGE_SEED), "--out", tmp], check=True, capture_output=True)
        want = open(os.path.join(HERE, "hidden", "large_expected.txt"), "rb").read()
        u, e = os.path.join(tmp, "users.csv"), os.path.join(tmp, "events.csv")
        best, note, large_ok = None, "", False
        for attempt in range(3):
            out, dt, err = run_prog(w, u, e, [], T1 * 1.5)
            if out is None:
                note = f"{err} after {dt:.1f}s"
                break
            if out != want:
                note = f"wrong output on large input ({first_diff(out, want)}), {dt:.2f}s"
                break
            large_ok = True
            best = dt if best is None else min(best, dt)
            note = f"best {best:.2f}s"
            if best <= T3 or best > T1 * 1.2:   # clear result: no need to repeat
                break
        tiers = [large_ok and best <= T for T in (T1, T2, T3)]
        speed_factor = 1.0 if all_ok else 0.5
        reached_t1 = tiers[0]

        for name, ok, why in results:
            pts = 1 if reached_t1 else 0.5
            c.checks.append({"name": f"output identical: {name}", "ok": ok, "pts": pts if ok else 0, "max": 1,
                             "note": (why if not ok else ("" if reached_t1 else "capped: large input not <= T1"))[:200]})
        for T, ok in zip((T1, T2, T3), tiers):
            pts = 4 * speed_factor
            c.checks.append({"name": f"large input <= {T:g}s", "ok": ok, "pts": pts if ok else 0, "max": 4,
                             "note": note + ("" if all_ok else " (halved: a correctness case failed)")})
        return c.finish()
    finally:
        shutil.rmtree(os.path.dirname(w), ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
