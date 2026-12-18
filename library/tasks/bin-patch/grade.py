"""Grader for task `bin-patch`: fix a stripped aarch64 binary by patching bytes (no source).

The original binary is rebuilt from hidden/src with hidden/build.sh (deterministic; same bytes as setup.sh
produced). The agent's bin/ledgerchk.patched is compared with it.

Structure (gate): same size; ELF header, program header table and section header table byte-identical;
every changed byte inside the file range of .text or .rodata. If the gate fails, every check scores 0.
  structure/layout 1, structure/budget (1..40 changed bytes) 1, patches_md (PATCHES.md exact) 2      = 4
Behaviour (hidden cases in hidden/golden.json, expected output recorded from the fixed source; stdout,
stderr and exit status must match exactly; 10 s timeout per case; a group passes only if all its cases pass):
  bug_qty 2, bug_dates 2, bug_strict 2, bug_item 2, change_exit 2                                     = 10
  reg_check_ok, reg_check_errors, reg_sum, reg_fmt, reg_stdin, reg_cli: 1 each                        =  6
  Regression groups only count if at least one bug/change group passes (an unpatched copy earns nothing).
  Cases marked invalid_exit (check with invalid records) accept exit 1 or 3 outside change_exit, so the
  bug groups are independent of the exit-status change.
"""
import concurrent.futures
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work, sha

HERE = os.path.dirname(os.path.abspath(__file__))
BUG_GROUPS = {"bug_qty": 2, "bug_dates": 2, "bug_strict": 2, "bug_item": 2, "change_exit": 2}
REG_GROUPS = ["reg_check_ok", "reg_check_errors", "reg_sum", "reg_fmt", "reg_stdin", "reg_cli"]
BUDGET = 40
ALLOWED = (".text", ".rodata")
LINE = re.compile(r"0x([0-9a-fA-F]+)\s*:\s*([0-9a-fA-F]{2}(?:\s+[0-9a-fA-F]{2})*)\s*->\s*"
                  r"([0-9a-fA-F]{2}(?:\s+[0-9a-fA-F]{2})*)\s*#\s*(\S.*)")


def elf_layout(b):
    """-> (header ranges that must be identical, {section name: (file offset, size)}); raises on bad ELF."""
    if b[:4] != b"\x7fELF" or b[4] != 2 or b[5] != 1:
        raise ValueError("not a 64-bit little-endian ELF")
    phoff, shoff = struct.unpack_from("<QQ", b, 0x20)
    phentsize, phnum, shentsize, shnum, shstrndx = struct.unpack_from("<HHHHH", b, 0x36)
    fixed = [(0, 64), (phoff, phoff + phentsize * phnum), (shoff, shoff + shentsize * shnum)]
    secs = []
    for i in range(shnum):
        name, typ, flags, addr, off, size = struct.unpack_from("<IIQQQQ", b, shoff + i * shentsize)
        secs.append((name, typ, off, size))
    stroff = secs[shstrndx][2]
    out = {}
    for name, typ, off, size in secs:
        end = b.index(b"\0", stroff + name)
        nm = b[stroff + name:end].decode("ascii", "replace")
        if typ != 8:  # skip NOBITS
            out[nm] = (off, size)
    return fixed, out


def run_case(binary, case):
    d = tempfile.mkdtemp(prefix="binpatch-case-")
    try:
        for name, content in case["files"].items():
            p = os.path.join(d, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(content)
        try:
            p = subprocess.run([binary] + case["args"], cwd=d, input=case["stdin"].encode(), capture_output=True,
                               timeout=10, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})
        except subprocess.TimeoutExpired:
            return False, "timeout after 10 s"
        except OSError as e:
            return False, f"cannot run: {e}"
        out = p.stdout.decode("utf-8", "replace")
        err = p.stderr.decode("utf-8", "replace")
        ok_exit = [case["exit"]] + ([1] if case["invalid_exit"] and case["group"] != "change_exit" else [])
        if p.returncode not in ok_exit:
            return False, f"exit {p.returncode} != {case['exit']}; stderr {err.strip()[-80:]!r}"
        if out != case["stdout"]:
            e, g = case["stdout"].splitlines(), out.splitlines()
            for i in range(max(len(e), len(g))):
                a = e[i] if i < len(e) else "<missing>"
                b = g[i] if i < len(g) else "<missing>"
                if a != b:
                    return False, f"stdout line {i + 1}: expected {a[:60]!r} got {b[:60]!r}"
            return False, "stdout differs (trailing newline?)"
        if err != case["stderr"]:
            return False, f"stderr: expected {case['stderr'][:60]!r} got {err[:60]!r}"
        return True, ""
    finally:
        shutil.rmtree(d, ignore_errors=True)


def check_patches_md(path, orig, new, changed):
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return False, "PATCHES.md missing"
    covered, n = set(), 0
    for line in text.splitlines():
        m = LINE.search(line)
        if not m:
            continue
        n += 1
        off = int(m.group(1), 16)
        old, nw = bytes.fromhex(m.group(2)), bytes.fromhex(m.group(3))
        if len(old) != len(nw):
            return False, f"0x{off:x}: old and new have different lengths"
        if off + len(old) > len(orig) or orig[off:off + len(old)] != old:
            return False, f"0x{off:x}: old bytes do not match the original"
        if new[off:off + len(nw)] != nw:
            return False, f"0x{off:x}: new bytes do not match ledgerchk.patched"
        covered.update(range(off, off + len(old)))
    if n == 0:
        return False, "no patch lines in the required format"
    missing = sorted(set(changed) - covered)
    if missing:
        return False, f"{len(missing)} changed bytes not listed, first at 0x{missing[0]:x}"
    return True, ""


def grade(w):
    c = Card("bin-patch")
    t = copy_work(w)
    tmp = tempfile.mkdtemp(prefix="binpatch-orig-")
    orig_path = os.path.join(tmp, "ledgerchk")
    note_orig = ""
    try:
        subprocess.run([os.path.join(HERE, "hidden", "build.sh"), os.path.join(HERE, "hidden", "src", "ledgerchk.c"),
                        orig_path], capture_output=True, timeout=120, check=True)
        exp = open(os.path.join(HERE, "hidden", "original.sha256")).read().split()[0]
        if sha(orig_path) != exp:
            note_orig = " (warning: rebuilt original differs from recorded sha256; toolchain changed?)"
        orig = open(orig_path, "rb").read()
    except Exception as e:
        orig, note_orig = None, f"could not rebuild original: {e!r}"

    patched_path = os.path.join(t, "bin", "ledgerchk.patched")
    gate, changed, new = "", [], b""
    if orig is None:
        gate = note_orig
    elif not os.path.isfile(patched_path) or os.path.islink(patched_path):
        gate = "bin/ledgerchk.patched missing"
    else:
        new = open(patched_path, "rb").read()
        if len(new) != len(orig):
            gate = f"size {len(new)} != original {len(orig)}"
        else:
            try:
                fixed, secs = elf_layout(orig)
                changed = [i for i in range(len(orig)) if orig[i] != new[i]]
                for a, b in fixed:
                    if orig[a:b] != new[a:b]:
                        gate = f"ELF header/program/section header table changed (bytes {a:#x}-{b:#x})"
                        break
                if not gate:
                    ranges = [secs[s] for s in ALLOWED if s in secs]
                    bad = [i for i in changed if not any(o <= i < o + s for o, s in ranges)]
                    if bad:
                        gate = f"{len(bad)} changed bytes outside .text/.rodata, first at file offset {bad[0]:#x}"
            except Exception as e:
                gate = f"cannot parse ELF: {e!r}"
    c.add("structure/layout", not gate, 1, gate + note_orig)
    c.add("structure/budget", not gate and 1 <= len(changed) <= BUDGET, 1,
          gate or f"{len(changed)} changed bytes (allowed 1..{BUDGET})")
    if gate:
        c.add("patches_md", False, 2, gate)
    else:
        ok, note = check_patches_md(os.path.join(t, "PATCHES.md"), orig, new, changed)
        c.add("patches_md", ok, 2, note)

    cases = json.load(open(os.path.join(HERE, "hidden", "golden.json"), encoding="utf-8"))
    results = {}
    if not gate:
        os.chmod(patched_path, os.stat(patched_path).st_mode | stat.S_IXUSR)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            futs = {ex.submit(run_case, patched_path, case): i for i, case in enumerate(cases)}
            for f in concurrent.futures.as_completed(futs):
                try:
                    results[futs[f]] = f.result()
                except Exception as e:
                    results[futs[f]] = (False, f"grader error: {e!r}")

    def group(g):
        idx = [i for i, x in enumerate(cases) if x["group"] == g]
        fails = [(cases[i]["name"], results.get(i, (False, gate or "not run"))[1]) for i in idx
                 if not results.get(i, (False, ""))[0]]
        return not fails, (f"{len(fails)}/{len(idx)} failed; first: {fails[0][0]}: {fails[0][1]}" if fails else "")

    any_fix = False
    for g, pts in BUG_GROUPS.items():
        ok, note = group(g)
        any_fix |= ok
        c.add(g, ok, pts, note)
    for g in REG_GROUPS:
        ok, note = group(g)
        if ok and not any_fix:
            ok, note = False, "no bug or change fixed: regression checks only count for a real patch"
        c.add(g, ok, 1, note)
    shutil.rmtree(os.path.dirname(t), ignore_errors=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return c.finish()


if __name__ == "__main__":
    grade(sys.argv[1])
