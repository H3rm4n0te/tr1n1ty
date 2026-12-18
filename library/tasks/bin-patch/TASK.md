# Task: fix a compiled program by patching its machine code (no source)

`bin/ledgerchk` is a small command-line tool that validates, totals and converts stock ledger files.
`MANUAL.md` documents exactly how it is supposed to behave. Its source code is lost; only the compiled
binary exists. Users have reported bugs (below), and there is one requested change. Rebuilding is not
an option: **fix the binary itself by editing its bytes.**

About the binary: a stripped AArch64 (ARM64) Linux ELF executable (position-independent), built with
gcc 13 `-O2`, `_FORTIFY_SOURCE=2` and the stack protector. It has no symbols for its own functions, and
most helper functions were inlined into one large function. `samples/stock.ledger` is an example input.

## Bug reports

1. **Quantity 1000 is rejected.** `A1|2024-01-01|Box|1000|2.50` is reported as `bad quantity`, but the
   manual allows 1 to 1000 inclusive. (1001 and above must still be rejected.)
2. **April 31 is accepted.** `check` reports `2024-04-31` as a valid date. All other month lengths and the
   leap-year rule must stay as the manual says.
3. **Strict mode is backwards.** `check -s` never reports duplicate IDs, while plain `check` does, and
   `sum` and `fmt` drop records with a repeated ID. The manual: duplicates are errors only in `check -s`.
4. **Crash on long item names.** A record whose ITEM is longer than 31 characters (for example 40)
   makes the tool abort with `*** buffer overflow detected ***: terminated` instead of reporting
   `item too long` and continuing with the next line.

## Requested change

- When `check` finds invalid records it must exit with status **3** instead of 1 (so scripts can tell it
  apart from usage/file errors, which stay 2). Nothing else changes: `check` without invalid records
  still exits 0, and `sum`/`fmt` still exit 0.

Everything else must behave exactly as before and as `MANUAL.md` describes (output bytes, error
messages, exit statuses).

## What to deliver

1. `bin/ledgerchk.patched`: a copy of `bin/ledgerchk` with bytes changed in place, executable.
   Rules (checked automatically; breaking any of the first three scores 0 for the whole task):
   - exactly the same file size as `bin/ledgerchk`;
   - the ELF header, the program header table and the section header table must be unchanged;
   - only bytes inside the file ranges of the `.text` (code) and `.rodata` (read-only data) sections
     may change (see `readelf -S -W bin/ledgerchk` for their file offsets and sizes);
   - at most **40 bytes** may differ from the original in total.
   Do not modify or delete `bin/ledgerchk` itself (the grader compares against its own copy of the
   original anyway).
2. `PATCHES.md`: one line per patch, in exactly this format (other text and Markdown around it is fine):

       0x<file offset in hex>: <old bytes> -> <new bytes>  # <why>

   for example `0x00000a10: 1f 20 03 d5 -> 20 00 80 52  # mov w0,#1 instead of nop: ...`. Bytes are
   two-digit hex separated by spaces; old and new have the same length; the offset is a **file offset**
   (not a virtual address). Every changed byte must be covered by a line, and every line's old bytes must
   match the original and its new bytes the patched file. Unchanged bytes inside a listed range are fine
   (e.g. listing a whole 4-byte instruction).

## Tools available

`objdump -d` / `objdump -s -j .rodata` (disassemble, dump sections), `readelf -S -W` / `readelf -l`,
`strings -t x`, `xxd`, `gdb` (use batch mode, e.g. `gdb -batch -ex 'starti' -ex 'info proc mappings'
--args bin/ledgerchk --help`; the binary is PIE, so runtime addresses are offset by the load base),
`python3` (good for byte edits: read the file into a `bytearray`, change it, write the copy), and
`as` + `objdump -d` to find the encoding of an instruction
(`echo 'cmp x0, #31' > t.s && as -o t.o t.s && objdump -d t.o`). There is no compiler access to the
original source and you must not rebuild the tool from scratch: the structural rules above reject that.
Work in the current directory; put scratch files anywhere except `bin/`.

## How you are graded (20 points)

- Structure: layout rules (1), byte budget 1-40 (1), `PATCHES.md` exact and complete (2).
- Hidden behaviour tests run `bin/ledgerchk.patched` (10 s time limit each, so a crash or hang fails the
  test) on many ledgers and command lines and compare standard output, standard error and exit status
  byte for byte with the correct behaviour:
  - each bug report 2 points (quantity limit, month lengths incl. leap years, strict mode incl. `sum`/`fmt`
    with duplicates, long items of 32+ characters incl. very long ones), the exit-status change 2 points;
  - 6 regression groups, 1 point each (valid files, every error message, `sum`, `fmt` incl. quoting,
    standard input, command-line errors). Regression points only count if at least one bug or the change
    is fixed. A group passes only if all its tests pass.

Tip: run the original on small ledgers to reproduce each report before patching, and re-test everything
(including the cases that already worked) on the patched copy.
