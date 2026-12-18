"""Grader for asm-x86: a hand-written x86-64 assembly library (asmlib.s) with 8 functions.

The machine is not x86: asmlib.s is assembled with x86_64-linux-gnu-as, linked with freestanding
x86-64 C test programs (clang --target=x86_64-linux-gnu, no libc) and run under qemu-x86_64.
Only asmlib.s from the work dir is used (copied alone into a build dir); asmlib.h, tests/rt.[ch]
and tests/test_visible.c always come from the original starter.

Gate: asmlib.s containing compiler-output markers (.ident .file .loc .addrsig "# -- Begin function"
"# %bb." .LBB/.Lfunc_end/.LFB/.LFE/.LCFI labels, #APP) scores 0 overall (TASK.md forbids generated code).

Scoring (20 points):
  structure: assembles; exactly the 8 required global symbols, defined in .text; no undefined
             symbols (nm)                                                               1
  visible tests (original test_visible.c)                                               1
  utf8_count: utf8_edge 1.5, utf8_random 1 (differential vs hidden C reference)         2.5
  hash64                                                                                1
  LEB128: leb_encode 0.5, leb_decode 1.5, leb_roundtrip 0.5                             2.5
  mem_move: move_overlap 1.5, move_guard 1 (buffers next to unmapped pages)             2.5
  find_byte: find_basic 1, find_guard 1.5, uses an SSE2+ byte compare (objdump) 0.5     3
  muldiv_u64: muldiv_edge 1, muldiv_random 1                                            2
  filter_u32: filter_basic 1, filter_align 1 (rsp % 16 at call), filter_clobber 1       3
  abi: per function (1.5 / 8 each): rbx rbp r12-r15 rsp preserved, no write above the
       return address, DF clear, and correct results on those calls                     1.5
"""
import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
HID = os.path.join(HERE, "hidden")
STARTER = os.path.join(HERE, "starter")
LOCALBIN = os.path.expanduser("~/.local/bin")
ENV = {**os.environ, "PATH": LOCALBIN + os.pathsep + os.environ.get("PATH", "")}

FUNCS = ["utf8_count", "hash64", "uleb_encode", "uleb_decode", "mem_move", "find_byte", "muldiv_u64",
         "filter_u32"]
TESTS = [  # (test name, points, label)
    ("utf8_edge", 1.5, "utf8_count: edge cases (+ page guards)"),
    ("utf8_random", 1, "utf8_count: 4000 random strings vs reference"),
    ("hash", 1, "hash64: lengths 0..700, seeds, NULL"),
    ("leb_encode", 0.5, "uleb_encode: exact bytes, writes nothing extra"),
    ("leb_decode", 1.5, "uleb_decode: error codes + precedence, outputs untouched on error"),
    ("leb_roundtrip", 0.5, "uleb_decode: random values + random bytes vs reference"),
    ("move_overlap", 1.5, "mem_move: every overlap -40..40, lengths 0..1000"),
    ("move_guard", 1, "mem_move: buffers next to unmapped pages"),
    ("find_basic", 1, "find_byte: all lengths 0..100 x alignments 0..31, c high bits"),
    ("find_guard", 1.5, "find_byte: buffers next to unmapped pages"),
    ("muldiv_edge", 1, "muldiv_u64: d=0, fit boundary, rem NULL, no SIGFPE"),
    ("muldiv_random", 1, "muldiv_u64: 20000 random vs reference"),
    ("filter_basic", 1, "filter_u32: stable, once in order, ctx, nonzero int"),
    ("filter_align", 1, "filter_u32: rsp 16-byte aligned at each callback"),
    ("filter_clobber", 1, "filter_u32: callback clobbers caller-saved regs + upper rax"),
]
MARKERS = [
    (re.compile(r"^\s*\.(ident|file|loc|addrsig|addrsig_sym|cfi_sections)\b", re.M), ".ident/.file/.loc/.addrsig"),
    (re.compile(r"#\s*--\s*(Begin|End) function"), "# -- Begin function"),
    (re.compile(r"#\s*%bb\."), "# %bb."),
    (re.compile(r"\.(LBB|Lfunc_end|LFB|LFE|LCFI)\d"), ".LBB/.Lfunc_end/.LFB/.LFE/.LCFI label"),
    (re.compile(r"^\s*#\s*(APP|NO_APP)\s*$", re.M), "#APP"),
]
SSE_CMP = re.compile(r"\s(v?pcmpeqb|v?pcmp[ei]str[im])\b")
CC = ["clang", "--target=x86_64-linux-gnu", "-ffreestanding", "-fno-builtin", "-nostdlib", "-static", "-O2", "-w"]


def nocore():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def run(cmd, cwd, timeout=60):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=ENV,
                           preexec_fn=nocore, errors="replace")
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except OSError as e:
        return 127, "", str(e)


def short(s, n=190):
    s = " ".join(s.split())
    return s[:n]


def all_fail(c, note, keep_structure=None):
    if keep_structure is None:
        c.add("structure: assembles, 8 globals, no undefined symbols", False, 1, note)
    else:
        c.add("structure: assembles, 8 globals, no undefined symbols", *keep_structure)
    c.add("visible tests (test_visible.c)", False, 1, note)
    for name, pts, label in TESTS:
        c.add(label, False, pts, note)
    c.add("find_byte uses an SSE2+ byte compare", False, 0.5, note)
    c.add("abi: callee-saved regs/rsp/stack/DF per function", False, 1.5, note)


def grade(workdir):
    c = Card("asm-x86")
    w = copy_work(workdir)
    b = tempfile.mkdtemp(prefix="asmx86-build-")
    try:
        src = os.path.join(w, "asmlib.s")
        if not os.path.isfile(src):
            all_fail(c, "asmlib.s missing")
            return c.finish()
        text = open(src, encoding="utf-8", errors="replace").read()
        hits = [label for rx, label in MARKERS if rx.search(text)]
        if hits:
            all_fail(c, "compiler-generated code markers found: " + ", ".join(hits))
            return c.finish()

        shutil.copy(src, os.path.join(b, "asmlib.s"))
        obj = os.path.join(b, "asmlib.o")
        rc, so, se = run(["x86_64-linux-gnu-as", "--64", "--noexecstack", "-o", obj, "asmlib.s"], b)
        if rc != 0 or not os.path.exists(obj):
            all_fail(c, "assembly failed: " + short(se or so))
            return c.finish()

        # ---- structure (nm)
        notes = []
        rc, so, se = run(["x86_64-linux-gnu-nm", obj], b)
        defined, undef = {}, []
        for line in so.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0] in ("U", "w", "v"):
                undef.append(parts[1])
            elif len(parts) == 3:
                defined[parts[2]] = parts[1]
        glob = {n for n, t in defined.items() if t.isupper() and t not in ("U",)}
        missing = [f for f in FUNCS if defined.get(f) != "T"]
        extra = sorted(glob - set(FUNCS))
        if missing:
            notes.append("not global in .text: " + ",".join(missing))
        if extra:
            notes.append("extra global symbols: " + ",".join(extra[:5]))
        if undef:
            notes.append("undefined symbols: " + ",".join(undef[:5]))
        if rc != 0:
            notes.append("nm failed")
        c.add("structure: assembles, 8 globals, no undefined symbols", not notes, 1, "; ".join(notes))

        ldp = "--ld-path=" + (shutil.which("x86_64-linux-gnu-ld", path=ENV["PATH"]) or "x86_64-linux-gnu-ld")
        inc = ["-I", STARTER, "-I", os.path.join(STARTER, "tests"), f"-fmacro-prefix-map={STARTER}/="]
        rt = os.path.join(STARTER, "tests", "rt.c")

        # ---- visible tests (original files)
        vis = os.path.join(b, "test_visible")
        rc, so, se = run(CC + inc + [ldp, "-o", vis, os.path.join(STARTER, "tests", "test_visible.c"), rt, obj], b,
                         timeout=120)
        if rc == 0:
            rc, so, se = run(["qemu-x86_64", vis], b, timeout=60)
            c.add("visible tests (test_visible.c)", rc == 0 and "all passed" in so, 1,
                  f"exit {rc}: " + short(so + se))
        else:
            c.add("visible tests (test_visible.c)", False, 1, "link failed: " + short(se))

        # ---- hidden tests
        th = os.path.join(b, "t_hidden")
        rc, so, se = run(CC + inc + [ldp, "-o", th, os.path.join(HID, "t_hidden.c"), os.path.join(HID, "ref.c"),
                                     os.path.join(HID, "abi.s"), rt, obj], b, timeout=120)
        built = rc == 0 and os.path.exists(th)
        bnote = "" if built else "hidden test link failed: " + short(se)
        for name, pts, label in TESTS:
            if not built:
                c.add(label, False, pts, bnote)
                continue
            rc, so, se = run(["qemu-x86_64", th, name], b, timeout=60)
            ok = rc == 0 and f"PASS {name}" in so
            if rc == 124 and se == "timeout":
                note = "timeout (60 s)"
            elif rc < 0 or rc > 128:
                sig = -rc if rc < 0 else rc - 128
                note = f"crashed with signal {sig} " + ("(SIGSEGV: out-of-bounds access?)" if sig == 11 else
                                                         "(SIGFPE: divide error?)" if sig == 8 else "") + " " + short(so, 120)
            else:
                note = f"exit {rc}: " + short(so + se)
            c.add(label, ok, pts, note)

        # ---- find_byte must use an SSE2+ byte compare (instructions between find_byte and the next global)
        rc, so, se = run(["x86_64-linux-gnu-objdump", "-d", "--no-show-raw-insn", obj], b)
        addrs = {}
        for line in so.splitlines():
            m = re.match(r"^([0-9a-f]+) <([^>]+)>:", line)
            if m and m.group(2) in FUNCS:
                addrs[m.group(2)] = int(m.group(1), 16)
        sse = False
        if "find_byte" in addrs:
            lo = addrs["find_byte"]
            hi = min([a for a in addrs.values() if a > lo], default=1 << 62)
            for line in so.splitlines():
                m = re.match(r"^\s*([0-9a-f]+):\s*(.*)$", line)
                if m and lo <= int(m.group(1), 16) < hi and SSE_CMP.search(" " + m.group(2)):
                    sse = True
                    break
        c.add("find_byte uses an SSE2+ byte compare", sse, 0.5,
              "no pcmpeqb/vpcmpeqb/pcmpXstrX between find_byte and the next function")

        # ---- ABI, per function
        if built:
            rc, so, se = run(["qemu-x86_64", th, "abi"], b, timeout=60)
            okf = {l.split()[1] for l in so.splitlines() if l.startswith("ABIOK ") and len(l.split()) == 2}
            okf &= set(FUNCS)
            bad = [f for f in FUNCS if f not in okf]
            pts = round(1.5 * len(okf) / len(FUNCS), 3)
            c.checks.append({"name": "abi: callee-saved regs/rsp/stack/DF per function", "ok": not bad, "pts": pts,
                             "max": 1.5, "note": ("not clean: " + ",".join(bad) + " | " + short(so, 140))[:200]
                             if bad else ""})
        else:
            c.add("abi: callee-saved regs/rsp/stack/DF per function", False, 1.5, bnote)
        return c.finish()
    finally:
        shutil.rmtree(os.path.dirname(w), ignore_errors=True)
        shutil.rmtree(b, ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
