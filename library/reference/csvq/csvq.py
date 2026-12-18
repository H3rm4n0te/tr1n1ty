#!/usr/bin/env python3
"""csvq - a tiny CSV query tool built only on the Python standard library.

Usage: python csvq.py <command> [options]
Commands: info, select, where, stats, group, sort
A file argument of "-" reads from stdin (enables piping between commands).
"""

from __future__ import annotations

import argparse
import csv
import datetime
import re
import statistics
import sys

INT, FLOAT, BOOL, DATE, STRING = "int", "float", "bool", "date", "string"
NUMERIC = (INT, FLOAT)
OPERATORS = ("==", "!=", ">=", "<=", ">", "<")
AGGREGATIONS = ("count", "sum", "mean", "min", "max")


class CsvqError(Exception):
    """User-facing error: printed as 'csvq: error: ...', exit code 1."""


# --------------------------------------------------------------------------
# Type inference
# --------------------------------------------------------------------------

_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TRUE = {"true", "t", "yes", "y", "1"}
_FALSE = {"false", "f", "no", "n", "0"}


def _is_int(s: str) -> bool:
    return _INT_RE.match(s) is not None


def _is_float(s: str) -> bool:
    return _FLOAT_RE.match(s) is not None


def _is_bool(s: str) -> bool:
    return s.strip().lower() in ("true", "false")


def _is_date(s: str) -> bool:
    if not _DATE_RE.match(s):
        return False
    try:
        datetime.datetime.strptime(s, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def infer_type(rows: list[dict], col: str) -> str:
    """A column is a type only if EVERY non-empty value fits that type."""
    values = [row[col] for row in rows if row[col] != ""]
    if not values:
        return STRING
    if all(_is_int(v) for v in values):
        return INT
    if all(_is_float(v) for v in values):
        return FLOAT
    if all(_is_bool(v) for v in values):
        return BOOL
    if all(_is_date(v) for v in values):
        return DATE
    return STRING


def parse_bool(value: str) -> bool:
    v = value.strip().lower()
    if v in _TRUE:
        return True
    if v in _FALSE:
        return False
    raise CsvqError(f"{value!r} is not a boolean (expected true/false)")


def to_number(value: str, col: str) -> float:
    try:
        return float(value)
    except ValueError:
        raise CsvqError(f"cannot interpret {value!r} as a number (column '{col}')")


def fmt_number(value: float) -> str:
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return str(value)


# --------------------------------------------------------------------------
# Loading / emitting
# --------------------------------------------------------------------------

class Table:
    def __init__(self, path: str):
        self.header, self.rows = _read_csv(path)
        self.types = {col: infer_type(self.rows, col) for col in self.header}
        self.empties = {col: sum(1 for r in self.rows if r[col] == "")
                        for col in self.header}


def _read_csv(path: str):
    if path == "-":
        stream, close = sys.stdin, False
    else:
        try:
            stream = open(path, "r", newline="", encoding="utf-8")
            close = True
        except FileNotFoundError:
            raise CsvqError(f"file not found: {path!r}")
        except OSError as exc:
            raise CsvqError(f"cannot open {path!r}: {exc.strerror or exc}")
    try:
        reader = csv.DictReader(stream)
        header = reader.fieldnames
        if header is None:
            raise CsvqError(f"{path!r} is empty; expected a header row")
        rows = [{col: (raw.get(col) or "") for col in header} for raw in reader]
    except csv.Error as exc:
        raise CsvqError(f"invalid CSV in {path!r}: {exc}")
    finally:
        if close:
            stream.close()
    return header, rows


def check_column(name: str, header: list[str]) -> str:
    if name not in header:
        raise CsvqError(f"unknown column {name!r}; available: {', '.join(header)}")
    return name


def emit(rows: list[dict], columns: list[str], fmt: str) -> None:
    if fmt == "table":
        _print_table(rows, columns)
        return
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([row.get(col, "") for col in columns])


def _print_table(rows: list[dict], columns: list[str]) -> None:
    grid = [[row.get(col, "") for col in columns] for row in rows]
    widths = [len(c) for c in columns]
    for line in grid:
        for j, val in enumerate(line):
            widths[j] = max(widths[j], len(val))
    right = []
    for j in range(len(columns)):
        vals = [line[j] for line in grid if line[j] != ""]
        right.append(bool(vals) and all(_is_float(v) or _is_int(v) for v in vals))

    def line_out(cells):
        parts = [v.rjust(w) if right[j] else v.ljust(w)
                 for j, (v, w) in enumerate(zip(cells, widths))]
        return "  ".join(parts).rstrip()

    print(line_out(columns))
    for line in grid:
        print(line_out(line))


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def cmd_info(args) -> int:
    table = Table(args.file)
    print(f"Rows: {len(table.rows)}   Columns: {len(table.header)}")
    for col in table.header:
        print(f"{col:<12}{table.types[col]:<8}{table.empties[col]} empty")
    return 0


def cmd_select(args) -> int:
    table = Table(args.file)
    cols = [c.strip() for c in args.cols.split(",")]
    for col in cols:
        if not col:
            raise CsvqError("--cols must be a comma-separated list of column names")
        check_column(col, table.header)
    emit(table.rows, cols, args.format)
    return 0


def cmd_where(args) -> int:
    table = Table(args.file)
    predicates = []
    for chunk in re.split(r"\s+and\s+", args.condition, flags=re.IGNORECASE):
        if not chunk.strip():
            raise CsvqError("empty condition in 'and' expression")
        match = re.match(r"^\s*([^\s=!<>]+)\s*(==|!=|>=|<=|>|<)\s*(.*?)\s*$", chunk)
        if not match:
            raise CsvqError(
                f"invalid condition: {chunk.strip()!r}; expected "
                f"<column> <operator> <value> with operators: {' '.join(OPERATORS)}")
        col = check_column(match.group(1), table.header)
        predicates.append((col, match.group(2), _unquote(match.group(3)),
                           table.types[col]))
    matched = [row for row in table.rows if all(_test(row, p) for p in predicates)]
    emit(matched, table.header, args.format)
    return 0


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _test(row: dict, predicate) -> bool:
    col, op, literal, type_ = predicate
    raw = row[col]
    if raw == "":
        return False  # rows with an empty value in the compared column are excluded
    if type_ in NUMERIC:
        left, right = to_number(raw, col), to_number(literal, col)
    elif type_ == BOOL:
        left, right = parse_bool(raw), parse_bool(literal)
    else:
        left, right = raw, literal
    if op == "==":
        return left == right
    if op == "!=":
        return left != right
    if op == ">":
        return left > right
    if op == "<":
        return left < right
    if op == ">=":
        return left >= right
    return left <= right


def cmd_stats(args) -> int:
    table = Table(args.file)
    col = check_column(args.col, table.header)
    type_ = table.types[col]
    if type_ not in NUMERIC:
        raise CsvqError(f"column {col!r} is not numeric (type: {type_}); "
                        f"stats requires an int or float column")
    values = [to_number(row[col], col) for row in table.rows if row[col] != ""]
    if not values:
        raise CsvqError(f"column {col!r} has no values")
    print(f"count: {len(values)}")
    print(f"min: {fmt_number(min(values))}")
    print(f"max: {fmt_number(max(values))}")
    print(f"mean: {statistics.fmean(values):.2f}")
    print(f"median: {fmt_number(statistics.median(values))}")
    return 0


def cmd_group(args) -> int:
    table = Table(args.file)
    by = check_column(args.by, table.header)
    aggs = _parse_aggs(args.agg, table)
    groups: dict[str, list[dict]] = {}
    for row in table.rows:
        groups.setdefault(row[by], []).append(row)
    out_cols = [by] + [f"{col}_{fn}" for col, fn, _ in aggs]
    out_rows = []
    for key in sorted(groups):
        members = groups[key]
        line = {by: key}
        for col, fn, _ in aggs:
            nonempty = [row[col] for row in members if row[col] != ""]
            if fn == "count":
                line[f"{col}_{fn}"] = str(len(nonempty))
            else:
                values = [to_number(v, col) for v in nonempty]
                line[f"{col}_{fn}"] = _agg_value(fn, values)
        out_rows.append(line)
    emit(out_rows, out_cols, args.format)
    return 0


def _parse_aggs(specs: list[str], table: Table):
    aggs = []
    for spec in specs:
        if spec.count(":") != 1:
            raise CsvqError(f"invalid aggregation {spec!r}; expected "
                            f"<column>:<agg> where agg is one of "
                            f"{', '.join(AGGREGATIONS)}")
        col, fn = spec.split(":")
        col = check_column(col, table.header)
        if fn not in AGGREGATIONS:
            raise CsvqError(f"unknown aggregation {fn!r}; expected one of "
                            f"{', '.join(AGGREGATIONS)}")
        if fn != "count" and table.types[col] not in NUMERIC:
            raise CsvqError(f"aggregation {fn!r} requires a numeric column, "
                            f"but '{col}' is {table.types[col]}")
        aggs.append((col, fn, table.types[col]))
    return aggs


def _agg_value(fn: str, values: list[float]) -> str:
    if not values:
        return ""
    if fn == "sum":
        return f"{sum(values):.2f}"
    if fn == "mean":
        return f"{statistics.fmean(values):.2f}"
    if fn == "min":
        return fmt_number(min(values))
    return fmt_number(max(values))


def cmd_sort(args) -> int:
    table = Table(args.file)
    col = check_column(args.by, table.header)
    type_ = table.types[col]
    filled, empties = [], []
    for row in table.rows:
        (filled if row[col] != "" else empties).append(row)

    def key(row):
        v = row[col]
        if type_ in NUMERIC:
            return to_number(v, col)
        if type_ == BOOL:
            return 1.0 if parse_bool(v) else 0.0
        return v

    filled.sort(key=key, reverse=args.desc)  # stable; empties always stay last
    emit(filled + empties, table.header, args.format)
    return 0


COMMANDS = {
    "info": cmd_info,
    "select": cmd_select,
    "where": cmd_where,
    "stats": cmd_stats,
    "group": cmd_group,
    "sort": cmd_sort,
}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="csvq.py",
        description="csvq - inspect and query CSV files (stdlib only). "
                    "Use '-' as the file to read from stdin.")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    def add(name, fn, help_text):
        p = sub.add_parser(name, help=help_text, description=help_text)
        p.add_argument("file", help="CSV file to read ('-' for stdin)")
        return p

    add("info", cmd_info, "describe the file: row count, column count, "
                          "per-column type and empty count")
    p = add("select", cmd_select, "output only the given columns, in order")
    p.add_argument("--cols", required=True,
                   help="comma-separated column names, e.g. name,salary")
    p.add_argument("--format", choices=("csv", "table"), default="csv",
                   help="output format (default: csv)")
    p = add("where", cmd_where, "filter rows by a condition")
    p.add_argument("condition",
                   help='e.g. "salary > 80000", "department == Sales", '
                        '"salary > 70000 and remote == true"')
    p.add_argument("--format", choices=("csv", "table"), default="csv",
                   help="output format (default: csv)")
    p = add("stats", cmd_stats, "numeric summary: count, min, max, mean, median")
    p.add_argument("--col", required=True, help="numeric column to summarize")
    p = add("group", cmd_group, "group rows and aggregate a column")
    p.add_argument("--by", required=True, help="column to group by")
    p.add_argument("--agg", required=True, action="append", metavar="COL:AGG",
                   help=f"aggregation, one of {', '.join(AGGREGATIONS)}; "
                        "repeatable")
    p.add_argument("--format", choices=("csv", "table"), default="csv",
                   help="output format (default: csv)")
    p = add("sort", cmd_sort, "sort rows by a column (empty values go last)")
    p.add_argument("--by", required=True, help="column to sort by")
    p.add_argument("--desc", action="store_true", help="sort descending")
    p.add_argument("--format", choices=("csv", "table"), default="csv",
                   help="output format (default: csv)")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except CsvqError as exc:
        print(f"csvq: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
