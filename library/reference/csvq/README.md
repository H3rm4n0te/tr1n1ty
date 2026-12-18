# csvq — a tiny CSV query CLI

**Language:** Python 3.10+, standard library only (no pandas, no click, no npm).
Run it as:

```
python csvq.py <command> [options]
```

## Commands

### `info` — describe the file

```
python csvq.py info sample.csv
```

Prints the row count (excluding header), column count, and for each column its
name, inferred type (`int`, `float`, `bool`, `date`, or `string`), and number
of empty values.

```
Rows: 8   Columns: 6
id          int     0 empty
name        string  0 empty
department  string  0 empty
salary      int     1 empty
start_date  date    0 empty
remote      bool    0 empty
```

### `select` — choose columns

```
python csvq.py select sample.csv --cols name,salary
```

Outputs valid CSV with just those columns, in that order, header included.
Quoted fields (e.g. `Hank "The Tank" Brown`) survive the round trip.
An unknown column name prints a clear error to stderr and exits 1.

### `where` — filter rows

```
python csvq.py where sample.csv "salary > 80000"
python csvq.py where sample.csv "department == Sales"
python csvq.py where sample.csv "remote == true"
```

Operators: `==`, `!=`, `>`, `<`, `>=`, `<=`. Comparisons use the column's
inferred type, so `salary > 80000` is numeric, not alphabetical. Rows with an
empty value in the compared column are always excluded. Output is valid CSV.

### `stats` — numeric summary

```
python csvq.py stats sample.csv --col salary
```

```
count: 7
min: 69000
max: 132000
mean: 92500.00
median: 81000
```

Errors cleanly (exit 1, no stack trace) if the column isn't numeric.

### `group` — group and aggregate

```
python csvq.py group sample.csv --by department --agg salary:mean
```

Aggregations: `count`, `sum`, `mean`, `min`, `max`. `--agg` is repeatable.
Output is CSV sorted by the group column; aggregate columns are named
`<col>_<agg>`.

```
department,salary_mean
Engineering,128500.00
Marketing,70500.00
Sales,83166.67
```

### `sort` (stretch S2)

```
python csvq.py sort sample.csv --by salary --desc
```

Sorts by a column using its inferred type. **Empty values always go last**,
even with `--desc`.

### `--format table` (stretch S3)

`select`, `where`, `group`, and `sort` accept `--format table` to pretty-print
the output as an aligned text table (numeric columns right-aligned, everything
else left-aligned). Default is `--format csv`.

### Chaining via stdin (stretch S1)

A file argument of `-` reads from stdin, so commands compose:

```
python csvq.py where sample.csv "remote == true" | python csvq.py select - --cols name
```

### Multiple conditions (stretch S4)

`where` accepts several conditions joined with `and`:

```
python csvq.py where sample.csv "salary > 70000 and remote == true"
```

### `--help`

```
python csvq.py --help
python csvq.py <command> --help
```

## Errors

- User-facing errors (unknown column, bad condition, non-numeric stats column,
  missing file, empty file, bad aggregation) print `csvq: error: ...` to
  stderr and exit with code **1** — never a stack trace.
- argparse usage errors (unknown command/option, missing option value, bad
  `--format` choice) exit with code **2**.

## Tests

```
python -m unittest -v
```

44 tests cover every core feature (including the exact expected outputs from
the spec), all four stretch features, and error cases (bad column, missing
file, missing option value, bad operator, non-numeric stats, bad aggregation,
bad `--format` value).

## Assumptions

1. **Type inference** considers only non-empty values; a column is a type only
   if *every* non-empty value fits it. Precedence: `int` → `float` → `bool` →
   `date` → `string`. Dates must be exactly `YYYY-MM-DD`; booleans are
   `true`/`false` (case-insensitive). A column of only empty values is `string`.
2. **`where` comparisons** use the column's inferred type. String/`date`
   comparisons are case-sensitive lexicographic (ISO dates sort correctly).
   Booleans accept `true/false/t/f/yes/no/y/n/1/0` case-insensitively. Rows
   whose compared column is empty are excluded for every operator, including
   `!=`. A non-numeric literal on an `int`/`float` column (or a non-boolean
   literal on a `bool` column) is an error, not a silent mismatch.
3. **`where` condition syntax** is `<column> <op> <value>` with no spaces
   inside the column name; surrounding quotes on the value are stripped, so
   `name == "Bob Martinez"` works. `and` is the only boolean connective
   (case-insensitive); `or` is not supported.
4. **`stats`** counts non-empty values only; `mean` is rounded to 2 decimals;
   `median` is the standard middle value (average of the two middles for even
   counts). `min`/`max`/`median` print integers without a decimal point when
   they are whole numbers.
5. **`group`**: every aggregation ignores empty values — including `count`
   (so `salary:count` for Engineering is 2, not 3, because Frank's salary is
   empty). `mean` and `sum` are formatted with 2 decimals; `min`/`max` print
   whole numbers without decimals. Groups are sorted lexicographically by the
   group column (rows with an empty group key form their own group, sorted
   first). `count` works on any column type; the other aggregations require an
   `int`/`float` column.
6. **Output CSV** uses `\n` line endings and RFC 4180 quoting (embedded
   quotes/commas are re-quoted correctly). Column order in `where`/`group`
   output preserves the input order.
7. **`--format table`** prints raw values (no CSV quoting), pads columns to
   the widest cell, right-aligns columns whose non-empty values are all
   numeric, and strips trailing whitespace on each line.
8. **stdin (`-`)** is read as UTF-8 text; an empty stdin is reported as a
   clean error ("is empty; expected a header row"), exit 1.
9. **Exit codes:** 0 success, 1 runtime/user error, 2 usage error (argparse).
