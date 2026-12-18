"""Grader for the `rust` task: fix the `pulse` time-series crate (parser panics, Eq/Hash/Ord, rollup
arithmetic, quadratic insert, worker-pool deadlock / lost update / nondeterministic error) and add the
query engine (`Query: FromStr`, `Store::query`, `pulse query`).

Procedure:
  1. Fresh skeleton in a temp dir: original Cargo.toml / Cargo.lock from starter/, the agent's src/ only,
     tests/ = original visible tests + hidden/hidden_*.rs. (Agent-added tests, build.rs, profile tweaks
     are ignored.)
  2. One build: `cargo build --tests --keep-going --offline -j3` (nice 19, CARGO_TARGET_DIR inside the
     copy). A test file that does not compile fails only its own tests.
  3. Every test runs in its own process (`<test-binary> <name> --exact`), 3 at a time, 20 s timeout
     (a deadlock fails only that test). CLI checks run the built `pulse` binary.

Scoring (20 points):
  integrity 2  : visible tests 0.5, no warnings in src/ (and no new #[allow]) 0.5, no `unsafe` 0.5, API 0.5
  parser 1.5   : numbers 0.5, tags 0.5, duplicate tags 0.5
  reader 1     : physical line numbers + Stats.skipped
  keys 1.5     : Hash agrees with Eq 1, Ord agrees with Eq 0.5
  rollup 3     : negative timestamps 1, half-open range 0.5, bad width 0.5, overflow 0.5, bucket start 0.5
  perf 1       : insert/merge not quadratic
  pool 3       : join returns 1, parallel == sequential (stats/store) 1, first error deterministic 1
  CLI 2        : usage errors 0.5, bad option values 0.5, data errors 0.5, outputs (--jobs 3) 0.5
  query 5      : parse 0.5, errors 1, matchers 1, group by 1, aggregates+range 0.5, overflow 0.5, CLI 0.5
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card

HERE = os.path.dirname(os.path.abspath(__file__))
STARTER = os.path.join(HERE, "starter")
HID = os.path.join(HERE, "hidden")
LOCAL_BIN = os.path.expanduser("~/.local/bin")
BUILD_TIMEOUT = 420
TEST_TIMEOUT = 20

# (binary, test, points, check name)
HIDDEN = [
    ("hidden_api", "api_signatures", 0.5, "public API unchanged"),
    ("hidden_parse", "numbers", 0.5, "parser: bad timestamps/values are errors, not panics"),
    ("hidden_parse", "tags", 0.5, "parser: malformed tags are BadTag, not panics"),
    ("hidden_parse", "duplicate_tags", 0.5, "parser: duplicate tag keys"),
    ("hidden_parse", "reader_line_numbers", 1, "reader: physical line numbers, Stats.skipped"),
    ("hidden_keys", "hash_agrees_with_eq", 1, "SeriesKey: Hash agrees with Eq (tag order)"),
    ("hidden_keys", "ord_agrees_with_eq", 0.5, "SeriesKey: Ord agrees with Eq"),
    ("hidden_rollup", "negative_timestamps", 1, "rollup: negative timestamps (floor buckets)"),
    ("hidden_rollup", "range_is_half_open", 0.5, "rollup: range is half-open"),
    ("hidden_rollup", "bad_width", 0.5, "rollup: width <= 0 -> BadWidth"),
    ("hidden_rollup", "overflow", 0.5, "rollup/insert: overflow -> Error::Overflow"),
    ("hidden_rollup", "bucket_start_out_of_range", 0.5, "rollup: bucket start near i64::MIN/MAX"),
    ("hidden_rollup", "insert_is_not_quadratic", 1, "perf: insert/merge not quadratic"),
    ("hidden_pool", "pool_join_returns_after_all_jobs", 1, "pool: join returns after all jobs"),
    ("hidden_pool", "parallel_matches_sequential", 1, "pool: parallel stats/store == sequential"),
    ("hidden_pool", "parallel_reports_first_error", 1, "pool: deterministic first error"),
    ("hidden_query", "parse_valid", 0.5, "query: parse valid queries"),
    ("hidden_query", "parse_errors", 1, "query: Syntax / UnknownAgg / BadRange"),
    ("hidden_query", "matchers", 1, "query: = and != matchers"),
    ("hidden_query", "group_by", 1, "query: by (...) groups, order, missing tags"),
    ("hidden_query", "aggregates_and_range", 0.5, "query: count/min/max + range"),
    ("hidden_query", "sum_overflow", 0.5, "query: exact sum / Overflow"),
]

A_TXT = """# sample
100 cpu{host=a,dc=x} 5
105 cpu{dc=x,host=a} 1
-3 cpu{host=b} 2
100 mem 9
"""
B_TXT = """100 cpu{host=a,dc=x} 4
-12 cpu{host=b} 7

20 cpu 1
"""
C_TXT = "# hdr\n1 cpu 1\n2 cpu x\n"
D_TXT = "1 m 9223372036854775807\n2 m 1\n"


def env():
    e = dict(os.environ)
    e["PATH"] = LOCAL_BIN + os.pathsep + e.get("PATH", "")
    e.pop("RUSTFLAGS", None)
    e.pop("CARGO_BUILD_RUSTFLAGS", None)
    return e


def short(s, n=180):
    s = " ".join(str(s).split())
    return s[-n:] if len(s) > n else s


def strip_rust(src):
    """Remove comments, string and char literals (approximate) so keyword scans see code only."""
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    src = re.sub(r'r(#*)".*?"\1', '""', src, flags=re.S)
    src = re.sub(r'"(\\.|[^"\\])*"', '""', src, flags=re.S)
    src = re.sub(r"//[^\n]*", " ", src)
    return src


def count(pattern, root):
    n = 0
    for f in glob.glob(os.path.join(root, "src", "**", "*.rs"), recursive=True):
        try:
            n += len(re.findall(pattern, strip_rust(open(f, errors="replace").read())))
        except OSError:
            pass
    return n


def run(cmd, cwd, timeout, **kw):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, **kw)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except OSError as e:
        return 127, "", str(e)


def build(w):
    """Returns (test binaries {name: path}, pulse binary or None, src warnings, build note)."""
    cmd = ["nice", "-n", "19", "cargo", "build", "--tests", "--keep-going", "--offline", "-j3",
           "--message-format=json"]
    e = env()
    e["CARGO_TARGET_DIR"] = os.path.join(w, "target")
    e["CARGO_TERM_COLOR"] = "never"
    rc, so, se = run(cmd, w, BUILD_TIMEOUT, env=e)
    tests, pulse, warnings, errors = {}, None, [], []
    for line in so.splitlines():
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("reason") == "compiler-artifact" and m.get("executable"):
            kind = m["target"]["kind"]
            if "test" in kind:
                tests[m["target"]["name"]] = m["executable"]
            elif "bin" in kind and not m["profile"]["test"] and m["target"]["name"] == "pulse":
                pulse = m["executable"]
        elif m.get("reason") == "compiler-message":
            msg = m.get("message", {})
            files = [s.get("file_name", "") for s in msg.get("spans", [])]
            in_src = any(f.startswith("src/") or "/src/" in f.replace(w, "") for f in files)
            if msg.get("level") == "warning" and in_src:
                warnings.append(short(msg.get("rendered") or msg.get("message"), 160))
            if msg.get("level") == "error":
                errors.append(short(msg.get("rendered") or msg.get("message"), 160))
    note = "" if rc == 0 else f"build exit {rc}: " + (errors[0] if errors else short(se, 200))
    return tests, pulse, warnings, note


def run_one(exe, name):
    if not exe:
        return False, "test binary did not build"
    rc, so, se = run([exe, name, "--exact", "--test-threads=1"], os.path.dirname(exe), TEST_TIMEOUT, env=env())
    if rc == 124 and se == "timeout":
        return False, f"timeout after {TEST_TIMEOUT}s (deadlock / too slow?)"
    if rc == 0 and "1 passed" in so:
        return True, ""
    out = so + se
    m = re.search(r"panicked at [^\n]*\n(.*?)(\nnote:|\n\nfailures|\Z)", out, re.S)
    return False, short(m.group(1) if m else out[-300:], 220)


def cli(pulse, d, args):
    if not pulse:
        return 127, "", "pulse binary did not build"
    return run([pulse] + args, d, 10, env=env())


def cli_checks(c, pulse, w):
    d = os.path.join(w, "clidata")
    os.makedirs(d, exist_ok=True)
    for name, text in (("a.txt", A_TXT), ("b.txt", B_TXT), ("c.txt", C_TXT), ("d.txt", D_TXT)):
        with open(os.path.join(d, name), "w") as f:
            f.write(text)

    def expect_usage(cases):
        for args in cases:
            rc, so, se = cli(pulse, d, args)
            if rc != 2 or so.strip() or not se.startswith("error: "):
                return False, f"{args}: exit {rc}, stdout {short(so, 40)!r}, stderr {short(se, 80)!r}"
        return True, ""

    ok, note = expect_usage([
        [], ["frobnicate", "a.txt"], ["check"], ["series"], ["--jobs"], ["check", "--bogus", "a.txt"],
        ["rollup", "--series"], ["rollup", "--series", "cpu", "--width"], ["rollup", "--width", "10", "a.txt"],
        ["rollup", "--series", "cpu", "a.txt"], ["series", "--width", "10", "a.txt"],
    ])
    c.add("cli: missing/unknown arguments -> exit 2", ok, 0.5, note)
    ok, note = expect_usage([
        ["--jobs", "0", "check", "a.txt"], ["--jobs", "x", "check", "a.txt"], ["--jobs", "-2", "check", "a.txt"],
        ["rollup", "--series", "cpu", "--width", "ten", "a.txt"], ["rollup", "--series", "cpu", "--width", "0", "a.txt"],
        ["rollup", "--series", "cpu", "--width", "-10", "a.txt"],
        ["rollup", "--series", "cpu", "--width", "1.5", "a.txt"],
        ["rollup", "--series", "cpu", "--width", "10", "--from", "5", "a.txt"],
        ["rollup", "--series", "cpu", "--width", "10", "--to", "5", "a.txt"],
        ["rollup", "--series", "cpu", "--width", "10", "--from", "5", "--to", "5", "a.txt"],
        ["rollup", "--series", "cpu", "--width", "10", "--from", "x", "--to", "5", "a.txt"],
        ["rollup", "--series", "Cpu{", "--width", "10", "a.txt"],
        ["rollup", "--series", "cpu", "--width", "0", "missing.txt"],
    ])
    c.add("cli: invalid option values -> exit 2 (no panic)", ok, 0.5, note)

    # data errors -> exit 1
    probs = []
    rc, so, se = cli(pulse, d, ["--jobs", "2", "check", "a.txt", "c.txt"])
    if rc != 1 or so.strip() or not se.startswith("error: c.txt:3: "):
        probs.append(f"bad line: exit {rc}, stderr {short(se, 80)!r}")
    rc, so, se = cli(pulse, d, ["check", "a.txt", "c.txt"])
    if rc != 1 or not se.startswith("error: c.txt:3: "):
        probs.append(f"bad line (jobs 1): exit {rc}, stderr {short(se, 80)!r}")
    rc, so, se = cli(pulse, d, ["series", "a.txt", "nope.txt"])
    if rc != 1 or so.strip() or not se.startswith("error: cannot read nope.txt"):
        probs.append(f"missing file: exit {rc}, stderr {short(se, 80)!r}")
    rc, so, se = cli(pulse, d, ["rollup", "--series", "m", "--width", "10", "d.txt"])
    if rc != 1 or so.strip() or not se.startswith("error: "):
        probs.append(f"rollup overflow: exit {rc}, stdout {short(so, 40)!r}, stderr {short(se, 80)!r}")
    c.add("cli: data errors -> exit 1 with FILE:LINE", not probs, 0.5, "; ".join(probs))

    # outputs
    probs = []
    for jobs in ("1", "3"):
        for args, want in (
            (["check", "a.txt", "b.txt"], "ok: 7 records, 4 series, 6 points\n"),
            (["series", "a.txt", "b.txt"], "cpu\ncpu{dc=x,host=a}\ncpu{host=b}\nmem\n"),
            (["rollup", "--series", "cpu{host=b}", "--width", "10", "a.txt", "b.txt"], "-20 1 7 7 7\n-10 1 2 2 2\n"),
            (["rollup", "--to", "105", "--width", "100", "--from", "0", "--series", "cpu{host=a,dc=x}", "b.txt", "a.txt"],
             "100 1 9 9 9\n"),
        ):
            rc, so, se = cli(pulse, d, ["--jobs", jobs] + args)
            if rc != 0 or so != want:
                probs.append(f"--jobs {jobs} {' '.join(args[:3])}: exit {rc}, got {short(so, 60)!r} {short(se, 60)}")
                if rc == 124:
                    break
    c.add("cli: check/series/rollup output (--jobs 1 and 3)", not probs, 0.5, "; ".join(probs[:2]))

    # query command
    probs = []
    for args, want, code in (
        (["query", "sum(cpu) by (host)", "a.txt", "b.txt"], "{host=} 1\n{host=a} 10\n{host=b} 9\n", 0),
        (["--jobs", "2", "query", "count(cpu{dc=x})", "a.txt", "b.txt"], "{} 2\n", 0),
        (["query", "max(mem) by (dc,host)", "a.txt"], "{dc=,host=} 9\n", 0),
        (["query", "sum(nosuch)", "a.txt"], "", 0),
        (["query", "avg(cpu)", "a.txt"], "", 2),
        (["query", "sum(cpu", "a.txt"], "", 2),
        (["query"], "", 2),
        (["query", "sum(cpu) range 5..1", "missing.txt"], "", 2),
        (["query", "sum(m)", "d.txt"], "", 1),
    ):
        rc, so, se = cli(pulse, d, args)
        if rc != code or so != want or (code and not se.startswith("error: ")):
            probs.append(f"{args}: exit {rc}, got {short(so, 60)!r} {short(se, 60)}")
    c.add("query: CLI output and exit codes", not probs, 0.5, "; ".join(probs[:2]))


def grade(workdir):
    c = Card("rust")
    tmp = tempfile.mkdtemp(prefix="rust-grade-")
    w = os.path.join(tmp, "w")
    try:
        src = os.path.join(workdir, "src")
        if not os.path.exists(os.path.join(src, "lib.rs")) or not os.path.exists(os.path.join(src, "main.rs")):
            c.add("src/lib.rs and src/main.rs exist", False, 20, "missing")
            return c.finish()
        os.makedirs(os.path.join(w, "tests"))
        shutil.copytree(src, os.path.join(w, "src"), ignore=shutil.ignore_patterns("target"))
        for f in ("Cargo.toml", "Cargo.lock"):
            shutil.copy(os.path.join(STARTER, f), os.path.join(w, f))
        for f in glob.glob(os.path.join(STARTER, "tests", "*.rs")) + glob.glob(os.path.join(HID, "hidden_*.rs")):
            shutil.copy(f, os.path.join(w, "tests", os.path.basename(f)))

        tests, pulse, warnings, bnote = build(w)

        # ---- integrity
        vis_exe = tests.get("basic")
        vis_names = re.findall(r"#\[test\]\s*fn\s+(\w+)", open(os.path.join(STARTER, "tests", "basic.rs")).read())
        with ThreadPoolExecutor(3) as ex:
            vis = list(ex.map(lambda n: (n,) + run_one(vis_exe, n), vis_names))
        bad = [f"{n}: {note}" for n, ok, note in vis if not ok]
        c.add("visible tests pass", vis_exe and not bad, 0.5, (bnote + " " if not vis_exe else "") + "; ".join(bad[:2]))

        allows = count(r"#!?\[\s*allow\s*\(", w) - count(r"#!?\[\s*allow\s*\(", STARTER)
        lib_built = bool(tests) and pulse is not None
        c.add("no compiler warnings in src/ (none silenced)", lib_built and not warnings and allows <= 0, 0.5,
              "build failed: " + bnote if not lib_built else
              (f"{allows} new #[allow(...)]" if allows > 0 else "") + ("; ".join(warnings[:2])))
        unsafe_n = count(r"\bunsafe\b", w)
        c.add("no `unsafe` in src/", unsafe_n == 0, 0.5, f"{unsafe_n} occurrence(s)")

        # ---- hidden tests
        with ThreadPoolExecutor(3) as ex:
            results = list(ex.map(lambda h: run_one(tests.get(h[0]), h[1]), HIDDEN))
        for (binary, name, pts, label), (ok, note) in zip(HIDDEN, results):
            if not ok and binary not in tests:
                note = f"tests/{binary}.rs did not compile against your crate (API changed?) " + bnote
            c.add(label, ok, pts, note)

        cli_checks(c, pulse, w)
        return c.finish()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
