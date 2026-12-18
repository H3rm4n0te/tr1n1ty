#!/usr/bin/env python3
"""tabfmt.py - pure-Python drop-in replacement for bin/tabfmt."""
import functools
import os
import re
import sys

USAGE = "usage: tabfmt [OPTIONS] [FILE...]\n"
HELP = (
    "usage: tabfmt [OPTIONS] [FILE...]\n"
    "Print tabular data as an aligned table.\n"
    "\n"
    "  -d, --delim CHAR      split fields on CHAR (default: runs of blanks)\n"
    "  -H, --no-header       input has no header row\n"
    "  -c, --columns LIST    columns to show (names, indexes, ranges)\n"
    "  -s, --sort KEYS       sort rows by KEYS (COL[:FLAGS], flags n r v)\n"
    "  -w, --max-width N     truncate cells wider than N\n"
    "  -S, --sep STR         column separator (default: two spaces)\n"
    "  -r, --rule            underline the header\n"
    "      --sum             add a SUM footer row\n"
    "      --avg             add an AVG footer row\n"
    "  -h, --help            show this help\n"
)

NUM_RE = re.compile(r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)\Z")
DIGITS_RE = re.compile(r"[0-9]+\Z")
RANGE_RE = re.compile(r"([0-9]+)-([0-9]*)\Z")
CHUNK_RE = re.compile(r"[0-9]+|[^0-9]+")

ZERO = ((0x0300, 0x036F), (0x200B, 0x200F), (0xFE00, 0xFE0F))
WIDE = ((0x1100, 0x115F), (0x2E80, 0x303E), (0x3041, 0x33FF), (0x3400, 0x4DBF), (0x4E00, 0x9FFF),
        (0xA000, 0xA4CF), (0xAC00, 0xD7A3), (0xF900, 0xFAFF), (0xFE30, 0xFE4F), (0xFF00, 0xFF60),
        (0xFFE0, 0xFFE6), (0x1F300, 0x1F64F), (0x1F900, 0x1F9FF), (0x20000, 0x3FFFD))


class Exit(Exception):
    def __init__(self, code):
        self.code = code


def die(msg, code, usage=False):
    sys.stderr.write("tabfmt: " + msg + "\n" + (USAGE if usage else ""))
    raise Exit(code)


def cw(ch):
    cp = ord(ch)
    for a, b in ZERO:
        if a <= cp <= b:
            return 0
    for a, b in WIDE:
        if a <= cp <= b:
            return 2
    return 1


def width(s):
    return sum(cw(ch) for ch in s)


def truncate(s, maxw):
    if maxw <= 0 or width(s) <= maxw:
        return s
    out, w = [], 0
    for ch in s:
        c = cw(ch)
        if w + c > maxw - 1:
            break
        out.append(ch)
        w += c
    return "".join(out) + "…"


def numeric(s):
    """Return number of decimals if s is numeric, else None."""
    m = NUM_RE.match(s)
    if not m:
        return None
    return len(s.split(".", 1)[1]) if "." in s else 0


def split_line(line, delim):
    if delim is None:
        return [f for f in re.split(r"[ \t]+", line) if f]
    cells, i, n = [], 0, len(line)
    while True:
        if delim != " ":
            while i < n and line[i] == " ":
                i += 1
        buf = []
        if i < n and line[i] == '"':
            i += 1
            while True:
                if i >= n:
                    return None
                if line[i] == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        buf.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                buf.append(line[i])
                i += 1
        st = i
        while i < n and line[i] != delim:
            i += 1
        buf.append(line[st:i].rstrip(" "))
        cells.append("".join(buf))
        if i < n and line[i] == delim:
            i += 1
            continue
        return cells


def natcmp(a, b):
    ca, cb = CHUNK_RE.findall(a), CHUNK_RE.findall(b)
    for x, y in zip(ca, cb):
        if x[0].isdigit() and y[0].isdigit() and x[0] in "0123456789" and y[0] in "0123456789":
            xs, ys = x.lstrip("0"), y.lstrip("0")
            if len(xs) != len(ys):
                return -1 if len(xs) < len(ys) else 1
            if xs != ys:
                return -1 if xs < ys else 1
        elif x != y:
            return -1 if x < y else 1
    if len(ca) != len(cb):
        return -1 if len(ca) < len(cb) else 1
    return (a > b) - (a < b)


def main(argv):
    opts = {"delim": None, "noheader": False, "columns": None, "keys": None, "width": 0, "sep": "  ",
            "rule": False, "sum": False, "avg": False}
    files, dashdash, i = [], False, 0
    longs = {"--delim": "d", "--columns": "c", "--sort": "s", "--max-width": "w", "--sep": "S",
             "--no-header": "H", "--rule": "r", "--sum": "sum", "--avg": "avg", "--help": "h"}
    while i < len(argv):
        a = argv[i]
        i += 1
        if dashdash or not a.startswith("-") or a == "-":
            files.append(a)
            continue
        if a == "--":
            dashdash = True
            continue
        val = None
        if a.startswith("--"):
            name, eq, v = a.partition("=")
            which = longs.get(name)
            if which is None:
                die(f"unknown option '{a}'", 2, True)
            if which in "dcswS" and len(which) == 1:
                if eq:
                    val = v
                elif i < len(argv):
                    val = argv[i]
                    i += 1
                else:
                    die(f"option '{a}' requires an argument", 2, True)
            elif eq:
                die(f"unknown option '{a}'", 2, True)
        else:
            c = a[1]
            if c in "dcswS":
                which = c
                if len(a) > 2:
                    val = a[2:]
                elif i < len(argv):
                    val = argv[i]
                    i += 1
                else:
                    die(f"option '{a}' requires an argument", 2, True)
            elif c in "Hrh" and len(a) == 2:
                which = c
            else:
                die(f"unknown option '{a}'", 2, True)
        if which == "d":
            if val == "\\t":
                opts["delim"] = "\t"
            elif len(os.fsencode(val)) != 1:
                die("delimiter must be a single character", 2)
            else:
                opts["delim"] = val
        elif which == "c":
            opts["columns"] = val
        elif which == "s":
            opts["keys"] = parse_keys(val)
        elif which == "w":
            if not DIGITS_RE.match(val) or not 1 <= int(val) <= 1000:
                die(f"invalid width '{val}'", 2)
            opts["width"] = int(val)
        elif which == "S":
            opts["sep"] = val
        elif which == "H":
            opts["noheader"] = True
        elif which == "r":
            opts["rule"] = True
        elif which == "sum":
            opts["sum"] = True
        elif which == "avg":
            opts["avg"] = True
        elif which == "h":
            sys.stdout.write(HELP)
            return 0
    if not files:
        files = ["-"]

    header, rows = None, []
    for f in files:
        if f == "-":
            data, shown = sys.stdin.buffer.read(), "<stdin>"
        else:
            try:
                with open(f, "rb") as fh:
                    data = fh.read()
            except OSError as e:
                die(f"cannot open '{f}': {e.strerror}", 1)
            shown = f
        text = data.decode("utf-8", "replace")
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        first = True
        for no, line in enumerate(lines, 1):
            if line.endswith("\r"):
                line = line[:-1]
            if not line:
                continue
            cells = split_line(line, opts["delim"])
            if cells is None:
                die(f"{shown}:{no}: unterminated quote", 1)
            if not cells:
                continue
            if first and not opts["noheader"]:
                if header is None:
                    header = cells
            else:
                rows.append(cells)
            first = False

    ncols = max([len(header) if header else 0] + [len(r) for r in rows])
    names = [header[j] if header and j < len(header) else str(j + 1) for j in range(ncols)]

    def resolve(s):
        if DIGITS_RE.match(s):
            v = int(s)
            if 1 <= v <= ncols:
                return v - 1
        elif s in names:
            return names.index(s)
        die(f"unknown column '{s}'", 2)

    if opts["columns"] is not None:
        sel = []
        for item in opts["columns"].split(","):
            m = RANGE_RE.match(item)
            if m:
                a = int(m.group(1))
                b = int(m.group(2)) if m.group(2) else ncols
                if not (1 <= a <= ncols and 1 <= b <= ncols):
                    die(f"unknown column '{item}'", 2)
                sel += list(range(a - 1, b)) if a <= b else list(range(a - 1, b - 2, -1))
            else:
                sel.append(resolve(item))
    else:
        sel = list(range(ncols))
    keys = [(resolve(col), num, rev, nat) for col, num, rev, nat in (opts["keys"] or [])]

    if header is None and not rows:
        return 0

    def cell(r, j):
        return r[j] if j < len(r) else ""

    if keys:
        def cmp(x, y):
            for col, num, rev, nat in keys:
                a, b = cell(x, col), cell(y, col)
                if num:
                    na, nb = numeric(a) is not None, numeric(b) is not None
                    if not na and not nb:
                        c = 0
                    elif not na:
                        c = -1
                    elif not nb:
                        c = 1
                    else:
                        fa, fb = float(a), float(b)
                        c = (fa > fb) - (fa < fb)
                elif nat:
                    c = natcmp(a, b)
                else:
                    c = (a > b) - (a < b)
                if rev:
                    c = -c
                if c:
                    return c
            return 0
        rows.sort(key=functools.cmp_to_key(cmp))

    isnum = []
    for j in sel:
        vals = [cell(r, j) for r in rows if cell(r, j)]
        isnum.append(bool(vals) and all(numeric(v) is not None for v in vals))

    foot = []
    for kind in (["SUM"] if opts["sum"] else []) + (["AVG"] if opts["avg"] else []):
        frow = []
        for k, j in enumerate(sel):
            if not isnum[k]:
                frow.append("")
                continue
            total, cnt, maxdec = 0.0, 0, 0
            for r in rows:
                v = cell(r, j)
                if not v:
                    continue
                maxdec = max(maxdec, numeric(v))
                total += float(v)
                cnt += 1
            frow.append("%.*f" % (maxdec + 2, total / cnt) if kind == "AVG" else "%.*f" % (maxdec, total))
        if sel and not isnum[0]:
            frow[0] = kind
        foot.append(frow)

    w = opts["width"]
    grid = []
    if not opts["noheader"]:
        grid.append([truncate(names[j], w) for j in sel])
    grid += [[truncate(cell(r, j), w) for j in sel] for r in rows]
    nbody = len(grid)
    grid += [[truncate(c, w) for c in fr] for fr in foot]
    wd = [max(width(line[k]) for line in grid) for k in range(len(sel))]
    sep = opts["sep"]

    out = []

    def rule():
        out.append(sep.join("-" * x for x in wd).rstrip(" "))

    for l, line in enumerate(grid):
        if l == nbody and foot:
            rule()
        parts = []
        for k, c in enumerate(line):
            pad = " " * (wd[k] - width(c))
            parts.append(pad + c if isnum[k] else c + pad)
        out.append(sep.join(parts).rstrip(" "))
        if l == 0 and not opts["noheader"] and opts["rule"]:
            rule()
    sys.stdout.buffer.write("".join(x + "\n" for x in out).encode("utf-8", "surrogateescape"))
    return 0


def parse_keys(spec):
    keys = []
    for item in spec.split(","):
        col, colon, flags = item.rpartition(":")
        if not colon:
            col, flags = item, ""
        elif not flags:
            die(f"bad sort key '{item}'", 2)
        num = rev = nat = False
        for f in flags:
            if f == "n" and not num:
                num = True
            elif f == "r" and not rev:
                rev = True
            elif f == "v" and not nat:
                nat = True
            else:
                die(f"bad sort key '{item}'", 2)
        if (num and nat) or not col:
            die(f"bad sort key '{item}'", 2)
        keys.append((col, num, rev, nat))
    return keys


if __name__ == "__main__":
    try:
        code = main(sys.argv[1:])
    except Exit as e:
        code = e.code
    sys.stdout.flush()
    sys.exit(code)
