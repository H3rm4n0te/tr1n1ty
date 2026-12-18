"""Grader for asm-arm64: nine functions hand-written in AArch64 assembly (funcs.S), called from C.

Only funcs.S is taken from the agent's work: it is assembled on its own (gcc -c -Wa,--fatal-warnings),
checked against the hand-written-assembly rules (hidden/checkasm.py = starter/tools/checkasm.py), and
linked with -Wl,--no-undefined against hidden C tests (hidden/t_hidden.c), a C reference used for
differential tests (hidden/ref.c), an ABI-checking trampoline (hidden/chk.S) and weak abort() stubs for
missing functions (hidden/stubs.c). Every library call goes through the trampoline, which fails the test
if x19-x29, d8-d15 or sp are not preserved. Inputs sit right before an unmapped page (over-reads crash).

Rule violation (#include/.incbin/.inst/compiler-generated markers, CRC32/PMULL instructions) -> 0/20.

Scoring (20 points):
  funcs.S assembles, defines all 9 global functions, no undefined symbols, follows the rules   1
  visible tests (original tests/test_visible.c, grader's own build)                            0.5
  strlen 1 | parse_basic 1, parse_edge 1.5 | fmt 1.5 | b64enc 1.5 | b64dec_valid 1, b64dec_invalid 1.5
  crc 2 | sort_basic 1.5, sort_hard 1.5 (7 x 1M elements, 256 KiB thread stack) | mulmod 2
  fold_basic 1, fold_hostile 1.5 (callback clobbers all caller-saved registers; re-entrant)     18.5
"""
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work, run

HERE = os.path.dirname(os.path.abspath(__file__))
HID = os.path.join(HERE, "hidden")
STARTER = os.path.join(HERE, "starter")
sys.path.insert(0, HID)
import checkasm  # noqa: E402

TESTS = [("strlen", "strlen: lengths 0-300 at all alignments, guard page", 1, 20),
         ("parse_basic", "parse_i64: basic values + suffixes", 1, 20),
         ("parse_edge", "parse_i64: overflow, INT64_MIN, leading zeros, invalid input, endp", 1.5, 20),
         ("fmt", "fmt_i64: all magnitudes, INT64_MIN, writes exactly len+1 bytes", 1.5, 20),
         ("b64enc", "b64_encode: RFC 4648 vectors, lengths 0-200, 1 MiB, exact output size", 1.5, 20),
         ("b64dec_valid", "b64_decode: valid input round trips", 1, 20),
         ("b64dec_invalid", "b64_decode: rejects invalid/non-canonical input, bounded writes", 1.5, 20),
         ("crc", "crc32: known vectors, chaining, any initial crc, random lengths, 4 MiB", 2, 20),
         ("sort_basic", "sort_i64: small arrays, extremes, duplicates, n=0/1", 1.5, 20),
         ("sort_hard", "sort_i64: 7 adversarial 1M-element arrays, 256 KiB stack, 30 s", 1.5, 30),
         ("mulmod", "mulmod_u64: edge values + 200k random vs 128-bit reference", 2, 20),
         ("fold_basic", "fold: order, count, n=0, result, input unchanged", 1, 20),
         ("fold_hostile", "fold: callback clobbers caller-saved regs, sp alignment, re-entrancy", 1.5, 20)]


def short(s, n=190):
    s = " ".join(str(s).split())
    return s[-n:] if len(s) > n else s


def grade(workdir):
    c = Card("asm-arm64")
    w = copy_work(workdir)
    try:
        src = os.path.join(w, "funcs.S")
        bdir = os.path.join(w, ".grade")
        os.makedirs(bdir, exist_ok=True)
        if not os.path.exists(src):
            c.add("funcs.S exists", False, 20, "missing")
            return c.finish()
        try:
            probs, fatal = checkasm.check(src)
        except Exception as e:  # never crash
            probs, fatal = [f"checker error: {e!r}"], []
        if fatal:
            c.add("hand-written assembly rules (violation = 0 points)", False, 20, "; ".join(fatal))
            return c.finish()
        c.add("funcs.S assembles, 9 global functions, no undefined symbols", not probs, 1, "; ".join(probs))

        shutil.copy(os.path.join(STARTER, "asmlib.h"), os.path.join(bdir, "asmlib.h"))
        obj = os.path.join(bdir, "funcs.o")
        rc, so, se = run(["gcc", "-c", "-Wa,--fatal-warnings", "-o", obj, src], cwd=bdir, timeout=60)
        if rc != 0:
            note = "funcs.S does not assemble: " + short(se)
            c.add("visible tests", False, 0.5, note)
            for _, desc, pts, _ in TESTS:
                c.add(desc, False, pts, note)
            return c.finish()

        # visible tests: original file, grader's own build
        vis = os.path.join(bdir, "test_visible")
        os.makedirs(os.path.join(bdir, "tests"), exist_ok=True)
        shutil.copy(os.path.join(STARTER, "tests", "test_visible.c"), os.path.join(bdir, "tests", "test_visible.c"))
        rc, so, se = run(["gcc", "-std=c11", "-O1", "-I", bdir, "-o", vis, "tests/test_visible.c",
                          obj, "-Wl,--no-undefined"], cwd=bdir, timeout=60)
        if rc == 0:
            rc, so, se = run([vis], cwd=bdir, timeout=20, errors="replace")
            c.add("visible tests (tests/test_visible.c)", rc == 0, 0.5, " ".join((so + se).split())[:190] if rc else "")
        else:
            c.add("visible tests (tests/test_visible.c)", False, 0.5, "link failed: " + short(se))

        th = os.path.join(bdir, "t_hidden")
        rc, so, se = run(["gcc", "-std=gnu11", "-O1", "-pthread", "-I", bdir, "-o", th,
                          os.path.join(HID, "t_hidden.c"), os.path.join(HID, "ref.c"), os.path.join(HID, "chk.S"),
                          os.path.join(HID, "stubs.c"), obj, "-Wl,--no-undefined"], cwd=bdir, timeout=120)
        if rc != 0:
            note = "hidden tests do not link: " + short(se)
            for _, desc, pts, _ in TESTS:
                c.add(desc, False, pts, note)
            return c.finish()

        def one(t):
            name, _, _, secs = t
            rc, so, se = run(["nice", "-n", "5", th, name, str(secs)], cwd=bdir, timeout=secs + 15, errors="replace")
            if rc == 0 and f"PASS {name}" in so:
                return True, ""
            if rc == 124 and se == "timeout":
                return False, "timeout"
            lines = [l for l in so.splitlines() if l.startswith("FAIL")]
            if lines:
                return False, lines[0]
            if rc < 0:
                return False, f"killed by signal {-rc} (stack overflow or abort: missing function?)"
            return False, f"exit {rc}: " + short(so + se)

        with ThreadPoolExecutor(max_workers=3) as ex:
            results = list(ex.map(one, TESTS))
        for (name, desc, pts, _), (ok, note) in zip(TESTS, results):
            c.add(desc, ok, pts, note)
        return c.finish()
    finally:
        shutil.rmtree(os.path.dirname(w), ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
