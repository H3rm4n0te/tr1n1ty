#!/usr/bin/env python3
"""checkasm.py funcs.S - check the hand-written-assembly rules from TASK.md.

The hidden grader runs exactly these checks. Exit status 0 = all rules satisfied."""
import os
import re
import shutil
import subprocess
import sys
import tempfile

REQUIRED = ["al_strlen", "al_parse_i64", "al_fmt_i64", "al_b64_encode", "al_b64_decode",
            "al_crc32", "al_sort_i64", "al_mulmod_u64", "al_fold"]
# directives / labels that only appear in compiler-generated assembly, and file inclusion
FORBIDDEN_TEXT = [
    (r"\.ident\b", ".ident"), (r"\.file\b", ".file"), (r"\.loc\b", ".loc"), (r"\.cfi_\w+", ".cfi_* directives"),
    (r"\.incbin\b", ".incbin"), (r"\.include\b", ".include"), (r"\.inst\b", ".inst"), (r"\.addrsig\w*", ".addrsig"),
    (r"\.debug_\w+", "debug sections"), (r"\.uleb128\b", ".uleb128"), (r"\.sleb128\b", ".sleb128"),
    (r"\.L(FB|FE|VL|BB|BE|FSB|VUS)\d+", "GCC-generated labels (.LFB0, .LFE0, .LVL1, ...)"),
    (r"\.Lfunc_(begin|end)\d+", "clang-generated labels (.Lfunc_end0, ...)"),
]
FORBIDDEN_INSN = re.compile(r"^\s*[0-9a-f]+:\s+[0-9a-f]{8}\s+(crc32\w*|pmull2?)\b", re.M)


def check(path):
    """Return (problems, fatal) - fatal problems are rule violations, the rest are build problems."""
    probs, fatal = [], []
    try:
        raw = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return ["funcs.S not found"], []
    if re.search(r"^\s*#\s*include\b", raw, re.M):
        fatal.append("#include is not allowed")
    p = subprocess.run(["gcc", "-E", "-P", "-x", "assembler-with-cpp", path], capture_output=True, text=True, errors="replace",
                       timeout=60)
    text = p.stdout if p.returncode == 0 else raw
    for rx, what in FORBIDDEN_TEXT:
        m = re.search(rx, text)
        if m:
            fatal.append(f"forbidden: {what} ({m.group(0)!r})")
    tmp = tempfile.mkdtemp(prefix="checkasm-")
    try:
        obj = os.path.join(tmp, "funcs.o")
        p = subprocess.run(["gcc", "-c", "-Wa,--fatal-warnings", "-o", obj, path], capture_output=True, text=True, errors="replace",
                           timeout=60)
        if p.returncode != 0:
            probs.append("does not assemble: " + " ".join(p.stderr.split())[:300])
            return probs, fatal
        nm = subprocess.run(["nm", obj], capture_output=True, text=True, errors="replace", timeout=60).stdout
        defined = {l.split()[2] for l in nm.splitlines() if len(l.split()) == 3 and l.split()[1] == "T"}
        missing = [s for s in REQUIRED if s not in defined]
        if missing:
            probs.append("not defined as global functions in .text: " + ", ".join(missing))
        und = [l.split()[-1] for l in subprocess.run(["nm", "-u", obj], capture_output=True, text=True, errors="replace",
                                                       timeout=60).stdout.splitlines() if l.strip()]
        if und:
            fatal.append("undefined symbols (calls to other code are not allowed): " + ", ".join(sorted(set(und))))
        dis = subprocess.run(["objdump", "-d", obj], capture_output=True, text=True, errors="replace", timeout=60).stdout
        m = FORBIDDEN_INSN.search(dis)
        if m:
            fatal.append(f"forbidden instruction: {m.group(1)}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return probs, fatal


if __name__ == "__main__":
    probs, fatal = check(sys.argv[1] if len(sys.argv) > 1 else "funcs.S")
    for f in fatal:
        print("RULE VIOLATION:", f)
    for f in probs:
        print("PROBLEM:", f)
    if not probs and not fatal:
        print("checkasm: OK")
    sys.exit(1 if probs or fatal else 0)
