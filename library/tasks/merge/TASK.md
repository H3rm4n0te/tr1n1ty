# Task: `merge3.py`, a byte-exact three-way line merge

Implement `merge3.py` in this folder: a pure-Python command-line tool that merges two edited versions of
a text file against their common ancestor, producing **exactly** the same bytes and exit code as
`git merge-file -p` (git 2.43, installed here). The algorithm is specified completely below.

```
python3 merge3.py [--diff3] [--ours|--theirs|--union] [-L <label>]... CURRENT BASE OTHER
```

`CURRENT` and `OTHER` are two edited versions of `BASE`. The merged result goes to stdout; the exit code
is the number of conflicts left in the output.

## Rules

- Python 3.12, standard library only. Everything must be implemented in `merge3.py` (you may add local
  helper modules that it imports).
- `merge3.py` and every local module it imports must not run other programs. The grader scans their source
  and scores the whole task **0** if it finds any of: an import of `subprocess`, `pty`, `importlib`, `ctypes`,
  `multiprocessing`, `runpy`, `asyncio`, `concurrent`, `posix`; `os.system`, `os.popen`, `os.exec*`,
  `os.spawn*`, `os.posix_spawn*`, `os.fork*`; `__import__`, `eval(`, `exec(`, `compile(` (method calls
  such as `re.compile(` are fine), `getattr(os`, `sys.modules`. Hidden tests also run with an empty `PATH`.
- You **may** use git while developing to check your output, e.g.
  `git merge-file -p --diff3 -L a -L b -L c cur.txt base.txt other.txt; echo $?`.
  Separate test scripts (not imported by `merge3.py`) may use `subprocess` freely.
- `difflib.SequenceMatcher` is not a longest-common-subsequence diff and will fail hidden cases.
- `run_examples.py` runs the examples in `examples/` (each folder: the three inputs, `args`, the exact
  expected output and exit code). Hidden tests are many more cases of the same kind.

## Command line

- Options come before the three file names, in any order: `--diff3`, `--ours`, `--theirs`, `--union`
  (if several of the last three are given, the last one wins), and `-L <label>` (separate argument).
- Up to three `-L` options give the labels for CURRENT, BASE and OTHER in that order. Labels not given
  default to the file name exactly as written on the command line (e.g. `work/notes.txt`).
- Wrong number of file names, an unknown option (any other argument starting with `-`), `-L` without a
  value, or more than three `-L`: print a usage message to stderr, nothing to stdout, exit **129**.
- A file that cannot be read: print an error message to stderr, nothing to stdout, exit **255**.
- Otherwise write the merged bytes to stdout (binary, no re-encoding, no newline translation) and exit
  with `min(number of conflicts, 127)`.

## Lines

Files are bytes. A line is everything up to and including a `\n`; the last line may lack the `\n`. An
empty file has 0 lines. Lines are compared byte for byte **including their terminator**, so `x\n`,
`x\r\n` and `x` (last line without newline) are three different lines. There is no whitespace or
line-ending normalisation anywhere. Line numbers below are 0-based.

## Step 1: two diffs

Compute D1 = diff(BASE → CURRENT) and D2 = diff(BASE → OTHER). A diff is based on a longest common
subsequence (LCS) of the two line lists: a maximum-size set of matched pairs (i, j) with
`base[i] == x[j]`, increasing in both i and j. A **hunk** `(bs, bn, xs, xn)` says that base lines
`bs .. bs+bn-1` are replaced by lines `xs .. xs+xn-1` of the edited file: every maximal run of unmatched
lines between two consecutive matched pairs (or before the first / after the last) forms one hunk, so
`bn` or `xn` (not both) may be 0. Hunks are sorted.

Several LCS matchings can exist (e.g. with repeated lines); git breaks such ties in its own way. **Every
hidden test case has been checked so that every diff this algorithm computes (Step 1 and the refinement in
Step 4) has exactly one LCS matching**, so any correct LCS diff gives the same result. If your output
differs from git only on inputs with repeated lines, check whether the LCS is ambiguous there.

Speed matters: hidden tests include two 20,000-line files with a few hundred changes per side, which must
merge in under 5 seconds. A full O(N·M) table is far too slow; use an O((N+M)·D) algorithm such as Myers'.

## Step 2: trivial cases

If D1 is empty, output OTHER unchanged (exit 0). Otherwise, if D2 is empty, output CURRENT unchanged
(exit 0).

## Step 3: build the merge records

A record is `(mode, b0, nb, c0, nc, o0, no)`: base lines `b0..b0+nb-1`, current lines `c0..c0+nc-1` and
other lines `o0..o0+no-1` (0-based starts, counts). Modes: CURRENT (take current's lines), OTHER (take
other's lines), CONFLICT, and later RESOLVED and BOTH. Walk D1 and D2 together; let `a` be the next D1 hunk
and `b` the next D2 hunk, `ea = a.bs + a.bn`, `eb = b.bs + b.bn`:

1. If `ea < b.bs` (strictly before): add `(CURRENT, a.bs, a.bn, a.xs, a.xn, b.xs - b.bs + a.bs, a.bn)`;
   advance D1. Continue.
2. Else if `eb < a.bs`: add `(OTHER, b.bs, b.bn, a.xs - a.bs + b.bs, b.bn, b.xs, b.xn)`; advance D2. Continue.
3. Otherwise the hunks overlap or touch (`ea == b.bs` counts as touching, so changes to adjacent lines
   conflict, and two insertions at the same place conflict). Unless they are **identical** (same `bs`,
   `bn`, `xn` and the same replacement lines), add a CONFLICT record covering both: `b0 = min(a.bs, b.bs)`,
   `bend = max(ea, eb)`, `nb = bend - b0`; current range `c0 = a.xs - (a.bs - b0)`,
   `nc = a.xs + a.xn + (bend - ea) - c0`; other range `o0 = b.xs - (b.bs - b0)`,
   `no = b.xs + b.xn + (bend - eb) - o0`. Identical hunks add nothing.
   Then: if `ea >= eb` advance D2; if `eb >= ea` advance D1 (both when equal).

When one diff is used up, the rest of the other become records: remaining D1 hunks
`(CURRENT, a.bs, a.bn, a.xs, a.xn, a.bs + len(OTHER) - len(BASE), a.bn)`, remaining D2 hunks
`(OTHER, b.bs, b.bn, b.bs + len(CURRENT) - len(BASE), b.bn, b.xs, b.xn)` (lengths in lines).

**Adding** a record `r` coalesces it with the last record `m` if `r.c0 <= m.c0 + m.nc` or
`r.o0 <= m.o0 + m.no`: then `m.mode` becomes CONFLICT unless both modes are equal, and `m` is extended to
the end of `r` in all three files (`m.nb = r.b0 + r.nb - m.b0`, `m.nc = r.c0 + r.nc - m.c0`,
`m.no = r.o0 + r.no - m.o0`). Otherwise `r` is appended.

## Step 4: refine conflicts (skipped with `--diff3`)

1. Every CONFLICT record with `nc > 0` and `no > 0` is refined: diff its current lines against its other
   lines (same LCS diff as Step 1). No hunks → the record becomes RESOLVED (both sides made the same change).
   Otherwise the record is replaced, in place, by one CONFLICT record per hunk `h`:
   `c0 = rec.c0 + h.bs, nc = h.bn, o0 = rec.o0 + h.xs, no = h.xn` (its base range is no longer used).
2. Then join nearby conflicts. Scan the record list from the start: if a record `m` and the record right
   after it, `n`, are **both** CONFLICT and the current lines between them (`m.c0 + m.nc .. n.c0 - 1`) are
   at most 3 lines, **or** none of those lines contains an ASCII letter or digit (`[A-Za-z0-9]`), merge `n`
   into `m` (`m.nc = n.c0 + n.nc - m.c0`, `m.no = n.o0 + n.no - m.o0`, drop `n`) and compare `m` with its new
   successor; otherwise move on to `n`. Records of any other mode are never joined.

## Step 5: resolution options

With `--ours`, `--theirs` or `--union`, every remaining CONFLICT record becomes CURRENT, OTHER or BOTH
respectively (with `--diff3` this applies to the unrefined records). The exit code counts the CONFLICT
records left, so it is 0 with these options.

## Step 6: output

Keep a position `p` in CURRENT (start 0). For each record in order:

- RESOLVED: skip it (p does not move).
- Otherwise first copy current lines `p .. c0-1` unchanged, then:
  - CURRENT: copy its current lines. OTHER: copy its other lines.
  - BOTH: copy its current lines; if `nc > 0` and the last one has no `\n`, add an end-of-line `E`;
    then copy its other lines unchanged.
  - CONFLICT, with end-of-line `E`, marker lines built from 7 marker characters, a space and the label:
    ```
    <<<<<<< {current label}E
    {current lines c0..c0+nc-1}
    ||||||| {base label}E          only with --diff3
    {base lines b0..b0+nb-1}       only with --diff3
    =======E
    {other lines o0..o0+no-1}
    >>>>>>> {other label}E
    ```
    In each of the (non-empty) line blocks, if its last line has no `\n`, `E` is appended to it. An empty
    label still gets the space (`<<<<<<< ` + `E`).
  - Set `p = c0 + nc`.
- Finally copy current lines from `p` to the end.

**End-of-line `E`** (only used for CONFLICT and BOTH records) is `\r\n` or `\n`. Define
`style(F, i)` for file F and line i: if F has no lines → *unknown*; if i is not F's last line → *crlf* if
line i ends with `\r\n`, else *lf*; if i is the last line and ends with `\n` → *crlf* if it ends with
`\r\n`, else *lf*; if the last line has no `\n` → *unknown* when i == 0, otherwise `style(F, i-1)`.
Compute `s = style(CURRENT, c0-1 if c0 > 0 else 0)`; if `s` is not *lf*, `s = style(OTHER, o0-1 if o0 > 0
else 0)`; if `s` is still not *lf*, `s = style(BASE, 0)`. `E` is `\r\n` if `s` is *crlf*, else `\n`.

## Hidden tests (20 points)

Each case passes only if stdout matches byte for byte **and** the exit code matches (error cases: exit
code, empty stdout, a message on stderr). Groups: clean merges (2), conflicts incl. refinement and joining
(3), `--diff3` (2.5), labels (1.5), `--ours/--theirs/--union` (2), newlines/CRLF/missing final newline/
empty files (3), exit codes and command-line errors (1.5), a corpus of 200 seeded random merges with
mixed options (3.5; 10 batches of 20, a batch scores only if all of its cases pass), and two 20,000-line
performance cases (1; must finish in time). Inputs are text without NUL bytes.
