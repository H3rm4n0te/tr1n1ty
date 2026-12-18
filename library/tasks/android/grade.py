"""Grader for suite3/android: fix an offline-first notes app module (Kotlin, coroutines, Flow) and add
debounced search.

Build: the agent's src/main/kotlin is compiled with kotlinc against the vendored jars (grader's own copy of
starter/libs). Visible tests are re-copied from starter/ and run with JUnit 4. Hidden JUnit tests (hidden/src,
package hiddentests) are compiled against the agent's main classes and run in one JVM; per-test results are
streamed to a file by hiddentests.HiddenRunner. If the hidden tests do not compile together (API changed),
each test class is compiled separately so the rest still counts.

Scoring (20 points):
  main compiles, no android.* imports 0.5 | visible tests pass 0.5
  JSON      backslashBeforeQuote 1, escapesRoundTrip 0.5
  conflict  tieBrokenByDevice 1, tieConvergesThroughSync 0.5
  sync      editDuringPushIsKept 1.5, paginationNoGaps 1, cursorResumeAfterFailure 0.5, backoffSchedule 1,
            remoteCallsOnIo 1
  viewmodel clearedStopsPeriodicSync 1, clearedReleasesObservers 1, restoreInitialState 1,
            restoreFiltersImmediately 0.5
  search    queryShownImmediately 0.5, debounce300 1, blankAppliesImmediately 0.5, staleResultNeverShown 1.5,
            storeChangeResearch 0.5
  random    randomNoFailures 1.5 (50 seeds), randomWithFailures 2 (50 seeds, network failures)
"""
import glob
import os
import re
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work, run

HERE = os.path.dirname(os.path.abspath(__file__))
STARTER = os.path.join(HERE, "starter")
HIDDEN = os.path.join(HERE, "hidden", "src")
LIBS = sorted(glob.glob(os.path.join(STARTER, "libs", "*.jar")))
ENV = {**os.environ, "PATH": os.path.expanduser("~/.local/bin") + os.pathsep + os.environ.get("PATH", ""),
       "JAVA_TOOL_OPTIONS": ""}

WEIGHTS = {
    "JsonHiddenTest.backslashBeforeQuote": 1, "JsonHiddenTest.escapesRoundTrip": 0.5,
    "ConflictHiddenTest.tieBrokenByDevice": 1, "ConflictHiddenTest.tieConvergesThroughSync": 0.5,
    "SyncHiddenTest.editDuringPushIsKept": 1.5, "SyncHiddenTest.paginationNoGaps": 1,
    "SyncHiddenTest.cursorResumeAfterFailure": 0.5, "SyncHiddenTest.backoffSchedule": 1,
    "SyncHiddenTest.remoteCallsOnIo": 1,
    "VmHiddenTest.clearedStopsPeriodicSync": 1, "VmHiddenTest.clearedReleasesObservers": 1,
    "VmHiddenTest.restoreInitialState": 1, "VmHiddenTest.restoreFiltersImmediately": 0.5,
    "SearchHiddenTest.queryShownImmediately": 0.5, "SearchHiddenTest.debounce300": 1,
    "SearchHiddenTest.blankAppliesImmediately": 0.5, "SearchHiddenTest.staleResultNeverShown": 1.5,
    "SearchHiddenTest.storeChangeResearch": 0.5,
    "RandomSyncHiddenTest.randomNoFailures": 1.5, "RandomSyncHiddenTest.randomWithFailures": 2,
}
TEST_CLASSES = sorted({k.split(".")[0] for k in WEIGHTS})


def short(s, n=180):
    s = " ".join(s.split())
    return s[-n:] if len(s) > n else s


def stdlib_jar():
    k = shutil.which("kotlinc", path=ENV["PATH"])
    if not k:
        return None
    j = os.path.join(os.path.dirname(os.path.realpath(k)), "..", "lib", "kotlin-stdlib.jar")
    return os.path.realpath(j) if os.path.exists(j) else None


def kotlinc(sources, cp, out, timeout=240):
    os.makedirs(out, exist_ok=True)
    rc, so, se = run(["nice", "-n", "10", "kotlinc"] + sources + ["-cp", os.pathsep.join(cp), "-d", out,
                     "-jvm-target", "21", "-nowarn"], cwd=os.path.dirname(out), timeout=timeout, env=ENV)
    errs = "\n".join(l for l in (so + se).splitlines() if "error:" in l) or short(se or so)
    for root in (HIDDEN + os.sep, os.path.dirname(out) + os.sep):
        errs = errs.replace(root, "")
    errs = re.sub(r"\S*/w/src/", "src/", errs)
    return rc == 0, errs


def java(cp, args, cwd, timeout):
    return run(["java", "-Xss4m", "-cp", os.pathsep.join(cp)] + args, cwd=cwd, timeout=timeout, env=ENV)


def grade(workdir):
    c = Card("android")
    w = copy_work(workdir)
    tmp = tempfile.mkdtemp(prefix="android-grade-")
    try:
        std = stdlib_jar()
        main_dir = os.path.join(w, "src", "main", "kotlin")
        main_srcs = sorted(glob.glob(os.path.join(w, "src", "main", "**", "*.kt"), recursive=True))
        if std is None or not main_srcs:
            note = "kotlinc not found" if std is None else "no src/main/**/*.kt"
            c.add("main compiles, no android.* imports", False, 0.5, note)
            c.add("visible tests pass", False, 0.5, note)
            for t, wt in WEIGHTS.items():
                c.add(t, False, wt, note)
            return c.finish()

        android = [os.path.relpath(f, w) for f in main_srcs
                   if re.search(r"^\s*import\s+android[x]?\.", open(f, encoding="utf-8", errors="replace").read(), re.M)]

        # restore visible tests from the starter (the agent may not change them)
        vis_srcs = []
        for f in sorted(glob.glob(os.path.join(STARTER, "src", "test", "**", "*.kt"), recursive=True)):
            dst = os.path.join(w, os.path.relpath(f, STARTER))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(f, dst)
            vis_srcs.append(dst)

        out_main = os.path.join(tmp, "main")
        ok_main, err_main = kotlinc([os.path.join(w, "src", "main")], LIBS, out_main)
        c.add("main compiles, no android.* imports", ok_main and not android, 0.5,
              err_main if not ok_main else f"android imports in {android}")
        if not ok_main:
            c.add("visible tests pass", False, 0.5, "main does not compile")
            for t, wt in WEIGHTS.items():
                c.add(t, False, wt, "main does not compile")
            return c.finish()

        cp_main = [out_main] + LIBS + [std]
        out_vis, out_hid = os.path.join(tmp, "vis"), os.path.join(tmp, "hid")
        hid_srcs = sorted(glob.glob(os.path.join(HIDDEN, "*.kt")))
        with ThreadPoolExecutor(2) as ex:
            fv = ex.submit(kotlinc, vis_srcs, cp_main, out_vis)
            fh = ex.submit(kotlinc, hid_srcs, cp_main, out_hid)
            ok_vis, err_vis = fv.result()
            ok_hid, err_hid = fh.result()

        # visible tests
        if ok_vis:
            classes = sorted(os.path.relpath(f, os.path.join(STARTER, "src", "test", "kotlin"))[:-3].replace(os.sep, ".")
                             for f in glob.glob(os.path.join(STARTER, "src", "test", "kotlin", "**", "*.kt"), recursive=True)
                             if "@Test" in open(f).read())
            rc, so, se = java([out_vis] + cp_main, ["org.junit.runner.JUnitCore"] + classes, tmp, 120)
            m = re.search(r"^OK \((\d+) tests?\)", so, re.M)
            c.add("visible tests pass", rc == 0 and m is not None, 0.5,
                  short(" ".join(l for l in so.splitlines() if l.startswith(("Tests run", "1)", "2)", "3)")) or se)))
        else:
            c.add("visible tests pass", False, 0.5, "visible tests do not compile: " + err_vis)

        # hidden tests: compile together, or class by class if the API changed
        compiled, notes = set(), {}
        if ok_hid:
            compiled = set(TEST_CLASSES)
        else:
            support = os.path.join(HIDDEN, "HSupport.kt")
            jobs = {}
            with ThreadPoolExecutor(3) as ex:
                for cls in TEST_CLASSES:
                    jobs[cls] = ex.submit(kotlinc, [support, os.path.join(HIDDEN, cls + ".kt")], cp_main,
                                          os.path.join(tmp, "hid-" + cls))
            for cls, f in jobs.items():
                ok, err = f.result()
                if ok:
                    compiled.add(cls)
                else:
                    notes[cls] = "hidden test does not compile against your API: " + err

        results = {}
        groups = [(out_hid, sorted(compiled))] if ok_hid else [(os.path.join(tmp, "hid-" + c_), [c_]) for c_ in sorted(compiled)]
        for out_dir, classes in groups:
            res_file = os.path.join(tmp, "results-" + os.path.basename(out_dir) + ".txt")
            rc, so, se = java([out_dir] + cp_main, ["hiddentests.HiddenRunner", res_file] +
                              ["hiddentests." + x for x in classes], tmp, 150)
            if os.path.exists(res_file):
                for line in open(res_file, encoding="utf-8", errors="replace"):
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) >= 2 and parts[1] not in results:
                        results[parts[1]] = (parts[0] == "PASS", parts[2] if len(parts) > 2 else "")
            if rc == 124:
                for x in classes:
                    notes.setdefault(x, "hidden test JVM timed out")

        for t, wt in WEIGHTS.items():
            cls = t.split(".")[0]
            if t in results:
                ok, why = results[t]
                c.add(t, ok, wt, why)
            else:
                c.add(t, False, wt, notes.get(cls, "no result"))
        return c.finish()
    finally:
        shutil.rmtree(os.path.dirname(w), ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
