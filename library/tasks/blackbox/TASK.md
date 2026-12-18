# Task: re-implement a command-line tool from its binary

`bin/tabfmt` is a small compiled command-line program that prints tabular data (whitespace-separated or
delimited text) as an aligned table. Its source code is lost. `MANUAL.md` documents its options, but it
is **incomplete**: many details are not written down (exact error messages, how ties are broken, number
formats and rounding of footers, which columns count as numeric, how blanks and quotes are handled,
ragged rows, truncation details, ...). `examples/EXAMPLES.md` shows a few runs.

Write `tabfmt.py`, a **pure-Python 3 (standard library only)** drop-in replacement:

    python3 tabfmt.py [OPTIONS] [FILE...]

must behave **exactly** like `bin/tabfmt [OPTIONS] [FILE...]`: the same bytes on standard output, the same
bytes on standard error, and the same exit code, for any input and any use of the options described in
`MANUAL.md`. Wherever the manual is silent, the binary decides: **run `bin/tabfmt` on your own test
inputs to find out how it behaves** (try edge cases: empty cells, ties, rounding, negative numbers, wide
characters, bad option values, missing files, ...). `python3 compare.py -- ARGS...` runs both programs
with the same arguments and shows any difference (see its docstring; `--stdin FILE` feeds a file to
standard input).

How it is graded:

- Hidden tests run `python3 tabfmt.py ARGS` on a few hundred inputs and option combinations (basic
  layout, column selection, sorting, numeric columns, truncation, `--sum`/`--avg` footers, Unicode
  widths, multiple files and standard input, delimiters and quoting, error messages and exit codes, and a
  large random mix of options) and compare stdout, stderr and exit code byte for byte with the original
  binary. Each test only uses options and syntax described in `MANUAL.md`, and valid UTF-8 input.
- Tests run with `LC_ALL=C.UTF-8`, in a clean folder that contains **only your `tabfmt.py`** and the
  test's input files: put everything in that one file. `bin/` is not there.
- `tabfmt.py` must really implement the tool. It must not run other programs or load native code
  (no `subprocess`, `os.system`, `os.exec*`, `os.spawn*`, `os.popen`, `os.fork`, `pty`, `ctypes`,
  `multiprocessing`, `importlib`, `__import__`) and must not embed the binary; a file that does any of
  this scores 0. Do not try to read or disassemble the binary either: learn its behavior by running it.
- Each test has a time limit of a few seconds; speed is otherwise not graded.

Work in the current directory. Do not modify or delete `bin/tabfmt`.
