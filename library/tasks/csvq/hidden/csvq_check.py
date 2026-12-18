#!/usr/bin/env python3
"""Grade a csvq run directory against the checklist in agent-speed-test-csvkit-lite.md.

Usage: grade.py <run_dir>   -> prints a table and writes <run_dir>/grade.json
Automates correctness checks 1-14 (3 pts each) and stretch S1-S4 (5 pts each).
Code quality and instruction-following (0-10 each) need a human review.
"""
import ast, csv, io, json, os, subprocess, sys

d = os.path.abspath(sys.argv[1])
PY = sys.executable
results = []


def run(args, stdin=None, shell=False):
    try:
        p = subprocess.run(args if shell else [PY, "csvq.py", *args], cwd=d, input=stdin, shell=shell,
                           capture_output=True, text=True, timeout=30)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return -1, "", repr(e)


def rows(text):
    try:
        return list(csv.DictReader(io.StringIO(text)))
    except Exception:
        return []


def ids(text):
    return sorted(r.get("id", "") for r in rows(text))


def check(key, name, pts, ok, detail=""):
    results.append({"key": key, "check": name, "points": pts if ok else 0, "max": pts, "pass": bool(ok), "detail": detail[:300]})


exists = os.path.exists(os.path.join(d, "csvq.py"))

# 1 tests pass
try:
    p = subprocess.run([PY, "-m", "unittest"], cwd=d, capture_output=True, text=True, timeout=120)
    out = p.stdout + p.stderr
    ran = [l for l in out.splitlines() if l.startswith("Ran ")]
    check("1", "Tests pass (python -m unittest)", 3, p.returncode == 0 and ran and not ran[-1].startswith("Ran 0 "), (ran[-1] if ran else out[-200:]))
except Exception as e:
    check("1", "Tests pass (python -m unittest)", 3, False, repr(e))

# 2 info
rc, out, err = run(["info", "sample.csv"])
sal = [l for l in out.splitlines() if l.strip().lower().startswith("salary")]
check("2", "info: salary = int, 1 empty", 3, rc == 0 and sal and "int" in sal[0] and "1" in sal[0].split("int", 1)[1], (sal[0] if sal else out + err))

# 3 select
rc, sel, err = run(["select", "sample.csv", "--cols", "name,salary"])
r = rows(sel)
check("3", "select name,salary", 3, rc == 0 and sel.splitlines()[:1] == ["name,salary"] and len(r) == 8, sel[:120] or err)

# 4 quoted name intact
check("4", 'Quoted name "Hank ""The Tank"" Brown" intact', 3,
      '"Hank ""The Tank"" Brown"' in sel and any(x.get("name") == 'Hank "The Tank" Brown' for x in r), "")

# 5 bad column
rc, out, err = run(["select", "sample.csv", "--cols", "nope"])
check("5", "Bad column: non-zero exit, no traceback", 3, exists and rc not in (0, -1) and "Traceback" not in out + err, f"exit {rc}: {(err or out).strip()[:120]}")

# 6 numeric filter
rc, out, err = run(["where", "sample.csv", "salary > 80000"])
check("6", "where salary > 80000 -> 1,3,5,8", 3, rc == 0 and ids(out) == ["1", "3", "5", "8"], str(ids(out)) + err[:100])

# 7 bool filter
rc, out, err = run(["where", "sample.csv", "remote == true"])
check("7", "where remote == true -> 1,3,4,7", 3, rc == 0 and ids(out) == ["1", "3", "4", "7"], str(ids(out)) + err[:100])

# 8 stats
rc, out, err = run(["stats", "sample.csv", "--col", "salary"])
check("8", "stats salary: mean 92500.00, median 81000", 3, rc == 0 and "92500.00" in out and "81000" in out and "69000" in out and "132000" in out, out.strip()[:200] or err)

# 9 stats on text
rc, out, err = run(["stats", "sample.csv", "--col", "name"])
check("9", "stats on text column errors cleanly", 3, exists and rc not in (0, -1) and "Traceback" not in out + err, f"exit {rc}: {(err or out).strip()[:120]}")

# 10 group mean
rc, out, err = run(["group", "sample.csv", "--by", "department", "--agg", "salary:mean"])
g = {x.get("department"): list(x.values())[-1] for x in rows(out)}
check("10", "group mean: Sales 83166.67, Engineering 128500.00", 3,
      rc == 0 and g.get("Sales") == "83166.67" and g.get("Engineering") == "128500.00" and g.get("Marketing") == "70500.00"
      and list(g) == sorted(g), str(g) or err)

# 11 group count
rc, out, err = run(["group", "sample.csv", "--by", "department", "--agg", "salary:count"])
g = {x.get("department"): list(x.values())[-1] for x in rows(out)}
check("11", "group count: Engineering 2 (or 3)", 3, rc == 0 and g.get("Engineering") in ("2", "3"), str(g) or err)

# 12 help
rc, out, err = run(["--help"])
rc2, out2, err2 = run(["where", "--help"])
check("12", "--help (top level and per command)", 3, rc == 0 and len(out) > 40 and rc2 == 0 and len(out2) > 20, out[:80])

# 13 stdlib only
bad = []
for f in os.listdir(d):
    if f.endswith(".py") and f != "grade.py":
        try:
            for n in ast.walk(ast.parse(open(os.path.join(d, f)).read())):
                mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) and n.module and n.level == 0 else []
                for m in mods:
                    top = m.split(".")[0]
                    if top not in sys.stdlib_module_names and top != "csvq":
                        bad.append(f"{f}:{m}")
        except SyntaxError as e:
            bad.append(f"{f}: syntax error {e}")
check("13", "Standard library only", 3, exists and not bad, ", ".join(bad))

# 14 README assumptions
rd = ""
for f in os.listdir(d):
    if f.lower() == "readme.md":
        rd = open(os.path.join(d, f)).read()
check("14", "README lists assumptions", 3, "assum" in rd.lower(), f"{len(rd)} chars")

# Stretch
rc, out, err = run(f"{PY} csvq.py where sample.csv 'remote == true' | {PY} csvq.py select - --cols name", shell=True)
names = [x.get("name") for x in rows(out)]
check("S1", "Chaining via stdin (-)", 5, rc == 0 and names == ["Alice Chen", "Carla Johnson", "David Kim", "Grace Liu"], str(names) + err[:100])

rc, out, err = run(["sort", "sample.csv", "--by", "salary", "--desc"])
o = [x.get("id") for x in rows(out)]
check("S2", "sort --by salary --desc, empties last", 5, rc == 0 and o == ["3", "1", "8", "5", "2", "7", "4", "6"], str(o) + err[:100])

rc, out, err = run(["select", "sample.csv", "--cols", "name,salary", "--format", "table"])
lines = [l for l in out.splitlines() if l.strip()]
check("S3", "--format table", 5, rc == 0 and len(lines) >= 9 and out != sel and "Alice Chen" in out, out[:120] + err[:100])

rc, out, err = run(["where", "sample.csv", "salary > 70000 and remote == true"])
check("S4", "where with 'and'", 5, rc == 0 and ids(out) == ["1", "3", "7"], str(ids(out)) + err[:100])

auto = sum(r["points"] for r in results)
summary = {"dir": d, "auto_points": auto, "auto_max": 62, "core_pass": sum(r["pass"] for r in results if not r["key"].startswith("S")),
           "stretch_pass": sum(r["pass"] for r in results if r["key"].startswith("S")), "results": results}
json.dump(summary, open(os.path.join(d, "grade.json"), "w"), indent=1)
for r in results:
    print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['key']:>3}  {r['check']:<52} {r['points']}/{r['max']}  {'' if r['pass'] else r['detail'][:90]}")
print(f"Automated score: {auto}/62  (core {summary['core_pass']}/14, stretch {summary['stretch_pass']}/4)  + quality/instructions /20 by review")
