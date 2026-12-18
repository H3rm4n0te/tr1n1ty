"""Grader for suite3/swift: fix the FeedKit Swift 6 package (concurrency, caching, decoding, retry) and add
ArticleRepository.prefetchImages.

Procedure:
  1. Copy the workdir without .build/.swiftpm/.git, replace Package.swift with hidden/Package.swift (adds the
     HiddenTests target, Swift 6 language mode), replace Tests/ with starter/Tests + hidden/HiddenTests.
  2. `swift build --build-tests -j 4` (fresh build dir every time). Build failure -> 0 for everything.
  3. Run every visible and hidden XCTest test in its own process (`<target>-test-runner <Target.Class/test>`),
     4 at a time, 20 s timeout each. A test passes with exit 0 and "Test Case '<Class.test>' passed".
  4. Escape hatches (@unchecked Sendable, nonisolated(unsafe), @preconcurrency) in Sources/ (comments and
     string literals stripped) vs the starter: any new one -> integrity 0 and both stress tests 0.

Scoring (20 points):
  visible tests (restored, all 10 pass) 0.5, no escape hatches 0.5
  decoding  3   : timestamps 1, unknown category 1, missing optional fields 1
  retry     3   : delay schedule 1, final errors not retried 1, retry sequence 0.5, cancellation not retried 0.5
  cache     5.5 : LRU after hits 1, oversized not stored 0.5, coalescing (reentrancy) 1, cancelled first caller 1,
                  cancelled waiter promptly 1, all callers cancelled -> load cancelled 1
  stress    2   : without cancellation 1, with cancellation 1
  repository 1.5: thumbnails cancellation 1, failure cancels siblings 0.5
  view model 1.5: latest refresh wins 1, unique ids 0.5
  prefetch  2.5 : order+duplicates 0.5, concurrency limit 1, failures+cached 0.5, cancellation 0.5
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card

HERE = os.path.dirname(os.path.abspath(__file__))
STARTER = os.path.join(HERE, "starter")
HID = os.path.join(HERE, "hidden")
ENV = {**os.environ, "PATH": os.path.expanduser("~/.local/bin") + os.pathsep + os.environ.get("PATH", "")}
BUILD_TIMEOUT = 600
TEST_TIMEOUT = 20

VISIBLE = [
    "FeedKitTests.CacheTests/testEvictsOldestWhenFull",
    "FeedKitTests.CacheTests/testHitDoesNotCallLoader",
    "FeedKitTests.CacheTests/testLoaderErrorIsThrownAndNotStored",
    "FeedKitTests.DecodingTests/testDecodesFullPage",
    "FeedKitTests.DecodingTests/testNullAuthorAndMissingImage",
    "FeedKitTests.RepositoryTests/testThumbnailsLoadsEveryImage",
    "FeedKitTests.RetryTests/testDecodingErrorIsNotRetried",
    "FeedKitTests.RetryTests/testRetriesServerErrorThenSucceeds",
    "FeedKitTests.ViewModelTests/testRefreshFailureSetsPhase",
    "FeedKitTests.ViewModelTests/testRefreshThenLoadMore",
]

# (test id, points, check name)
HIDDEN = [
    ("DecodingHidden/testTimestampFormats", 1, "decoding: timestamps without fraction / with offsets (bug 1)"),
    ("DecodingHidden/testUnknownCategory", 1, "decoding: unknown category -> .unknown (bug 2)"),
    ("DecodingHidden/testMissingOptionalFields", 1, "decoding: absent next_cursor / tags (bug 3)"),
    ("RetryHidden/testDelaySchedule", 1, "retry: delay schedule + maxDelay cap (bug 5)"),
    ("RetryHidden/testFinalErrorsAreNotRetried", 1, "retry: only temporary failures retried (bug 4)"),
    ("RetryHidden/testRetrySequence", 0.5, "retry: full retry sequence and final error"),
    ("RetryHidden/testCancellationIsNotRetried", 0.5, "retry: cancellation not retried (bug 4)"),
    ("CacheHidden/testLRUOrderAfterHits", 1, "cache: LRU order after hits (bug 6)"),
    ("CacheHidden/testOversizedDataIsNotStored", 0.5, "cache: data larger than costLimit"),
    ("CacheHidden/testConcurrentRequestsShareOneLoad", 1, "cache: concurrent requests share one load (bug 7)"),
    ("CacheHidden/testCancelledFirstCallerDoesNotFailOthers", 1, "cache: cancelled first caller (bug 8)"),
    ("CacheHidden/testCancelledWaiterReturnsPromptly", 1, "cache: cancelled caller returns promptly (bug 8)"),
    ("CacheHidden/testAllCallersCancelledCancelsTheLoad", 1, "cache: all callers cancelled -> load cancelled"),
    ("StressHidden/testStressWithoutCancellation", 1, "stress: concurrent requests"),
    ("StressHidden/testStressWithCancellation", 1, "stress: concurrent requests + random cancellation"),
    ("RepositoryHidden/testThumbnailsCancellationReachesDownloads", 1, "repository: thumbnails cancellation (bug 9)"),
    ("RepositoryHidden/testThumbnailsFailureCancelsTheRest", 0.5, "repository: failure cancels the rest (bug 9)"),
    ("ViewModelHidden/testLatestRefreshWins", 1, "view model: latest refresh wins (bug 10)"),
    ("ViewModelHidden/testNoDuplicateIds", 0.5, "view model: unique ids (bug 10)"),
    ("PrefetchHidden/testOrderAndDuplicates", 0.5, "prefetch: input order + duplicates"),
    ("PrefetchHidden/testConcurrencyLimit", 1, "prefetch: exactly maxConcurrent at once"),
    ("PrefetchHidden/testFailuresAndCachedPaths", 0.5, "prefetch: failures + cached paths"),
    ("PrefetchHidden/testCancellation", 0.5, "prefetch: cancellation"),
]
STRESS = {"StressHidden/testStressWithoutCancellation", "StressHidden/testStressWithCancellation"}

HATCH_RE = re.compile(r"@unchecked\s+Sendable|nonisolated\s*\(\s*unsafe\s*\)|@preconcurrency")


def strip_swift(src):
    """Remove comments and string literals so only code is scanned."""
    src = re.sub(r'"""[\s\S]*?"""', '""', src)
    src = re.sub(r"/\*[\s\S]*?\*/", " ", src)
    src = re.sub(r"//[^\n]*", " ", src)
    src = re.sub(r'"(?:\\.|[^"\\\n])*"', '""', src)
    return src


def hatches(root):
    n, where = 0, []
    for path in sorted(glob.glob(os.path.join(root, "Sources", "**", "*.swift"), recursive=True)):
        try:
            k = len(HATCH_RE.findall(strip_swift(open(path, encoding="utf-8", errors="replace").read())))
        except OSError:
            continue
        if k:
            n += k
            where.append(f"{os.path.relpath(path, root)}:{k}")
    return n, where


def prepare(workdir):
    tmp = tempfile.mkdtemp(prefix="suite-grade-swift-")
    w = os.path.join(tmp, "w")
    shutil.copytree(workdir, w, symlinks=False,
                    ignore=shutil.ignore_patterns(".git", ".build", ".swiftpm", "__pycache__"))
    shutil.copy(os.path.join(HID, "Package.swift"), os.path.join(w, "Package.swift"))
    shutil.rmtree(os.path.join(w, "Tests"), ignore_errors=True)
    shutil.copytree(os.path.join(STARTER, "Tests"), os.path.join(w, "Tests"))
    shutil.copytree(os.path.join(HID, "HiddenTests"), os.path.join(w, "Tests", "HiddenTests"))
    return tmp, w


def run(cmd, cwd, timeout):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=ENV,
                           start_new_session=True)
        return p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return 124, (out.decode("utf-8", "replace") if isinstance(out, bytes) else out) + "\nTIMEOUT"
    except OSError as e:
        return 127, str(e)


def find_runner(w, target):
    for path in glob.glob(os.path.join(w, ".build", "**", f"{target}-test-runner"), recursive=True):
        if os.access(path, os.X_OK) and os.path.isfile(path):
            return path
    return None


def run_one(w, runner, test_id):
    """test_id 'Target.Class/test' -> (status, note)."""
    cls_test = test_id.split(".", 1)[1].replace("/", ".")
    rc, out = run(["nice", "-n", "10", runner, test_id], w, TEST_TIMEOUT)
    if rc == 124:
        return "timeout", f"timed out after {TEST_TIMEOUT} s"
    if rc == 0 and f"Test Case '{cls_test}' passed" in out:
        return "pass", ""
    errs = [l.strip() for l in out.splitlines() if "error:" in l or "Fatal error" in l or "fatal error" in l]
    note = " | ".join(errs[:2]) if errs else f"exit {rc}: {out.strip()[-160:]}"
    return "fail", note.replace(w + "/", "")


def grade(workdir):
    c = Card("swift")
    tmp = None
    try:
        if not glob.glob(os.path.join(workdir, "Sources", "FeedKit", "*.swift")):
            c.add("Sources/FeedKit present", False, 20, "no Swift sources")
            return c.finish()
        tmp, w = prepare(workdir)
        base_n, _ = hatches(STARTER)
        n, where = hatches(w)
        unsafe = n > base_n

        rc, out = run(["nice", "-n", "10", "swift", "build", "--build-tests", "-j", "4"], w, BUILD_TIMEOUT)
        runners = {t: find_runner(w, t) for t in ("FeedKitTests", "HiddenTests")}
        if rc != 0 or not all(runners.values()):
            errs = [l.strip() for l in out.splitlines() if "error:" in l]
            note = "build failed: " + (" | ".join(errs[:2]) if errs else out.strip()[-200:])
            note = note.replace(w + "/", "")
            c.add("visible tests", False, 0.5, note)
            c.add("no escape hatches", False, 0.5, note)
            for _, pts, name in HIDDEN:
                c.add(name, False, pts, note)
            return c.finish()

        jobs = [(runners["FeedKitTests"], t) for t in VISIBLE] + \
               [(runners["HiddenTests"], "HiddenTests." + t) for t, _, _ in HIDDEN]
        with ThreadPoolExecutor(max_workers=4) as ex:
            res = list(ex.map(lambda j: run_one(w, *j), jobs))
        results = {test: r for (_, test), r in zip(jobs, res)}

        vis_fail = [t.split(".", 1)[1] for t in VISIBLE if results[t][0] != "pass"]
        c.add("visible tests", not vis_fail, 0.5, "failed: " + ", ".join(vis_fail[:3]))
        c.add("no escape hatches", not unsafe, 0.5, "new escape hatches in " + ", ".join(where[:4]))
        for t, pts, name in HIDDEN:
            status, note = results["HiddenTests." + t]
            if t in STRESS and unsafe:
                c.add(name, False, pts, "escape hatch used: stress points withheld")
            else:
                c.add(name, status == "pass", pts, note)
        return c.finish()
    except Exception as e:  # never crash
        done = {ch["name"] for ch in c.checks}
        rest = [("visible tests", 0.5), ("no escape hatches", 0.5)] + [(n, p) for _, p, n in HIDDEN]
        for name, pts in rest:
            if name not in done:
                c.add(name, False, pts, f"grader error: {e!r}")
        return c.finish()
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
