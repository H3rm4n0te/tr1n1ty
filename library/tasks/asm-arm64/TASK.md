# Task: implement a small library in hand-written AArch64 assembly

This directory holds the skeleton of `asmlib`, a library of nine functions that must be written
**by hand in AArch64 (ARM64) assembly**, GNU `as` syntax, for Linux, following the standard
procedure call standard (AAPCS64). C code calls the functions through `asmlib.h`.

    asmlib.h              C prototypes and return codes (do not modify)
    funcs.S               your implementation: one stub per function that just returns 0
    tests/test_visible.c  a few visible tests
    tools/checkasm.py     checks the assembly rules below (the grader runs the same checks)
    Makefile              `make` assembles and builds, `make test` runs the visible tests,
                          `make check` runs tools/checkasm.py

Replace every stub in `funcs.S` with a correct implementation. All nine functions must live in
`funcs.S`; it is the **only** file that is graded (everything else you write is ignored). Work in the
current directory.

This machine is natively AArch64 (Linux). Available: `gcc` 13 and `clang` 18 (both assemble `.S`
files), `as`, `ld`, `nm`, `objdump`, `gdb`, `make`, `python3`. Assemble with
`gcc -c -Wa,--fatal-warnings funcs.S` (the `.S` file goes through the C preprocessor first, so `//`
and `/* */` comments and `#define` work). Write as many extra C test programs as you like; you may
compile C code to look at what a compiler does, but the submitted `funcs.S` must be your own
hand-written assembly (see the rules).

## Rules for funcs.S (checked automatically; violating rule 1, 2, 3 or 5 scores 0 for the whole task)

1. No file inclusion: no `#include`, `.include` or `.incbin`.
2. No compiler output: the file must not contain any of the directives `.ident`, `.file`, `.loc`,
   `.cfi_*` (e.g. `.cfi_startproc`), `.addrsig`, `.uleb128`, `.sleb128`, `.debug_*` sections, nor
   compiler-generated labels such as `.LFB0`, `.LFE0`, `.LVL3`, `.LBB2`, `.LBE2`, `.LFSB0`,
   `.Lfunc_begin0`, `.Lfunc_end0`. No `.inst` (raw instruction words). These are checked on the
   preprocessed file, so they are rejected even inside a `#define`, but text in comments is fine.
3. No ARMv8 CRC32 instructions (`crc32b`/`crc32h`/`crc32w`/`crc32x`/`crc32c*`) and no `pmull`/`pmull2`:
   compute the CRC with ordinary instructions (bit by bit or with a 256-entry table in `.rodata`).
4. `funcs.S` must assemble with `gcc -c -Wa,--fatal-warnings` and define all nine functions as
   **global** symbols in `.text` (keep the `.global` / `.type ... %function` lines of the stubs).
5. **No calls to any other code**: the object file must have no undefined symbols (`nm -u` prints
   nothing). No libc, no `malloc`, no helper functions from elsewhere. Local helper routines inside
   `funcs.S` are fine (and one of the nine functions may call another one).
6. Keep the line `.section .note.GNU-stack,"",%progbits` at the end of the file.

`make check` (= `python3 tools/checkasm.py funcs.S`) reports violations of these rules.

## Calling convention requirements (checked on every single call)

Every call the hidden tests make into your library goes through an assembly trampoline that loads
canary values into the callee-saved registers before the call and compares them afterwards. A call
fails its test if any of these differ after the function returns:

- `x19`-`x28`, `x29` (frame pointer) and the low 64 bits of `v8`-`v15` (`d8`-`d15`);
- `sp` (it must be the same value on return; and it must be 16-byte aligned whenever you access
  memory through it or call another function, as AAPCS64 requires).

Arguments arrive in `x0`-`x7` (32-bit arguments such as `uint32_t crc` in `w0`, whose upper 32 bits
are undefined), results are returned in `x0`/`w0`. Your functions may freely use `x0`-`x18`, `x30`
(if you save it before a call and restore it), `v0`-`v31` (except the callee-saved low halves above)
and the flags. If you use a callee-saved register, save it on the stack and restore it.

## Function specifications

Unless stated otherwise, pointers given to a function are valid for the sizes described, and the
functions must not read or write any memory except what is described here (plus their own stack).
**Hidden tests place every input buffer so that it ends exactly at the start of an unmapped page**:
reading even one byte past the end of an input crashes the test. Output buffers are surrounded by
canary bytes that must stay untouched. Hidden tests use random inputs at all alignments and compare
your results with a reference implementation.

### 1. `size_t al_strlen(const char *s)`

Number of bytes before the first NUL byte. Bytes are 8-bit values; any non-zero byte (including
0x80-0xFF) counts. Strings of up to several MiB are tested, starting at any alignment, with the NUL
as the last readable byte before an unmapped page (a word-at-a-time scan is allowed only if it never
reads past the NUL into the next page).

### 2. `int al_parse_i64(const char *s, int64_t *out, const char **endp)`

Parses a decimal integer at the start of `s`. Syntax: an optional single sign `+` or `-`, followed by
one or more ASCII digits `0`-`9`. Nothing else is skipped (no leading whitespace). Parsing stops at the
first character that is not a digit (the rest of the string is ignored). `out` is never NULL; `endp`
may be NULL, in which case nothing is stored through it.

- **Success**: the value fits in `int64_t` (from -9223372036854775808 to 9223372036854775807): return
  `AL_OK` (0), `*out` = the value, `*endp` = pointer to the first character after the last digit.
  Any number of leading zeros is allowed (`"000000000000000000000000042"` is 42). `"-0"` is 0.
- **Out of range**: the digits denote a number outside the `int64_t` range (including numbers far
  larger than 2^64): return `AL_ERANGE` (-2), `*out` = `INT64_MAX` for a positive number or
  `INT64_MIN` for a negative one, `*endp` = pointer to the first character after the last digit
  (all digits are consumed).
- **No digits** (empty string, `"-"`, `"+"`, `"x"`, `"+-1"`, `" 1"`, ...): return `AL_EINVAL` (-1),
  `*out` = 0, `*endp` = `s` (the original pointer, even if a sign was seen).

### 3. `size_t al_fmt_i64(int64_t v, char *buf)`

Writes `v` in decimal to `buf` exactly like `printf("%" PRId64)` (a `-` for negative numbers, no
leading zeros, `"0"` for zero), followed by a NUL. Returns the number of characters written, not
counting the NUL. Must handle `INT64_MIN`. `buf` has room for at least 21 bytes, but the function must
write **exactly** `length + 1` bytes starting at `buf[0]` and nothing else in `buf` (bytes after the
NUL are checked to be unchanged). Using scratch space on your own stack is fine.

### 4. `size_t al_b64_encode(const void *src, size_t n, char *dst)`

Base64 encoding per RFC 4648 with the standard alphabet
`ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/` and `=` padding: every 3 input
bytes become 4 characters; a final group of 1 byte becomes 2 characters + `==`, of 2 bytes 3
characters + `=`. Writes the `4 * ceil(n / 3)` characters followed by a NUL to `dst` (nothing else)
and returns `4 * ceil(n / 3)`. `n` may be 0 (then `src` may be NULL; the result is the empty string).
Example: `"foob"` -> `"Zm9vYg=="`. Inputs up to a few MiB are tested.

### 5. `int64_t al_b64_decode(const char *src, size_t n, void *dst)`

Decodes exactly `n` characters from `src` (`src` need not be NUL-terminated; never read
`src[n]` or beyond). Returns the number of bytes written to `dst`, or `AL_EINVAL` (-1) if the input is
not valid canonical Base64. The input is valid if and only if all of these hold:

- `n` is a multiple of 4 (`n == 0` is valid and returns 0);
- every character is from the standard alphabet, except that the **last** group of 4 may end in
  `=` (`xxx=`, 2 output bytes) or `==` (`xx==`, 1 output byte). `=` anywhere else (an earlier group,
  `x===`, `====`, `xx=x`, `=xxx`) is invalid; so are whitespace, newlines, NUL, `-`, `_` and all
  bytes >= 0x80;
- canonical padding: the bits of the last data character that do not belong to an output byte must
  be zero (in `xx==` the low 4 bits of the second character's 6-bit value, in `xxx=` the low 2 bits of
  the third character's value). So `"QQ=="` is valid (decodes to `"A"`) but `"QR=="` is invalid;
  `"QUI="` is valid but `"QUJ="` is invalid.

On success exactly the decoded bytes are written (`3 * n / 4` minus 1 or 2 for padding) and nothing
after them. On failure the return value is -1, and the function may have written some bytes, but
never more than `3 * n / 4` bytes from the start of `dst`.

### 6. `uint32_t al_crc32(uint32_t crc, const void *buf, size_t n)`

The standard CRC-32 (as in zlib, gzip, PNG; "CRC-32/ISO-HDLC"): reflected polynomial `0xEDB88320`,
register initialized to `~crc`, final value inverted. Exactly equal to zlib's `crc32(crc, buf, n)`:
`al_crc32(0, "123456789", 9) == 0xCBF43926`, and calls can be chained:
`al_crc32(al_crc32(0, a, na), b, nb)` equals the CRC of `a` followed by `b`. `n == 0` returns `crc`
unchanged (`buf` may be NULL then). Any initial `crc` value is tested; buffers of up to 4 MiB.
Remember rule 3 (no CRC32/PMULL instructions).

### 7. `void al_sort_i64(int64_t *a, size_t n)`

Sorts `a[0..n-1]` in place in ascending order as **signed** 64-bit integers. `n` may be 0 (then `a`
may be NULL) or 1. Must not touch memory outside the array. Hidden tests include arrays of 1,000,000
elements that are random, already sorted, reverse sorted, all equal, made of only 4 distinct values,
"organ pipe" (ascending then descending) and sawtooth. The sort runs on a thread with only a
**256 KiB stack**, and all seven of these large sorts together must finish within 30 seconds
(an O(n log n) algorithm needs well under 2 seconds; any O(n^2) worst case, such as a quicksort with a
bad pivot rule or no handling of equal keys, or deep recursion, will fail). There is no heap memory
available to you (no `malloc`), so any extra memory must come from the stack within that limit.

### 8. `uint64_t al_mulmod_u64(uint64_t a, uint64_t b, uint64_t m)`

Returns `(a * b) mod m`, where `a * b` is the exact 128-bit product (not truncated to 64 bits).
`a` and `b` may be larger than `m`. If `m == 0`, returns 0. Note that AArch64 has no instruction that
divides a 128-bit number by a 64-bit number (`umulh` gives the high half of a product; `udiv` divides
64 by 64 bits), so you need an algorithm for the reduction. 200,000 random calls must finish within
a few seconds (a loop of 64 or 128 iterations per call is fine).

### 9. `int64_t al_fold(const int64_t *a, size_t n, int64_t init, al_fold_fn fn, void *ctx)`

    typedef int64_t (*al_fold_fn)(int64_t acc, int64_t x, void *ctx);

Computes `acc = init; for i = 0 .. n-1: acc = fn(acc, a[i], ctx);` and returns `acc` (returns
`init` without calling `fn` if `n == 0`). `fn` is called exactly `n` times, in order, with `ctx`
passed through unchanged. `a` is not modified. `fn` is an arbitrary AAPCS64 function: hidden tests
use callbacks written in C and in assembly that **destroy every register a callee is allowed to
destroy** (`x0`-`x18`, the flags, all of `v0`-`v31` except the low 64 bits of `v8`-`v15`), that check
that `sp` is 16-byte aligned when they are called, and that call `al_fold` again recursively
(so `al_fold` must be re-entrant: no state in global variables).

## How your work is graded (hidden tests, 20 points)

Only `funcs.S` is taken from your directory. It is assembled on its own, checked with the rules
above, and linked (`-Wl,--no-undefined`) with the hidden C test programs, the original `asmlib.h` and
the original `tests/test_visible.c`. Points: rules/build/symbols 1, visible tests 0.5, and 18.5 points
for hidden tests of the nine functions (strlen 1, parse 2.5, fmt 1.5, base64 encode 1.5, base64 decode
2.5 (valid input 1, invalid input 1.5), crc32 2, sort 3 (small arrays 1.5, large adversarial arrays 1.5),
mulmod 2, fold 2.5 (basic 1, hostile callbacks 1.5)). Each hidden test runs as its own process under a
time limit (20 s, 30 s for the large sorts); a crash, timeout, wrong result, write outside the allowed
bytes or a callee-saved register violation fails that test. A function that is missing gets 0 for its
tests but does not affect the others.

The visible tests only cover a few basic cases. Write your own C test programs for the edge cases in
this specification (out-of-range and malformed numbers, `INT64_MIN`, all Base64 padding cases and
invalid inputs, CRC chaining, large and adversarial sort inputs, 128-bit products, a callback that
clobbers registers) and run them. When you are done, `make test` and `make check` must pass.
