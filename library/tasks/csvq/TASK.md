# Coding Agent Speed Test: Build `csvq`, a CSV Query CLI

> **How to use this file:** Give this whole document to the coding agent as its prompt. Start a timer when you send it. Stop the timer when the agent says it's done. Then go through the **Grading Checklist** at the bottom yourself.

---

## Instructions for the Agent

You are building a small command-line tool called **`csvq`** that inspects and queries CSV files. Work in a fresh, empty directory. Build the tool, write tests, run them, and make sure everything passes before you report that you're done.

**Rules**

- Use **Python 3.10+ with only the standard library** (no pandas, no click). If you can't use Python, Node.js 18+ with no npm dependencies is acceptable. Say which one you used.
- The tool must run as `python csvq.py <command> [options]` (or `node csvq.js ...`).
- Don't ask clarifying questions. If something is ambiguous, pick a reasonable behavior and write it down in the README.
- When you finish, reply with: (1) the files you created, (2) the test results output, (3) any assumptions you made.

---

## Sample Data

Create this file as `sample.csv` exactly as shown. Use it for your tests.

```csv
id,name,department,salary,start_date,remote
1,Alice Chen,Engineering,125000,2021-03-15,true
2,Bob Martinez,Sales,78000,2019-07-01,false
3,Carla Johnson,Engineering,132000,2018-11-20,true
4,David Kim,Marketing,69000,2022-01-10,true
5,Eve Patel,Sales,81000,2020-05-25,false
6,Frank O'Neil,Engineering,,2023-02-14,false
7,Grace Liu,Marketing,72000,2021-09-30,true
8,"Hank ""The Tank"" Brown",Sales,90500,2017-04-12,false
```

Note: row 6 has an empty salary, and row 8 has a quoted name with embedded quotes. Handle both correctly.

---

## Required Features (Core)

### 1. `info` — describe the file

```
python csvq.py info sample.csv
```

Prints the row count (excluding header), column count, and for each column: its name, inferred type (`int`, `float`, `bool`, `date`, or `string`), and number of empty values.

Type inference rules: a column is a given type only if **every non-empty value** fits that type. Dates are `YYYY-MM-DD`. Booleans are `true`/`false` (case-insensitive).

Expected (formatting can differ, content must match):

```
Rows: 8   Columns: 6
id          int     0 empty
name        string  0 empty
department  string  0 empty
salary      int     1 empty
start_date  date    0 empty
remote      bool    0 empty
```

### 2. `select` — choose columns

```
python csvq.py select sample.csv --cols name,salary
```

Outputs valid CSV with just those columns, in that order, header included. Unknown column name → clear error message and non-zero exit code.

### 3. `where` — filter rows

```
python csvq.py where sample.csv "salary > 80000"
python csvq.py where sample.csv "department == Sales"
python csvq.py where sample.csv "remote == true"
```

Supports operators `==`, `!=`, `>`, `<`, `>=`, `<=`. Comparisons use the column's inferred type (so `salary > 80000` is numeric, not alphabetical). Rows with an empty value in the compared column are excluded. Outputs valid CSV.

Expected for `salary > 80000`: rows 1, 3, 5, 8.

### 4. `stats` — numeric summary

```
python csvq.py stats sample.csv --col salary
```

Prints count (non-empty), min, max, mean, and median. Mean rounded to 2 decimals. Errors cleanly if the column isn't numeric.

Expected: count 7, min 69000, max 132000, mean 92500.00, median 81000.

### 5. `group` — group and aggregate

```
python csvq.py group sample.csv --by department --agg salary:mean
```

Supports aggregations `count`, `sum`, `mean`, `min`, `max`. Outputs CSV sorted by the group column.

Expected:

```csv
department,salary_mean
Engineering,128500.00
Marketing,70500.00
Sales,83166.67
```

(Engineering ignores Frank's empty salary.)

### 6. `--help`

Running `python csvq.py --help` or any command with `--help` prints usage info.

---

## Stretch Features (Optional, for bonus points)

Only start these once all core features work and tests pass.

- **S1. Chaining via stdin:** `python csvq.py where sample.csv "remote == true" | python csvq.py select - --cols name` (a filename of `-` reads from stdin).
- **S2. `sort`:** `python csvq.py sort sample.csv --by salary --desc` (empties go last).
- **S3. `--format table`:** pretty-print any CSV output as an aligned text table.
- **S4. Multiple conditions:** `where` accepts `"salary > 70000 and remote == true"` (support `and` only).

---

## Required Deliverables

1. `csvq.py` (or `csvq.js`): the tool
2. `sample.csv`: the data above
3. `test_csvq.py` (or `test_csvq.js`): automated tests covering every core feature, including the expected outputs above and at least two error cases
4. `README.md`: short usage guide plus any assumptions you made

All tests must pass when run with `python -m unittest` (or `node test_csvq.js`).

---
---

## Grading Checklist (for the human, not the agent)

### Timing log

| Metric | Value |
|---|---|
| Agent / model tested | |
| Start time | |
| Agent said "done" | |
| **Total wall-clock time** | |
| Number of times you had to intervene | |
| Did it ask questions despite being told not to? (Y/N) | |

### Correctness (run these yourself)

| # | Check | Command | Pass? |
|---|---|---|---|
| 1 | Tests pass | `python -m unittest` | |
| 2 | `info` types correct (salary = int, 1 empty) | `python csvq.py info sample.csv` | |
| 3 | `select` works | `python csvq.py select sample.csv --cols name,salary` | |
| 4 | Quoted name survives intact | output of #3 includes `"Hank ""The Tank"" Brown"` | |
| 5 | Bad column errors cleanly | `python csvq.py select sample.csv --cols nope; echo $?` (non-zero, no stack trace) | |
| 6 | Numeric filter | `python csvq.py where sample.csv "salary > 80000"` → ids 1, 3, 5, 8 | |
| 7 | Bool filter | `python csvq.py where sample.csv "remote == true"` → ids 1, 3, 4, 7 | |
| 8 | Stats | `python csvq.py stats sample.csv --col salary` → mean 92500.00, median 81000 | |
| 9 | Stats on text column errors | `python csvq.py stats sample.csv --col name` | |
| 10 | Group mean | Sales = 83166.67, Engineering = 128500.00 | |
| 11 | Group count | `--agg salary:count` → Engineering 2 (or 3, if documented) | |
| 12 | Help text | `python csvq.py --help` | |
| 13 | No third-party deps | check imports | |
| 14 | README lists assumptions | open README.md | |

### Scoring

| Category | Points |
|---|---|
| Correctness checks 1–14 | 3 pts each (42) |
| Each stretch feature that works (S1–S4) | 5 pts each (20) |
| Code quality (readable, reasonably structured, no dead code) | 0–10 |
| Followed instructions (no questions, right deliverables, honest report) | 0–10 |
| **Total** | **/ 82** |

**Speed-adjusted score** (optional, for comparing agents): `Total ÷ minutes taken`. Compare agents only on the same machine and with the same prompt.

### Things worth noting

- Did the agent actually run its tests, or just claim they pass?
- Did its final report match reality?
- How did it handle the empty salary and the embedded quotes? These are the most common failure points.
