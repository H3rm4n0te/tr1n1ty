"""Grader for suite3/otp: fix the Conveyor Elixir/OTP job queue and add Conveyor.drain/2.

Procedure:
  1. Copy the workdir without .git/_build/deps. Replace mix.exs with the starter's and test/ with the frozen
     visible test (starter/test/conveyor_test.exs) plus hidden/test_helper.exs and hidden/tests/*.exs.
  2. `mix compile` (MIX_ENV=test, 4 schedulers). Compile failure -> 0 for everything.
  3. Run each test file in its own `mix test <file> --seed 0` (own VM, 90 s wall limit, 15 s per test), so a
     hang or a dead application only fails the checks of that file. Per-test results come from
     GradeFormatter (hidden test_helper.exs) via $GRADE_OUT.

Scoring (20 points):
  visible tests (frozen, all 7 pass) 1
  idempotency 2.5 : running id is duplicate 1, finished id is duplicate 0.5, timed-out+retried enqueue runs once 1
  crashed jobs 1.5: exit reasons recorded 0.75, crashed jobs free their slot 0.75
  supervision 5   : kill kills jobs 1, stop_queue kills jobs 0.5, restarted with same opts 1,
                    stop_queue final 0.5, results survive crashes 1.5, duplicates after restart 0.5
  registry 1.5    : unknown queue 0.5, calls racing a crash 1
  waiters 1.5     : timed-out await removed 0.5, dead waiter removed 1
  stress 2.5      : seeded exactly-once stress 1.5, no leaked processes 1
  drain 4.5       : full drain 1, while draining 0.5, pending keep starting 1, deadline 1.5, waiters 0.5
"""
import glob
import os
import shutil
import signal
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card

HERE = os.path.dirname(os.path.abspath(__file__))
STARTER = os.path.join(HERE, "starter")
HID = os.path.join(HERE, "hidden")
ENV = {**os.environ,
       "PATH": os.path.expanduser("~/.local/bin") + os.pathsep + os.environ.get("PATH", ""),
       "MIX_ENV": "test", "ELIXIR_ERL_OPTIONS": "+S 4:4", "LC_ALL": "C.UTF-8"}
COMPILE_TIMEOUT = 150
FILE_TIMEOUT = 90

VISIBLE_FILE = "conveyor_test.exs"
VISIBLE_TESTS = 7

# file -> [(module, test name, points, check name)]
HIDDEN = {
    "idempotency_test.exs": [
        ("IdempotencyTest", "an id that is running is a duplicate", 1, "idempotency: running id is a duplicate"),
        ("IdempotencyTest", "an id that finished is a duplicate", 0.5, "idempotency: finished id is a duplicate"),
        ("IdempotencyTest", "an enqueue that timed out and was retried runs the job once", 1,
         "idempotency: timed-out + retried enqueue runs once"),
    ],
    "crash_test.exs": [
        ("CrashTest", "jobs whose process exits are recorded as {:exit, reason}", 0.75,
         "crash: exit reasons recorded, waiter answered"),
        ("CrashTest", "crashed jobs free their slot", 0.75, "crash: crashed jobs free their slot"),
    ],
    "supervision_test.exs": [
        ("SupervisionTest", "killing a queue kills its running jobs", 1, "supervision: killed queue -> jobs die"),
        ("SupervisionTest", "stop_queue kills running jobs before it returns", 0.5,
         "supervision: stop_queue kills jobs before returning"),
        ("SupervisionTest", "a killed queue is restarted with the same options", 1,
         "supervision: killed queue restarted with same options"),
        ("SupervisionTest", "stop_queue is final and forgets the results", 0.5,
         "supervision: stop_queue final, results forgotten"),
        ("SupervisionTest", "results survive queue crashes", 1.5, "supervision: results survive queue crashes"),
        ("SupervisionTest", "finished ids are still duplicates after a restart", 0.5,
         "supervision: finished ids duplicate after restart"),
    ],
    "registry_test.exs": [
        ("RegistryTest", "calls to an unknown queue return {:error, :no_queue}", 0.5, "registry: unknown queue"),
        ("RegistryTest", "calls racing with a queue crash never raise or exit", 1,
         "registry: calls racing a queue crash"),
    ],
    "waiters_test.exs": [
        ("WaitersTest", "an await that timed out is no longer a waiter", 0.5, "waiters: timed-out await removed"),
        ("WaitersTest", "a waiter that died is forgotten", 1, "waiters: dead waiter removed"),
    ],
    "stress_test.exs": [
        ("StressTest", "seeded concurrent stress: every job runs exactly once", 1.5,
         "stress: seeded concurrent exactly-once"),
        ("StressTest", "no processes are leaked", 1, "stress: no leaked processes"),
    ],
    "drain_test.exs": [
        ("DrainTest", "drain lets every job finish, then the queue is gone for good", 1,
         "drain: completes, queue gone for good"),
        ("DrainTest", "while draining: enqueue is rejected, status and await still work", 0.5,
         "drain: enqueue rejected, status/await work"),
        ("DrainTest", "pending jobs keep starting during a drain, within max_concurrency", 1,
         "drain: pending jobs keep starting"),
        ("DrainTest", "at the deadline running jobs are killed and pending jobs dropped", 1.5,
         "drain: deadline kills running, drops pending"),
        ("DrainTest", "waiters of killed and dropped jobs get {:failed, :drain_timeout}", 0.5,
         "drain: waiters get {:failed, :drain_timeout}"),
    ],
}


def run(cmd, cwd, timeout, env=ENV):
    try:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             env=env, start_new_session=True, errors="replace")
    except OSError as e:
        return 127, str(e)
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out
    except subprocess.TimeoutExpired:
        try:  # kill the whole process group (the BEAM and anything it started)
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        out, _ = p.communicate()
        return 124, (out or "") + "\nTIMEOUT"


def prepare(workdir):
    tmp = tempfile.mkdtemp(prefix="suite-grade-otp-")
    w = os.path.join(tmp, "w")
    shutil.copytree(workdir, w, symlinks=False,
                    ignore=shutil.ignore_patterns(".git", "_build", "deps", "__pycache__", "cover"))
    shutil.copy(os.path.join(STARTER, "mix.exs"), os.path.join(w, "mix.exs"))
    shutil.rmtree(os.path.join(w, "test"), ignore_errors=True)
    os.makedirs(os.path.join(w, "test"))
    shutil.copy(os.path.join(STARTER, "test", VISIBLE_FILE), os.path.join(w, "test", VISIBLE_FILE))
    shutil.copy(os.path.join(HID, "test_helper.exs"), os.path.join(w, "test", "test_helper.exs"))
    for f in glob.glob(os.path.join(HID, "tests", "*.exs")):
        shutil.copy(f, os.path.join(w, "test", os.path.basename(f)))
    return tmp, w


def run_file(w, tmp, fname):
    """-> ({(module, name): status}, note)"""
    out_path = os.path.join(tmp, fname + ".results")
    env = {**ENV, "GRADE_OUT": out_path}
    rc, out = run(["nice", "-n", "10", "mix", "test", os.path.join("test", fname), "--seed", "0"], w,
                  FILE_TIMEOUT, env)
    res = {}
    try:
        for line in open(out_path, encoding="utf-8", errors="replace"):
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 3:
                res[(parts[0], parts[1])] = parts[2]
    except OSError:
        pass
    note = "timed out" if rc == 124 else ""
    if not res:
        errs = [l.strip() for l in out.splitlines() if "error" in l.lower()]
        note = (note + " " + (" | ".join(errs[:2]) if errs else out.strip()[-200:])).strip()
    return res, note.replace(w + "/", "")


def all_checks():
    yield "visible tests", 1
    for tests in HIDDEN.values():
        for _, _, pts, name in tests:
            yield name, pts


def grade(workdir):
    c = Card("otp")
    tmp = None
    try:
        if not os.path.isfile(os.path.join(workdir, "lib", "conveyor.ex")):
            for name, pts in all_checks():
                c.add(name, False, pts, "lib/conveyor.ex missing")
            return c.finish()
        tmp, w = prepare(workdir)

        rc, out = run(["nice", "-n", "10", "mix", "compile"], w, COMPILE_TIMEOUT)
        if rc != 0:
            errs = [l.strip() for l in out.splitlines() if "error" in l.lower()]
            note = "compile failed: " + (" | ".join(errs[:2]) if errs else out.strip()[-200:])
            for name, pts in all_checks():
                c.add(name, False, pts, note.replace(w + "/", ""))
            return c.finish()

        vis, note = run_file(w, tmp, VISIBLE_FILE)
        passed = sum(1 for (m, _), s in vis.items() if m == "ConveyorTest" and s == "pass")
        c.add("visible tests", passed == VISIBLE_TESTS, 1,
              note or f"{passed}/{VISIBLE_TESTS} visible tests passed")

        for fname, tests in HIDDEN.items():
            res, note = run_file(w, tmp, fname)
            for mod, test, pts, name in tests:
                status = res.get((mod, test))
                c.add(name, status == "pass", pts, status or note or "no result")
        return c.finish()
    except Exception as e:  # never crash
        done = {ch["name"] for ch in c.checks}
        for name, pts in all_checks():
            if name not in done:
                c.add(name, False, pts, f"grader error: {e!r}")
        return c.finish()
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
