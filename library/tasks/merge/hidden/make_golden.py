"""Build golden.json (run from anywhere: python3 hidden/make_golden.py): hand-written cases + seeded random corpus + performance cases.
Expected outputs come from `git merge-file -p` (git 2.43). Every case is checked so that every diff the
merge performs has a unique LCS matching (tie-breaking cannot matter) and that the reference agrees with git."""
import base64, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import caselib

ref = caselib.load_ref()
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hidden", "golden.json")
DEF = ("current.txt", "base.txt", "other.txt")


def L(*lines, eol="\n", final=True):
    s = eol.join(lines)
    if lines and final:
        s += eol
    return s.encode()


B10 = ["def area(w, h):", "    return w * h", "", "def perimeter(w, h):", "    return 2 * (w + h)", "",
       "def main():", "    print(area(2, 3))", "    print(perimeter(2, 3))", "main()"]


def rep(lines, i, new):
    x = list(lines)
    x[i:i + 1] = new
    return x


def ins(lines, i, new):
    x = list(lines)
    x[i:i] = new
    return x


def dele(lines, i, n=1):
    x = list(lines)
    del x[i:i + n]
    return x


NUM = [f"line {i}" for i in range(1, 21)]
CASES = []


def case(group, name, cur, base, oth, args=(), paths=DEF, kind="merge"):
    CASES.append(dict(group=group, name=name, files={paths[0]: cur, paths[1]: base, paths[2]: oth},
                      argv=list(args) + list(paths), kind=kind, paths=list(paths)))


b = L(*B10)
# ---- clean merges
case("clean", "disjoint_edits", L(*rep(B10, 1, ["    return w * h  # area"])), b, L(*rep(B10, 7, ["    print(area(4, 5))"])))
case("clean", "only_current_changed", L(*ins(B10, 3, ["# helpers"])), b, b)
case("clean", "only_other_changed", b, b, L(*dele(B10, 5, 2)))
case("clean", "identical_change_both", L(*rep(B10, 4, ["    return 2 * w + 2 * h"])), b, L(*rep(B10, 4, ["    return 2 * w + 2 * h"])))
case("clean", "insert_start_and_end", L(*ins(NUM, 0, ["header A", "header B"])), L(*NUM), L(*(NUM + ["footer"])))
case("clean", "delete_start_and_end", L(*NUM[:-3]), L(*NUM), L(*NUM[2:]))
case("clean", "two_lines_apart", L(*rep(NUM, 4, ["CUR 5"])), L(*NUM), L(*rep(NUM, 6, ["OTH 7"])))
case("clean", "many_disjoint", L(*rep(rep(rep(NUM, 1, ["c2"]), 9, ["c10"]), 17, ["c18", "c18b"])), L(*NUM),
     L(*rep(rep(dele(NUM, 13), 5, ["o6"]), 0, ["o1", "o1b"])))
# ---- conflicts (default style)
case("conflict", "same_line", L(*rep(NUM, 9, ["current 10"])), L(*NUM), L(*rep(NUM, 9, ["other 10"])))
case("conflict", "adjacent_lines", L(*rep(NUM, 9, ["current 10"])), L(*NUM), L(*rep(NUM, 10, ["other 11"])))
case("conflict", "insert_same_place", L(*ins(NUM, 5, ["cur new"])), L(*NUM), L(*ins(NUM, 5, ["oth new 1", "oth new 2"])))
case("conflict", "delete_vs_modify", L(*dele(NUM, 7, 3)), L(*NUM), L(*rep(NUM, 8, ["changed 9"])))
case("conflict", "overlap_spanning", L(*(NUM[:4] + ["cur A", "cur B"] + NUM[12:])), L(*NUM),
     L(*(rep(rep(NUM, 6, ["oth 7"]), 9, ["oth 10"]))))
case("conflict", "refine_common_edges",
     L(*(NUM[:5] + ["shared top", "cur middle", "shared bottom"] + NUM[7:])), L(*NUM),
     L(*(NUM[:5] + ["shared top", "oth middle", "shared bottom"] + NUM[7:])))
case("conflict", "refine_split_far",
     L(*(NUM[:3] + ["cur 4"] + ["keep %d" % i for i in range(5)] + ["cur end"] + NUM[6:])), L(*NUM),
     L(*(NUM[:3] + ["oth 4"] + ["keep %d" % i for i in range(5)] + ["oth end"] + NUM[6:])))
case("conflict", "refine_join_near",
     L(*(NUM[:3] + ["cur 4"] + ["keep %d" % i for i in range(3)] + ["cur end"] + NUM[6:])), L(*NUM),
     L(*(NUM[:3] + ["oth 4"] + ["keep %d" % i for i in range(3)] + ["oth end"] + NUM[6:])))
case("conflict", "join_three_lines_between", L(*rep(rep(NUM, 3, ["c4"]), 7, ["c8"])), L(*NUM),
     L(*rep(rep(NUM, 3, ["o4"]), 7, ["o8"])))
case("conflict", "no_join_four_lines", L(*rep(rep(NUM, 3, ["c4"]), 8, ["c9"])), L(*NUM),
     L(*rep(rep(NUM, 3, ["o4"]), 8, ["o9"])))
PUN = ["start", "a = 1", "{", "", "}", "---", "", "  ", "}", "b = 2", "end"]
case("conflict", "join_non_alnum_gap", L(*rep(rep(PUN, 1, ["a = 10"]), 9, ["b = 20"])), L(*PUN),
     L(*rep(rep(PUN, 1, ["a = 11"]), 9, ["b = 21"])))
case("conflict", "change_vs_unchanged_neighbour_insert", L(*ins(NUM, 10, ["cur ins"])), L(*NUM),
     L(*rep(NUM, 9, ["oth 10"])))
case("conflict", "both_delete_differently", L(*dele(NUM, 4, 4)), L(*NUM), L(*dele(NUM, 6, 4)))
# ---- diff3
case("diff3", "basic", L(*rep(NUM, 9, ["current 10"])), L(*NUM), L(*rep(NUM, 9, ["other 10"])), ["--diff3"])
case("diff3", "both_insert_empty_base", L(*ins(NUM, 5, ["cur new"])), L(*NUM), L(*ins(NUM, 5, ["oth new"])), ["--diff3"])
case("diff3", "no_refinement",
     L(*(NUM[:5] + ["shared top", "cur middle", "shared bottom"] + NUM[7:])), L(*NUM),
     L(*(NUM[:5] + ["shared top", "oth middle", "shared bottom"] + NUM[7:])), ["--diff3"])
case("diff3", "no_join_without_refine", L(*rep(rep(NUM, 3, ["c4"]), 6, ["c7"])), L(*NUM),
     L(*rep(rep(NUM, 3, ["o4"]), 6, ["o7"])), ["--diff3"])
case("diff3", "identical_change_clean", L(*rep(B10, 4, ["    return 2 * w + 2 * h"])), b,
     L(*rep(B10, 4, ["    return 2 * w + 2 * h"])), ["--diff3"])
case("diff3", "chained_hunks_widen",
     L(*rep(rep(NUM, 4, ["c5", "c5b", "c5c"]), 9, ["c10"])), L(*NUM),
     L(*(NUM[:3] + ["o4 to o9"] + NUM[9:])), ["--diff3"])
case("diff3", "delete_vs_modify", L(*dele(NUM, 7, 3)), L(*NUM), L(*rep(NUM, 8, ["changed 9"])), ["--diff3"])
# ---- labels
case("labels", "one_label", L(*rep(NUM, 2, ["c3"])), L(*NUM), L(*rep(NUM, 2, ["o3"])), ["-L", "HEAD"])
case("labels", "three_labels_diff3", L(*rep(NUM, 2, ["c3"])), L(*NUM), L(*rep(NUM, 2, ["o3"])),
     ["--diff3", "-L", "ours (main)", "-L", "merge base", "-L", "theirs/feature-1"])
case("labels", "empty_label", L(*rep(NUM, 2, ["c3"])), L(*NUM), L(*rep(NUM, 2, ["o3"])), ["-L", "", "-L", "b"])
case("labels", "paths_as_labels", L(*rep(NUM, 2, ["c3"])), L(*NUM), L(*rep(NUM, 2, ["o3"])), ["--diff3"],
     paths=("work/notes.txt", "../shared/notes.orig", "incoming/notes.txt"))
case("labels", "options_after_labels", L(*rep(NUM, 2, ["c3"])), L(*NUM), L(*rep(NUM, 2, ["o3"])),
     ["-L", "x", "--diff3", "-L", "y", "-L", "z"])
# ---- favor modes
FC, FO = L(*rep(rep(NUM, 3, ["c4"]), 12, ["c13a", "c13b"])), L(*rep(rep(NUM, 3, ["o4", "o4b"]), 12, ["o13"]))
case("favor", "ours", FC, L(*NUM), FO, ["--ours"])
case("favor", "theirs", FC, L(*NUM), FO, ["--theirs"])
case("favor", "union", FC, L(*NUM), FO, ["--union"])
case("favor", "union_no_final_newline", L("a", "cur last", final=False), L("a", "b", final=False),
     L("a", "oth last", final=False), ["--union"])
case("favor", "union_diff3_unrefined",
     L(*(NUM[:5] + ["shared top", "cur middle", "shared bottom"] + NUM[7:])), L(*NUM),
     L(*(NUM[:5] + ["shared top", "oth middle", "shared bottom"] + NUM[7:])), ["--union", "--diff3"])
case("favor", "theirs_refined",
     L(*(NUM[:5] + ["shared top", "cur middle", "shared bottom"] + NUM[7:])), L(*NUM),
     L(*(NUM[:5] + ["shared top", "oth middle", "shared bottom"] + NUM[7:])), ["--theirs"])
# ---- newline / CRLF / empty files
case("eol", "no_newline_clean", L("a", "b", "c", final=False), L("a", "b", "c", final=False), L("A", "b", "c", final=False))
case("eol", "no_newline_conflict_last", L("a", "b", "cur", final=False), L("a", "b", "c", final=False),
     L("a", "b", "oth", final=False))
case("eol", "no_newline_one_side", L("a", "b", "cur", final=False), L("a", "b", "c"), L("a", "b", "oth"))
case("eol", "newline_added_vs_edit", L("x", "a", "b", "c"), L("x", "a", "b", "c", final=False),
     L("X", "a", "b", "c", final=False))
case("eol", "crlf_conflict", L(*rep(NUM, 9, ["current 10"]), eol="\r\n"), L(*NUM, eol="\r\n"),
     L(*rep(NUM, 9, ["other 10"]), eol="\r\n"))
case("eol", "crlf_diff3_no_final", L("a", "cur", eol="\r\n", final=False), L("a", "b", eol="\r\n", final=False),
     L("a", "oth", eol="\r\n", final=False), ["--diff3"])
case("eol", "crlf_vs_lf_other", L(*rep(NUM[:6], 2, ["cur"]), eol="\r\n"), L(*NUM[:6], eol="\r\n"),
     L(*rep(NUM[:6], 2, ["oth"])))
case("eol", "crlf_lines_differ_from_lf", L(*NUM[:6], eol="\r\n"), L(*NUM[:6]), L(*rep(NUM[:6], 5, ["oth"])))
case("eol", "crlf_union_no_final", L("a", "cur", eol="\r\n", final=False), L("a", "b", eol="\r\n", final=False),
     L("a", "oth", eol="\r\n"), ["--union"])
case("eol", "empty_base_both_add", L("x", "y"), b"", L("x", "z"))
case("eol", "all_empty", b"", b"", b"")
case("eol", "current_deletes_all", b"", L("a", "b"), L("a", "b", "c"))
case("eol", "empty_base_diff3", L("x"), b"", L("y", final=False), ["--diff3"])
# ---- exit codes / CLI errors
case("cli", "two_conflicts_exit2", L(*rep(rep(NUM, 2, ["c3"]), 12, ["c13"])), L(*NUM),
     L(*rep(rep(NUM, 2, ["o3"]), 12, ["o13"])))
big = [f"row {i}" for i in range(1000)]
case("cli", "exit_capped_127", L(*[r if i % 5 else "cur " + r for i, r in enumerate(big)]), L(*big),
     L(*[r if i % 5 else "oth " + r for i, r in enumerate(big)]))
case("cli", "missing_file", L("a"), L("a"), L("a"), kind="missing")
case("cli", "too_few_files", L("a"), L("a"), L("a"), kind="usage2")
case("cli", "unknown_option", L("a"), L("a"), L("a"), ["--bogus"], kind="usage")
case("cli", "too_many_labels", L("a"), L("a"), L("a"), ["-L", "1", "-L", "2", "-L", "3", "-L", "4"], kind="usage")

# ---- random corpus
r = random.Random(20261217)
n = 0
while n < 200:
    c, bb, o, args = caselib.gen_case(r)
    with caselib.Recorder(ref) as rec:
        caselib.ref_merge(ref, c, bb, o, args)
    if not rec.ok:
        continue
    case("random", f"r{n:03d}", c, bb, o, args)
    n += 1

# ---- performance: 20,000-line files
for seed, nh in ((1, 40), (2, 400)):
    r = random.Random(seed)
    base = [f"base {i} {r.randrange(10**9)}" for i in range(20000)]
    cur, oth = list(base), list(base)
    pos = sorted(r.sample(range(0, 19990, 7), nh * 2))
    for k, p in enumerate(reversed(pos)):
        side = r.random()
        targets = [cur] if side < 0.45 else [oth] if side < 0.9 else [cur, oth]
        for t in targets:
            tag = "c" if t is cur else "o"
            t[p:p + r.randint(0, 3)] = [f"{tag}{k} {r.randrange(10**9)}" for _ in range(r.randint(0, 3))]
    case("perf", f"lines20k_{nh}hunks", L(*cur), L(*base), L(*oth), ["--diff3"] if seed == 2 else [])

# ---- golden from git + checks
out = []
for cs in CASES:
    p = cs["paths"]
    if cs["kind"] == "merge":
        files = [cs["files"][x] for x in p]
        args = cs["argv"][:-3]
        g = caselib.git_merge(*files, args, names=tuple(p)) if "/" not in "".join(p) else None
        if g is None:  # paths with directories: run git in a temp tree
            import tempfile, subprocess, shutil
            d = tempfile.mkdtemp()
            w = os.path.join(d, "a", "b")
            for rel, data in cs["files"].items():
                os.makedirs(os.path.dirname(os.path.join(w, rel)), exist_ok=True)
                open(os.path.join(w, rel), "wb").write(data)
            pr = subprocess.run(["git", "merge-file", "-p"] + cs["argv"], cwd=w, capture_output=True)
            g = (pr.stdout, pr.returncode)
            shutil.rmtree(d)
        if cs["group"] != "perf" and cs["name"] != "exit_capped_127":
            with caselib.Recorder(ref) as rec:
                mine = caselib.ref_merge(ref, *files, args, names=tuple(p))
            assert rec.ok, ("ambiguous diff", cs["name"])
        else:
            mine = caselib.ref_merge(ref, *files, args, names=tuple(p))
        assert mine == g, ("reference != git", cs["name"], mine, g)
        cs["stdout"], cs["exit"] = base64.b64encode(g[0]).decode(), g[1]
    elif cs["kind"] == "missing":
        cs["argv"] = ["current.txt", "nothere.txt", "other.txt"]
        del cs["files"]["base.txt"]
        cs["stdout"], cs["exit"] = "", 255
    elif cs["kind"] == "usage2":
        cs["argv"] = ["current.txt", "base.txt"]
        cs["stdout"], cs["exit"] = "", 129
    else:
        cs["stdout"], cs["exit"] = "", 129
    cs["files"] = {k: base64.b64encode(v).decode() for k, v in cs["files"].items()}
    del cs["paths"]
    out.append(cs)
json.dump(out, open(OUT, "w"), indent=0)
from collections import Counter
print(Counter(c["group"] for c in out), Counter(c["exit"] for c in out))
