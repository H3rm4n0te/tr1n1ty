# Task: fix the `pulse` Rust crate and add queries

This directory is `pulse`, a small Rust crate (library + command line tool) that stores counter
samples from monitoring agents in memory and aggregates them. Std only, no dependencies.

    Cargo.toml          package `pulse`: library + binary `pulse` (edition 2021, no dependencies)
    src/lib.rs          module list and re-exports (the public API)
    src/error.rs        ParseError, LineError, Error
    src/record.rs       the line format: Record, parse_line, parse_series (format spec in its doc comment)
    src/key.rs          SeriesKey (identity of a series; contract in its doc comment)
    src/reader.rs       RecordReader: streaming parser over any BufRead
    src/store.rs        Store (insert, merge, keys, rollup), Bucket
    src/pool.rs         Pool (worker threads), Stats, ingest_parallel
    src/query.rs        query types (declared) - parser and evaluation NOT implemented (todo!())
    src/main.rs         the `pulse` CLI
    tests/basic.rs      visible tests (they pass)

Tools: `cargo` / `rustc` 1.100 are on PATH (from `~/.local/bin`). There is **no network and no
crates.io**: always pass `--offline` (e.g. `cargo build --offline`, `cargo test --offline`) and do
not add dependencies. No clippy/rustfmt. Python 3 is available for scripting test data.

Your job:

1. **Find and fix the root cause of every bug report below**, so the code follows the contracts in
   this file and in the doc comments of the source files (read them: they are the spec).
2. **Implement queries**: `impl FromStr for Query`, `Store::query`, and the `pulse query` command,
   exactly as specified below.
3. Rules:
   - Keep the public API unchanged: every existing `pub` item keeps its name, signature, fields,
     enum variants and trait impls (`Query`, `Row`, `QueryError`, `Agg`, `Matcher` included; they are
     already declared). You may add private code, new modules and new public items.
   - No `unsafe` anywhere in `src/`.
   - `cargo build` must produce **no warnings** in `src/`, and do not silence warnings with
     `#[allow(...)]` / `#![allow(...)]` attributes.
   - Do not edit `Cargo.toml` or `tests/basic.rs` (the grader uses the original files and ignores
     any `build.rs`). You may add your own test files in `tests/` and unit tests in `src/`.

Work in the current directory.

## How your work is graded

The grader takes **only your `src/` directory**, puts it next to the original `Cargo.toml` and the
original `tests/basic.rs`, adds hidden integration test files to `tests/` (they `use pulse::*;`, so
they only see the public API), and runs `cargo build --tests --offline` (debug profile, so integer
overflow panics). A hidden test file that does not compile against your crate fails all of its
tests. Every test runs in its own process with a 20 s timeout, so a deadlock fails that test only.
The CLI is tested by running the built `target/debug/pulse` binary.

Scoring (20): visible tests 0.5, no warnings 0.5, no `unsafe` 0.5, API unchanged 0.5;
parser 1.5; reader 1; series keys 1.5; rollup 3; insert performance 1; worker pool and parallel
ingestion 3; CLI 2; queries 5. Hidden tests cover every bug report, every contract in this file and
in the doc comments (including the edge cases near `i64::MIN` / `i64::MAX`), and the query spec.

## Bug reports

1. "`pulse check` crashed with `thread 'main' panicked ... ParseIntError` on a file with a typo in
   a value. Bad input must give the documented `ParseError`, never a panic. Same for a timestamp like
   `+5` (that is not a valid integer in our format), for `cpu{host}` (tag without `=`), and for
   `cpu{host=a` (missing `}`)."
2. "A line with the same tag twice, `cpu{host=a,host=b}`, is accepted silently. It must be
   `ParseError::DuplicateTag("host")`."
3. "Error messages point at the wrong line when the file has comments or blank lines, and the
   `skipped` count of `Stats` is always 0. Line numbers are physical line numbers, counted from 1."
4. "Some agents send tags in a different order. `pulse series` lists `cpu{dc=x,host=a}` twice, and
   samples of the same series get split. Also the series of one metric come out in a random order
   that changes between runs, and a `BTreeSet<SeriesKey>` in our dashboard keeps only one series per
   metric (`cpu{host=a}` and `cpu{host=b}` collapse into one)."
5. "Rollups are wrong before 1970: with `--width 60`, the points at -30 and +30 end up in the same
   bucket. Bucket starts must be multiples of the width (the point at -30 belongs to the bucket
   starting at -60). Also `--to` is inclusive but the docs say the range is half-open, and
   `--width 0` crashes."
6. "Two samples of `i64::MAX` crash the tool (`attempt to add with overflow`) instead of returning
   `Error::Overflow`."
7. "Loading a 100k-sample file of a single metric takes minutes; it gets slower the more points
   the series has."
8. "`pulse --jobs 4 check big.txt` never exits (it hangs after the work is done). When it finished
   on an older build, the `records` count was sometimes lower than with `--jobs 1`. And with a bad
   file, `--jobs 4` reports a different error each run; it must report the same error as `--jobs 1`."
9. "`pulse rollup --series cpu --width` (missing value) and `--width ten` crash with a panic
   (exit 101). Bad command lines must be usage errors (exit 2). And data error messages don't say
   which file is wrong."

## The `pulse` command line

    pulse [--jobs N] check FILE...
    pulse [--jobs N] series FILE...
    pulse [--jobs N] rollup --series SERIES --width W [--from T --to T] FILE...
    pulse [--jobs N] query QUERY FILE...

- `--jobs N` (optional, only before the command): number of worker threads, a positive integer
  (default 1). The files are read and passed to `ingest_parallel(contents, N)` in the order given
  (file i = chunk i). Output must be identical for every N.
- Command options come right after the command, in any order, each followed by its value. Only
  `rollup` has options. `--width` must be a positive integer; `--from`/`--to` are integers, must be
  given together, and `--from` must be less than `--to` (range `[from, to)`); `--series` uses the
  series syntax of the line format (`cpu`, `cpu{host=a,dc=x}`). Integers use the line format's
  integer syntax (optional `-`, digits, fits in `i64`). `query` takes exactly one QUERY argument
  before the files.
- Output on success (stdout, exit 0):
  - `check`: `ok: R records, S series, P points` (R = `Stats::records`, S = `Store::len`,
    P = `Store::points`).
  - `series`: every series key (its `Display`), one per line, in ascending `Ord` order.
  - `rollup`: one line per bucket, `START COUNT SUM MIN MAX` separated by single spaces.
  - `query`: one line per row: the labels in `by` order as `{k1=v1,k2=v2}` (`{}` without `by`; a
    missing tag prints as `k=`), a space, then the value. Example: `{host=a,dc=} 42`.
    No rows: no output.
- **Usage errors** (exit 2): no command, unknown command, unknown option, missing option value,
  invalid option value (not an integer, `--jobs` < 1, `--width` <= 0, invalid `--series`, only one of
  `--from`/`--to`, `--from` >= `--to`), `rollup` without `--series` or `--width`, `query` without a
  QUERY, a QUERY that does not parse (any `QueryError` from `parse`), no FILE. Detected before any
  file is read.
- **Data errors** (exit 1): a file that cannot be read -> `error: cannot read FILE`; a line that
  does not parse -> `error: FILE:LINE: MESSAGE` (FILE exactly as given on the command line, LINE the
  physical line number in that file, MESSAGE the `ParseError`'s `Display`); overflow in ingestion,
  rollup or query -> `error: ...`.
- On any error: nothing on stdout, a message starting with `error: ` on stderr (a usage line after
  it is fine), and the exit code above. Never a panic.

## Parallel ingestion (`src/pool.rs`)

`Pool::join` must return once every queued job has finished. `ingest_parallel(chunks, workers)` must
give exactly the result of ingesting the chunks one after another, for any number of workers: the
same `Store`, the same `Stats`, and for bad input the same error (the first bad line of the
lowest-numbered chunk that has one, as `Error::Parse { chunk, line, error }`). Parse errors take
precedence over `Error::Overflow`. Hidden tests run it with up to 16 workers on ~80k lines.

## New feature: queries

`src/query.rs` declares `Query`, `Agg`, `Matcher`, `Row` and `QueryError` (read their doc comments).
Implement `impl FromStr for Query` (parsing) and `Store::query(&self, &Query)` (evaluation).

Grammar (`[ ]` optional, `{ }` repeated zero or more times, quoted text literal):

    query    = agg "(" metric [ "{" [ matcher { "," matcher } ] "}" ] ")"
               [ "by" "(" tag { "," tag } ")" ] [ "range" int ".." int ]
    agg      = "sum" | "count" | "min" | "max"
    matcher  = tag "=" value | tag "!=" value

- `metric` and `tag`: same rules as metric names / tag keys in the line format (1-64 chars,
  `[a-z_][a-z0-9_.]*`). `value`: same as tag values (`[A-Za-z0-9_.-]+`). `int`: optional `-` directly
  followed by digits, must fit in `i64`.
- Spaces and tabs are allowed before and after every token (`(`, `{`, `,`, `=`, `!=`, `..`, names,
  numbers, keywords) and at both ends, but not inside a token (`! =` and `. .` are errors).
  Keywords are lowercase. `by` comes before `range` when both are present.
- Examples: `sum(cpu)`, `max(http.requests{code!=200,host=web-1}) by (host,dc) range -10..3600`,
  `count ( cpu { host = a } ) by ( host ) range 0 .. 5`, `min(cpu{})` (same as `min(cpu)`).
- `Query` fields: `matchers` and `by` in the order written, `range: Some((from, to))`.
- Errors:
  - `QueryError::UnknownAgg(name)` when the query starts with a name (lowercase identifier) that is
    followed by `(` but is not one of the four aggregates, e.g. `avg(cpu)` -> `UnknownAgg("avg")`.
  - `QueryError::BadRange { from, to }` when `range FROM..TO` has `FROM >= TO`.
  - `QueryError::Syntax(message)` for everything else that does not match the grammar: empty query,
    missing or extra parentheses, empty `by ()`, a trailing comma, a tag listed twice in `by`,
    invalid names or values, an integer out of range, `by` after `range`, trailing text, ...

Evaluation (`Store::query`):

- Selected series: metric name equal to `metric`, and every matcher holds. `k=v`: the series has
  tag `k` with value `v`. `k!=v`: the series has no tag `k`, or has it with a value other than `v`.
- Points: all points of the selected series (after the store summed samples with the same
  timestamp), only those with `from <= ts < to` when there is a `range`.
- Groups: without `by`, all points form one group with `labels` = `[]`. With `by (t1, t2, ...)`, a
  point's group is the list of its series' values for t1, t2, ... (`""` when the series has no such
  tag); `Row::labels` = `[(t1, value1), (t2, value2), ...]` in `by` order.
- One `Row` per group that has at least one point (none for no points), sorted ascending by the
  label values compared in `by` order (byte-wise string comparison; `""` sorts first).
- `sum`: the exact total; if it does not fit in `i64`, `Err(QueryError::Overflow)` (the result must
  not depend on the order points are visited: e.g. `i64::MAX`, `1`, `-1` sum to `i64::MAX`).
  `count`: the number of points. `min` / `max`: the smallest / largest point value.
- An unknown metric gives `Ok(vec![])`.
