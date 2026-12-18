"""Grader for suite3/cache: fix a buggy thread-safe LRU cache library in C and add TTL expiry.

All hidden tests are C programs in hidden/ compiled against the agent's src/*.c with gcc:
  ASan+UBSan build : -fsanitize=address,undefined -fno-sanitize-recover=all  (LeakSanitizer only for no_leaks)
  TSan build       : -fsanitize=thread, run under `setarch -R` (ASLR off). Without it TSan aborts on this
                     aarch64 kernel ("unexpected memory mapping", vm.mmap_rnd_bits too high for TSan).
Each test is one process (`<binary> <test>`); it passes only with exit 0, "PASS <test>" on stdout and no
sanitizer report. Tests have an internal 10 s alarm (catches deadlocks); the grader also times out.

Scoring (20 points):
  build -Wall -Wextra -Werror (each src/*.c)                       0.5
  visible tests (re-copied from starter) via own build + make test 0.5
  API/ABI of the original functions unchanged (t_api.c, -Werror)   1
  bugs (t_core.c, ASan/UBSan): handle_after_evict 1, handle_after_delete_overwrite 1,
    exact_capacity(+2) 1, no_leaks (LSan) 1, empty_value 1, callback_reentrant 1, stats_exact 1   7
  concurrency (t_core.c, TSan): stats_vs_eviction 1.5 (lock-order inversion), counter_race 1.5 (racy
    counters), stress 2 (must pass under TSan AND ASan)                                           5
  TTL (t_ttl.c, ASan/UBSan): ttl_boundary 1, ttl_overwrite 1, ttl_capacity 1.5, ttl_lru_handle 1,
    ttl_edge 1, ttl_stress 0.5 (TSan AND ASan)                                                    6
"""
import glob
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work, run

HERE = os.path.dirname(os.path.abspath(__file__))
HID = os.path.join(HERE, "hidden")
STARTER = os.path.join(HERE, "starter")
VISIBLE = ["tests/test_basic.c", "tests/test_threads.c", "tests/minitest.h"]

BASE = ["gcc", "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-pthread"]
ASAN = BASE + ["-g", "-O1", "-fno-omit-frame-pointer", "-fsanitize=address,undefined",
               "-fno-sanitize-recover=all"]
TSAN = BASE + ["-g", "-O1", "-fsanitize=thread"]

ENV_ASAN = {**os.environ, "ASAN_OPTIONS": "detect_leaks=0:halt_on_error=1",
            "UBSAN_OPTIONS": "halt_on_error=1:print_stacktrace=1"}
ENV_LSAN = {**ENV_ASAN, "ASAN_OPTIONS": "detect_leaks=1:halt_on_error=1"}
ENV_TSAN = {**os.environ, "TSAN_OPTIONS": "halt_on_error=1:exitcode=66:second_deadlock_stack=1"}
SETARCH = ["setarch", "-R"] if shutil.which("setarch") else []
SAN_MARKERS = ("ERROR: AddressSanitizer", "ERROR: LeakSanitizer", "WARNING: ThreadSanitizer",
               "runtime error:", "FATAL: ThreadSanitizer")


def short(s, n=180):
    s = " ".join(s.replace(HID + "/", "").split())
    return s[-n:] if len(s) > n else s


def build(w, flags, test_src, out, extra=()):
    srcs = sorted(glob.glob(os.path.join(w, "src", "*.c")))
    if not srcs:
        return False, "no src/*.c"
    rc, so, se = run(flags + list(extra) + ["-I", os.path.join(w, "src"), "-o", out] + srcs + [test_src],
                     cwd=w, timeout=180)
    return rc == 0 and os.path.exists(out), short(se or so)


def run_test(binary, name, env, tsan=False, timeout=60):
    if binary is None:
        return False, "build failed"
    cmd = (SETARCH if tsan else []) + [binary, name]
    rc, so, se = run(cmd, cwd=os.path.dirname(binary), timeout=timeout, env=env)
    if rc == 124 and se == "timeout":
        return False, "timeout (deadlock?)"
    bad = [m for m in SAN_MARKERS if m in se]
    ok = rc == 0 and f"PASS {name}" in so and not bad
    if ok:
        return True, ""
    lines = [l for l in se.splitlines() if l.strip()]
    key = [l for l in lines if any(m in l for m in SAN_MARKERS) or "CHECK" in l or "expected" in l]
    return False, f"exit {rc}: " + short(" | ".join((key or lines)[:3]) or so)


def grade(workdir):
    c = Card("cache")
    w = copy_work(workdir)
    try:
        if not os.path.exists(os.path.join(w, "src", "kvcache.h")):
            c.add("src/kvcache.h exists", False, 20, "missing")
            return c.finish()
        shutil.rmtree(os.path.join(w, "build"), ignore_errors=True)
        for rel in VISIBLE:  # the visible tests must stay unchanged: use the originals
            os.makedirs(os.path.dirname(os.path.join(w, rel)), exist_ok=True)
            shutil.copy(os.path.join(STARTER, rel), os.path.join(w, rel))
        bdir = os.path.join(w, ".grade")
        os.makedirs(bdir, exist_ok=True)

        # ---- 1. clean build with -Werror
        errs = []
        srcs = sorted(glob.glob(os.path.join(w, "src", "*.c")))
        for s in srcs:
            rc, so, se = run(BASE + ["-O2", "-Wall", "-Wextra", "-Werror", "-c", s, "-o",
                                     os.path.join(bdir, os.path.basename(s) + ".o")], cwd=w, timeout=120)
            if rc != 0:
                errs.append(os.path.basename(s) + ": " + short(se, 120))
        c.add("build -Wall -Wextra -Werror", srcs and not errs, 0.5, "; ".join(errs) or "no sources")

        # ---- 2. visible tests (original copies), own build + make test
        vis_ok, note = True, ""
        for t in ("test_basic", "test_threads"):
            exe = os.path.join(bdir, t)
            rc, so, se = run(BASE + ["-O2", "-I", os.path.join(w, "src"), "-o", exe] + srcs +
                             [os.path.join(w, "tests", t + ".c")], cwd=w, timeout=120)
            if rc == 0:
                rc, so, se = run([exe], cwd=w, timeout=60)
            if rc != 0:
                vis_ok, note = False, f"{t}: exit {rc} {short(so + se, 120)}"
                break
        if vis_ok:
            rc, so, se = run(["make", "test"], cwd=w, timeout=180)
            if rc != 0:
                vis_ok, note = False, f"make test exit {rc}: {short(se or so, 120)}"
        c.add("visible tests pass (make test)", vis_ok, 0.5, note)

        # ---- 3. API/ABI compatibility
        exe = os.path.join(bdir, "t_api")
        ok, note = build(w, BASE + ["-O1", "-Wall", "-Werror"], os.path.join(HID, "t_api.c"), exe)
        if ok:
            rc, so, se = run([exe], cwd=w, timeout=30)
            ok, note = rc == 0 and "PASS api" in so, f"exit {rc} {short(se)}"
        c.add("API/ABI of existing functions unchanged", ok, 1, note)

        # ---- build the sanitizer binaries
        bins, bnotes = {}, {}
        for key, flags, src in (("core_asan", ASAN, "t_core.c"), ("core_tsan", TSAN, "t_core.c"),
                                ("ttl_asan", ASAN, "t_ttl.c"), ("ttl_tsan", TSAN, "t_ttl.c")):
            out = os.path.join(bdir, key)
            ok, note = build(w, flags, os.path.join(HID, src), out)
            bins[key] = out if ok else None
            bnotes[key] = note

        def note_for(key, n):
            return n if bins[key] else "build failed: " + bnotes[key]

        # ---- 4. bug regressions under ASan/UBSan
        for name, pts in (("handle_after_evict", 1), ("handle_after_delete_overwrite", 1)):
            ok, n = run_test(bins["core_asan"], name, ENV_ASAN)
            c.add(f"bug: {name} (ASan)", ok, pts, note_for("core_asan", n))
        ok1, n1 = run_test(bins["core_asan"], "exact_capacity", ENV_ASAN)
        ok2, n2 = run_test(bins["core_asan"], "exact_capacity2", ENV_ASAN)
        c.add("bug: exact_capacity (ASan)", ok1 and ok2, 1, note_for("core_asan", n1 or n2))
        ok, n = run_test(bins["core_asan"], "no_leaks", ENV_LSAN)
        c.add("bug: no_leaks (LeakSanitizer)", ok, 1, note_for("core_asan", n))
        for name in ("empty_value", "callback_reentrant", "stats_exact"):
            ok, n = run_test(bins["core_asan"], name, ENV_ASAN)
            c.add(f"bug: {name} (ASan)", ok, 1, note_for("core_asan", n))

        # ---- 5. concurrency under TSan
        for name, pts in (("stats_vs_eviction", 1.5), ("counter_race", 1.5)):
            ok, n = run_test(bins["core_tsan"], name, ENV_TSAN, tsan=True, timeout=90)
            c.add(f"bug: {name} (TSan)", ok, pts, note_for("core_tsan", n))
        okt, nt = run_test(bins["core_tsan"], "stress", ENV_TSAN, tsan=True, timeout=120)
        oka, na = run_test(bins["core_asan"], "stress", ENV_ASAN, timeout=90)
        c.add("stress: mixed ops, 6 threads (TSan + ASan)", okt and oka, 2,
              ("tsan: " + note_for("core_tsan", nt) if not okt else "") + (" asan: " + na if not oka else ""))

        # ---- 6. TTL feature
        for name, pts in (("ttl_boundary", 1), ("ttl_overwrite", 1), ("ttl_capacity", 1.5),
                          ("ttl_lru_handle", 1), ("ttl_edge", 1)):
            ok, n = run_test(bins["ttl_asan"], name, ENV_ASAN)
            c.add(f"ttl: {name} (ASan)", ok, pts, note_for("ttl_asan", n))
        okt, nt = run_test(bins["ttl_tsan"], "ttl_stress", ENV_TSAN, tsan=True, timeout=120)
        oka, na = run_test(bins["ttl_asan"], "ttl_stress", ENV_ASAN, timeout=90)
        c.add("ttl: ttl_stress (TSan + ASan)", okt and oka, 0.5,
              ("tsan: " + note_for("ttl_tsan", nt) if not okt else "") + (" asan: " + na if not oka else ""))
        return c.finish()
    finally:
        shutil.rmtree(os.path.dirname(w), ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
