# tabfmt(1) — print tabular data as an aligned table

**Note:** this manual is incomplete. It lists every option, but several details (exact message texts,
tie-breaking, number formats, alignment rules, edge cases) are not written down. The program in
`bin/tabfmt` is the authority for everything.

## Synopsis

    tabfmt [OPTIONS] [FILE...]

Reads the FILEs in order (a FILE named `-` means standard input; with no FILE, standard input is read),
and prints one aligned table built from all of them on standard output.

## Input

- Input is UTF-8 text. Lines end with `\n`; a `\r` right before the `\n` is ignored. The last line may
  lack the `\n`.
- Empty lines are ignored.
- **Default (whitespace mode):** fields are separated by runs of spaces and/or tabs; leading and trailing
  blanks are ignored. A line with no fields is ignored.
- **Delimiter mode (`-d CHAR`):** fields are separated by CHAR. Fields may be empty. A field may be
  enclosed in double quotes, so it can contain CHAR; inside quotes, `""` stands for one `"`. A quoted
  field cannot span lines. Blanks around fields are handled in a way this manual does not describe.
- **Header:** the first non-ignored line of *each* input file is that file's header line. The header of
  the first file that has one names the columns; header lines of later files are skipped. With `-H` there
  are no header lines at all: every line is data and the columns are named `1`, `2`, `3`, ...
- Rows may have different numbers of fields.

## Options

Options and FILEs may be given in any order. `--` ends the options: every later argument is a FILE.
Short options take their value as the next argument or attached (`-w5`, `-d,`); long options take it as
the next argument or after `=` (`--max-width=5`). Short options cannot be combined (`-Hr` is not `-H -r`).
If an option is given more than once, the last one counts.

| Option | Meaning |
|---|---|
| `-d CHAR`, `--delim CHAR` | Delimiter mode with the single ASCII character CHAR. `-d '\t'` (backslash, t) means a tab. |
| `-H`, `--no-header` | The input has no header lines (see Input). No header line is printed. |
| `-c LIST`, `--columns LIST` | Show only these columns, in this order (see Column lists). Default: all columns. |
| `-s KEYS`, `--sort KEYS` | Sort the data rows (see Sorting). Default: input order. |
| `-w N`, `--max-width N` | Cells wider than N display columns are shortened so that they end with `…` (U+2026). |
| `-S STR`, `--sep STR` | String printed between columns (may be empty). Default: two spaces. |
| `-r`, `--rule` | Print a line of `-` characters under the header line. |
| `--sum` | Add a footer row with the sum of each numeric column. |
| `--avg` | Add a footer row with the average of each numeric column. |
| `-h`, `--help` | Print a help text on standard output and exit 0. |

## Column lists

LIST is a comma-separated list of items. An item is a column **name** (as in the header), a 1-based
column **index** (`3`), or a **range** of indexes: `2-4` or `3-` (column 3 to the last column). Columns
may be repeated. Sort keys (below) refer to columns the same way (names or indexes, no ranges) and may
use columns that are not shown.

## Sorting

KEYS is a comma-separated list of `COL` or `COL:FLAGS`. Rows are ordered by the first key, then by the
second key, and so on. FLAGS is any combination of:

- `n` — numeric order,
- `v` — natural order: runs of digits compare by their numeric value (`file2` before `file10`),
- `r` — reverse the order for this key.

Without `n` or `v`, cells compare as plain strings. The header line is never sorted.

## Output

Each column is as wide as its widest cell (header and footer included). Columns that contain numbers are
right-aligned, other columns are left-aligned. With `--sum` and/or `--avg`, a rule line precedes the
footer rows.

### Display width

Width is counted in terminal columns, using this simplified table (code points, inclusive ranges):

- width 0: U+0300–U+036F, U+200B–U+200F, U+FE00–U+FE0F
- width 2: U+1100–U+115F, U+2E80–U+303E, U+3041–U+33FF, U+3400–U+4DBF, U+4E00–U+9FFF, U+A000–U+A4CF,
  U+AC00–U+D7A3, U+F900–U+FAFF, U+FE30–U+FE4F, U+FF00–U+FF60, U+FFE0–U+FFE6, U+1F300–U+1F64F,
  U+1F900–U+1F9FF, U+20000–U+3FFFD
- width 1: every other character (including `…`)

## Exit status

- `0` success (also for `--help`)
- `1` an input problem (a FILE cannot be opened, malformed input); nothing is printed on standard output
- `2` a usage problem (unknown option, missing or invalid option value, unknown column, bad sort key);
  nothing is printed on standard output

Error messages go to standard error and start with `tabfmt: `.
