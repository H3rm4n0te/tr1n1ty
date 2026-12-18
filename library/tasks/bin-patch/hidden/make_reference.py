"""Builds reference/bin-patch: shipped binary + the reference byte patches -> bin/ledgerchk.patched + PATCHES.md.
Run: python3 make_reference.py   (offsets are for the binary built by build.sh with gcc 13.3 aarch64)"""
import os, shutil, subprocess, stat
HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.normpath(os.path.join(HERE, "..", "..", "..", "reference", "bin-patch"))
PATCHES = [  # offset, old, new, reason
    (0x1378, "1f bc 00 f1", "1f 7c 00 f1", "item length check: cmp x0,#47 -> cmp x0,#31 (items over 31 chars overflowed a 32-byte buffer)"),
    (0x15a0, "20 00 80 52", "60 00 80 52", "check with invalid records: mov w0,#1 -> mov w0,#3 (requested exit status 3)"),
    (0x15bc, "3f 98 0f f1", "3f 9c 0f f1", "quantity range: cmp x1,#998 -> #999 so qty-1 <= 999 accepts 1000"),
    (0x1694, "61 0a 00 54", "60 0a 00 54", "duplicate-id check ran when strict==0: b.ne -> b.eq"),
    (0x1c23, "1f", "1e", "days-per-month table in .rodata: April 31 -> 30"),
]
shutil.rmtree(REF, ignore_errors=True)
shutil.copytree(os.path.join(HERE, "..", "starter"), REF)
subprocess.run([os.path.join(HERE, "..", "setup.sh"), REF], check=True)
data = bytearray(open(os.path.join(REF, "bin", "ledgerchk"), "rb").read())
lines = ["# Patches applied to bin/ledgerchk -> bin/ledgerchk.patched", "", "```"]
for off, old, new, why in PATCHES:
    o, n = bytes.fromhex(old), bytes.fromhex(new)
    assert data[off:off + len(o)] == o, hex(off)
    data[off:off + len(n)] = n
    lines.append(f"0x{off:08x}: {old} -> {new}  # {why}")
lines.append("```")
out = os.path.join(REF, "bin", "ledgerchk.patched")
open(out, "wb").write(data)
os.chmod(out, 0o755)
open(os.path.join(REF, "PATCHES.md"), "w").write("\n".join(lines) + "\n")
print("reference written to", REF)
