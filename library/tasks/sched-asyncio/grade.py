"""Grader for suite3 task `sched`: fix concurrency bugs in the `jobrun` asyncio job scheduler and add
a `max_failures` circuit breaker.

Each hidden test runs in its own process with a time limit (a hang or crash = that check fails).
Before testing, jobrun/clock.py and tests/test_scheduler.py are restored from the original starter.

Scoring (20 points):
  visible tests (tests/test_scheduler.py, original copy) all pass      1.5
  problem 1-8 regression tests (hidden/_hidden/test_bugs.py)           10  (1.25 per problem; p2 = 0.75 + 0.5)
  max_failures feature tests (hidden/_hidden/test_feature.py)          4   (5 x 0.8)
  seeded stress test, 200 random DAGs per mode, invariants of SPEC.md  4.5 (3 modes x 1.5)
"""
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STARTER = os.path.join(HERE, "starter")

CHECKS = [
    # (label, unittest id, points, timeout seconds)
    ("visible tests (original tests/test_scheduler.py)", "tests.test_scheduler", 1.5, 30),
    ("P1 no deadlock: retrying job with waiting dependents",
     "_hidden.test_bugs.Bugs.test_p1_no_deadlock_when_job_with_waiting_dependents_retries", 1.25, 15),
    ("P2 retries take rate-limit tokens", "_hidden.test_bugs.Bugs.test_p2_retries_respect_rate_limit", 0.75, 15),
    ("P2 retry waits for a token used by other jobs",
     "_hidden.test_bugs.Bugs.test_p2b_retry_waits_for_token_after_other_jobs", 0.5, 15),
    ("P3 bucket never exceeds burst after idle",
     "_hidden.test_bugs.Bugs.test_p3_bucket_never_holds_more_than_burst_after_idle", 1.25, 15),
    ("P4 cancel running job -> cancelled, no retry", "_hidden.test_bugs.Bugs.test_p4_cancel_running_job", 1.25, 15),
    ("P5 timeout waits for function cleanup",
     "_hidden.test_bugs.Bugs.test_p5_timeout_waits_for_function_cleanup", 1.25, 15),
    ("P6 backoff schedule", "_hidden.test_bugs.Bugs.test_p6_backoff_schedule", 1.25, 15),
    ("P7 final state/counts follow last attempt",
     "_hidden.test_bugs.Bugs.test_p7_final_state_and_counts_follow_last_attempt", 1.25, 15),
    ("P8 dependents of cancelled job are cancelled",
     "_hidden.test_bugs.Bugs.test_p8_dependents_of_cancelled_job_are_cancelled", 1.25, 15),
    ("F1 circuit opens: not-started jobs cancelled",
     "_hidden.test_feature.Feature.test_f1_open_cancels_jobs_not_started", 0.8, 15),
    ("F2 running attempts finish, no retry after open",
     "_hidden.test_feature.Feature.test_f2_running_attempts_finish_but_do_not_retry", 0.8, 15),
    ("F3 jobs waiting to retry end with last outcome",
     "_hidden.test_feature.Feature.test_f3_jobs_waiting_to_retry_end_with_last_outcome", 0.8, 15),
    ("F4 trigger's dependents skipped; skips do not count",
     "_hidden.test_feature.Feature.test_f4_trigger_dependents_skipped_and_skips_do_not_count", 0.8, 15),
    ("F5 timeouts count; max_failures validation; default off",
     "_hidden.test_feature.Feature.test_f5_timeouts_count_and_validation", 0.8, 15),
    ("stress A: failures, retries, timeouts (200 seeds)",
     "_hidden.test_stress.Stress.test_stress_a_failures_retries_timeouts", 1.5, 60),
    ("stress B: + rate limits (200 seeds)", "_hidden.test_stress.Stress.test_stress_b_rate_limits", 1.5, 60),
    ("stress C: + cancellations (200 seeds)", "_hidden.test_stress.Stress.test_stress_c_cancellation", 1.5, 60),
]

ENV = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
ENV.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8"})


def _why(err):
    lines = [l for l in err.splitlines() if l.strip()]
    for pat in (r"^(\w+Error|\w+Exception|Deadlock|VirtualTimeExceeded|AssertionError)\b.*",
                r"^jobrun\.clock\.\w+:.*", r"^seed \d+:.*", r"^\d+/\d+ seeds failed.*"):
        hits = [l for l in lines if re.match(pat, l.strip())]
        if hits:
            return hits[-1].strip()
    return (lines[-1] if lines else "no output").strip()


def _run_one(w, test_id, timeout):
    try:
        p = subprocess.run([sys.executable, "-m", "unittest", "-q", test_id], cwd=w, capture_output=True,
                           text=True, timeout=timeout, env=ENV, errors="replace")
    except subprocess.TimeoutExpired:
        return False, f"killed after {timeout} s (hang?)"
    ok = p.returncode == 0 and re.search(r"^OK", p.stderr, re.M) is not None
    if ok:
        return True, ""
    seeds = re.search(r"(\d+/\d+ seeds failed)", p.stderr)
    first = re.search(r"^seed \d+: .*", p.stderr, re.M)
    if seeds:
        return False, f"{seeds.group(1)}; {first.group(0) if first else ''}"
    return False, _why(p.stderr)


def grade(workdir):
    c = Card("sched")
    w = None
    try:
        w = copy_work(workdir)
        if not os.path.isfile(os.path.join(w, "jobrun", "scheduler.py")):
            for label, _, pts, _ in CHECKS:
                c.add(label, False, pts, "jobrun/scheduler.py missing")
            return c.finish()
        # restore frozen files and install the hidden tests
        shutil.copy(os.path.join(STARTER, "jobrun", "clock.py"), os.path.join(w, "jobrun", "clock.py"))
        os.makedirs(os.path.join(w, "tests"), exist_ok=True)
        for f in ("__init__.py", "test_scheduler.py"):
            shutil.copy(os.path.join(STARTER, "tests", f), os.path.join(w, "tests", f))
        shutil.rmtree(os.path.join(w, "_hidden"), ignore_errors=True)
        shutil.copytree(os.path.join(HERE, "hidden", "_hidden"), os.path.join(w, "_hidden"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(_run_one, w, tid, to) for _, tid, _, to in CHECKS]
            results = [f.result() for f in futs]
        for (label, _, pts, _), (ok, note) in zip(CHECKS, results):
            c.add(label, ok, pts, note)
        return c.finish()
    except Exception as e:  # never crash the suite runner
        done = {x["name"] for x in c.checks}
        for label, _, pts, _ in CHECKS:
            if label not in done:
                c.add(label, False, pts, f"grader error: {type(e).__name__}: {e}")
        return c.finish()
    finally:
        if w:
            shutil.rmtree(os.path.dirname(w), ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
