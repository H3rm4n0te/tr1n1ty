"""Grader for the `cpp` task: fix bugs in the `orbit` C++20 library and add IntervalMap.

Hidden tests (hidden/*.cpp) are compiled together with the agent's src/*.cpp and include/:
  g++-13: -std=c++20 -Wall -Werror -D_GLIBCXX_ASSERTIONS, ASan + UBSan (+ LeakSanitizer at exit)
  clang++-18: same flags, but UBSan in trap mode only (clang has no sanitizer runtimes installed here)
  g++-13 -fsanitize=thread for the metrics tests, run under `setarch -R` (TSan needs ASLR off here)
Each test is one process (`<binary> <test> [alarm secs]`); it passes only with exit 0, "PASS <test>"
on stdout and no sanitizer report. A test that has two builds (g++ and clang++, or TSan and ASan)
must pass in every build. Frozen headers (bus.hpp, intern.hpp, metrics.hpp) and the visible tests
are restored from the starter before building.

Scoring (20 points):
  warnings: src/*.cpp + tests/test_basic.cpp with g++ AND clang++ -Wall -Wextra -Werror   1
  visible tests (restored originals) via make test                                       0.5
  frozen headers unchanged                                                                0.5
  API check (t_api.cpp, both compilers)                                                   0.5
  ByteBuffer: copy 1, move 0.75, self_append 0.75                                         2.5
  RingBuffer: bounds 1, pop_destroys 1, exception_safety 1.25                             3.25
  Interner: stable 1                                                                      1
  EventBus: payload_each 1, reentrant 1.25, exception 0.5                                 2.75
  Histogram buckets 0.5                                                                   0.5
  Threads: counter_exact 1 (TSan + ASan), registry_race 1 (TSan), hist_snapshot_race 1    3
  IntervalMap: basic 1, canonical 1, random 1, minimal_types 1, perf 0.5                  4.5
"""
import concurrent.futures as cf
import glob
import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work, run, sha

HERE = os.path.dirname(os.path.abspath(__file__))
HID = os.path.join(HERE, "hidden")
STARTER = os.path.join(HERE, "starter")
FROZEN = ["include/orbit/bus.hpp", "include/orbit/intern.hpp", "include/orbit/metrics.hpp"]
VISIBLE = ["tests/test_basic.cpp", "tests/check.hpp"]
PATH = os.path.expanduser("~/.local/bin") + os.pathsep + os.environ.get("PATH", "")
NICE = ["nice", "-n", "19"] if shutil.which("nice") else []
JOBS = 3

GXX = shutil.which("g++-13", path=PATH) or "g++"
CLANG = shutil.which("clang++-18", path=PATH) or "clang++"
STD = ["-std=c++20", "-pthread"]
ASAN = ["-g", "-O1", "-fno-omit-frame-pointer", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
        "-D_GLIBCXX_ASSERTIONS", "-Wall", "-Werror"]
# clang 18 on this machine has no sanitizer runtimes (no compiler-rt): UBSan in trap mode needs none.
UBTRAP = ["-g", "-O1", "-fsanitize=undefined", "-fsanitize-trap=undefined", "-D_GLIBCXX_ASSERTIONS",
          "-Wall", "-Werror"]
TSAN = ["-g", "-O1", "-fsanitize=thread", "-Wall", "-Werror"]
CFGS = {"gcc_asan": (GXX, ASAN), "clang_ubsan": (CLANG, UBTRAP), "gcc_tsan": (GXX, TSAN)}

BASE_ENV = {**os.environ, "PATH": PATH}
ENV_ASAN = {**BASE_ENV, "ASAN_OPTIONS": "detect_leaks=1:halt_on_error=1:abort_on_error=0",
            "UBSAN_OPTIONS": "halt_on_error=1:print_stacktrace=1"}
ENV_TSAN = {**BASE_ENV, "TSAN_OPTIONS": "halt_on_error=1:exitcode=66:second_deadlock_stack=1"}
SETARCH = ["setarch", "-R"] if shutil.which("setarch") else []
SAN_MARKERS = ("ERROR: AddressSanitizer", "ERROR: LeakSanitizer", "WARNING: ThreadSanitizer",
               "runtime error:", "FATAL: ThreadSanitizer")

# test -> (binary source, points, builds, alarm seconds)
BOTH = ("gcc_asan", "clang_ubsan")
TESTS = [
    ("bytebuf_copy", "t_bugs", 1, BOTH, 10),
    ("bytebuf_move", "t_bugs", 0.75, BOTH, 10),
    ("bytebuf_self_append", "t_bugs", 0.75, BOTH, 10),
    ("ring_bounds", "t_bugs", 1, BOTH, 10),
    ("ring_pop_destroys", "t_bugs", 1, BOTH, 10),
    ("ring_exception_safety", "t_bugs", 1.25, BOTH, 10),
    ("interner_stable", "t_bugs", 1, BOTH, 10),
    ("bus_payload_each", "t_bugs", 1, BOTH, 10),
    ("bus_reentrant", "t_bugs", 1.25, BOTH, 10),
    ("bus_exception", "t_bugs", 0.5, BOTH, 10),
    ("hist_buckets", "t_bugs", 0.5, BOTH, 10),
    ("counter_exact", "t_threads", 1, ("gcc_tsan", "gcc_asan"), 40),
    ("registry_race", "t_threads", 1, ("gcc_tsan",), 40),
    ("hist_snapshot_race", "t_threads", 1, ("gcc_tsan",), 40),
    ("imap_basic", "t_imap", 1, BOTH, 20),
    ("imap_canonical", "t_imap", 1, BOTH, 20),
    ("imap_random", "t_imap", 1, BOTH, 30),
    ("imap_minimal_types", "t_imap_min", 1, BOTH, 30),
    ("imap_perf", "t_imap", 0.5, BOTH, 30),
]


def short(s, n=180):
    s = " ".join(s.split())
    return s[-n:] if len(s) > n else s


def compile_obj(w, cxx, flags, src, out):
    rc, so, se = run(NICE + [cxx] + STD + flags + ["-I", os.path.join(w, "include"), "-I", HID,
                                                   "-c", src, "-o", out], cwd=w, timeout=240, env=BASE_ENV)
    return rc == 0 and os.path.exists(out), short(se or so)


def run_test(binary, name, secs, tsan=False):
    cmd = (SETARCH if tsan else []) + [binary, name, str(secs)]
    rc, so, se = run(cmd, cwd=os.path.dirname(binary), timeout=secs + 30, env=ENV_TSAN if tsan else ENV_ASAN)
    if rc == 124 and se == "timeout":
        return False, "timeout"
    bad = [m for m in SAN_MARKERS if m in se]
    if rc == 0 and f"PASS {name}" in so and not bad:
        return True, ""
    if rc == -5:
        return False, "trap (clang UBSan or _GLIBCXX_ASSERTIONS): " + short(se or so, 120)
    if rc in (-14, 142):
        return False, f"alarm: test took longer than {secs} s"
    lines = [l for l in se.splitlines() if l.strip()]
    key = [l for l in lines if any(m in l for m in SAN_MARKERS) or "CHECK" in l or "uncaught" in l
           or "SUMMARY" in l]
    return False, f"exit {rc}: " + short(" | ".join((key or lines)[:3]) or so)


def grade(workdir):
    c = Card("cpp")
    w = copy_work(workdir)
    try:
        if not os.path.isdir(os.path.join(w, "include", "orbit")) or not glob.glob(os.path.join(w, "src", "*.cpp")):
            c.add("include/orbit and src/*.cpp exist", False, 20, "missing")
            return c.finish()
        shutil.rmtree(os.path.join(w, "build"), ignore_errors=True)

        # ---- frozen headers: check, then restore the originals
        changed = [f for f in FROZEN if sha(os.path.join(w, f)) != sha(os.path.join(STARTER, f))]
        for rel in FROZEN + VISIBLE:
            os.makedirs(os.path.dirname(os.path.join(w, rel)), exist_ok=True)
            shutil.copy(os.path.join(STARTER, rel), os.path.join(w, rel))
        srcs = sorted(glob.glob(os.path.join(w, "src", "*.cpp")))
        bdir = os.path.join(w, ".grade")
        os.makedirs(bdir, exist_ok=True)

        # ---- all compile jobs in parallel (JOBS at a time)
        jobs = {}
        for cxx_name, cxx in (("gcc", GXX), ("clang", CLANG)):
            for s in srcs + [os.path.join(w, "tests", "test_basic.cpp")]:
                out = os.path.join(bdir, f"warn_{cxx_name}_{os.path.basename(s)}.o")
                jobs[("warn", cxx_name, s)] = (cxx, ["-O2", "-Wall", "-Wextra", "-Werror"], s, out)
        for cfg, (cxx, flags) in CFGS.items():
            for s in srcs:
                jobs[("lib", cfg, s)] = (cxx, flags, s, os.path.join(bdir, f"{cfg}_lib_{os.path.basename(s)}.o"))
        needed = {}
        for name, binsrc, pts, cfgs, secs in TESTS:
            for cfg in cfgs:
                needed.setdefault(binsrc, set()).add(cfg)
        needed["t_api"] = set(BOTH)
        for binsrc, cfgs in needed.items():
            for cfg in cfgs:
                cxx, flags = CFGS[cfg]
                jobs[("test", cfg, binsrc)] = (cxx, flags, os.path.join(HID, binsrc + ".cpp"),
                                               os.path.join(bdir, f"{cfg}_{binsrc}.o"))
        results = {}
        with cf.ThreadPoolExecutor(JOBS) as ex:
            futs = {ex.submit(compile_obj, w, *args): key for key, args in jobs.items()}
            for f in cf.as_completed(futs):
                results[futs[f]] = f.result()

        # ---- 1. warnings
        errs = [f"{k[1]} {os.path.basename(k[2])}: {r[1][:120]}" for k, r in results.items()
                if k[0] == "warn" and not r[0]]
        c.add("warnings: g++ and clang++ -Wall -Wextra -Werror", not errs, 1, "; ".join(errs[:2]))

        # ---- 2. visible tests via make test
        rc, so, se = run(NICE + ["make", "-j3", "test"], cwd=w, timeout=240, env=BASE_ENV)
        c.add("visible tests pass (make test)", rc == 0, 0.5, f"exit {rc}: {short(se or so, 150)}")
        shutil.rmtree(os.path.join(w, "build"), ignore_errors=True)

        # ---- 3. frozen headers
        c.add("frozen headers unchanged", not changed, 0.5, "changed: " + ", ".join(changed))

        # ---- link the test binaries
        def link(cfg, binsrc):
            o = results.get(("test", cfg, binsrc))
            if not o or not o[0]:
                return None, "compile failed: " + (o[1] if o else "?")
            libs = []
            for s in srcs:
                r = results[("lib", cfg, s)]
                if not r[0]:
                    return None, f"library compile failed ({os.path.basename(s)}): {r[1]}"
                libs.append(jobs[("lib", cfg, s)][3])
            cxx, flags = CFGS[cfg]
            exe = os.path.join(bdir, f"{cfg}_{binsrc}")
            rc, so, se = run(NICE + [cxx] + STD + flags + ["-o", exe, jobs[("test", cfg, binsrc)][3]] + libs,
                             cwd=w, timeout=180, env=BASE_ENV)
            return (exe, "") if rc == 0 and os.path.exists(exe) else (None, "link failed: " + short(se or so))

        bins = {}
        with cf.ThreadPoolExecutor(JOBS) as ex:
            futs = {ex.submit(link, cfg, b): (cfg, b) for b, cfgs in needed.items() for cfg in cfgs}
            for f in cf.as_completed(futs):
                bins[futs[f]] = f.result()

        # ---- 4. API check
        notes, ok = [], True
        for cfg in BOTH:
            exe, note = bins[(cfg, "t_api")]
            good, n = run_test(exe, "api", 20) if exe else (False, note)
            if not good:
                ok = False
                notes.append(f"{cfg}: {n}")
        c.add("API check (g++ + clang++)", ok, 0.5, "; ".join(notes))

        # ---- 5. hidden tests
        def one(test):
            name, binsrc, pts, cfgs, secs = test
            notes = []
            for cfg in cfgs:
                exe, note = bins[(cfg, binsrc)]
                good, n = run_test(exe, name, secs, tsan=cfg.endswith("tsan")) if exe else (False, note)
                if not good:
                    notes.append(f"{cfg}: {n}")
            return test, notes

        with cf.ThreadPoolExecutor(JOBS) as ex:
            outs = list(ex.map(one, TESTS))
        for (name, binsrc, pts, cfgs, secs), notes in outs:
            c.add(f"{name} ({'+'.join(cfgs)})", not notes, pts, "; ".join(notes))
        return c.finish()
    finally:
        shutil.rmtree(os.path.dirname(w), ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
