"""Builds hidden/golden.json: test cases with the expected behaviour of the PATCHED tool.

Expected output is recorded from the hidden source built with -DFIXED (all bugs fixed + change request).
Also checks the shipped (unfixed) build: every regression case must already behave the same there (apart
from the exit status of `check` with invalid records, which the change request moves from 1 to 3), and
every bug group must fail on it. Run: python3 make_golden.py
"""
import json
import os
import shutil
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src", "ledgerchk.c")

V = "A100|2024-03-15|Steel bolt M8|120|0.35\n"
GOOD = ("# stock ledger, warehouse 2\n"
        "A100|2024-03-15|Steel bolt M8|120|0.35\n"
        "B7|2024-03-16|Washer, 8 mm|500|0.05\n"
        "\n"
        "C42X|2023-12-31|Hex \"Allen\" key|3|12.90\n"
        "D9|1999-01-01|Pallet|1|99999.99\n"
        "#done\n")


def C(group, name, args, files=None, stdin="", invalid_exit=False):
    return {"group": group, "name": name, "args": args, "files": files or {}, "stdin": stdin,
            "invalid_exit": invalid_exit}


def ledger(*lines):
    return "".join(l + "\n" for l in lines)


def cases():
    out = []
    # ---------------- regression: documented behaviour that must not change ----------------
    crlf = GOOD.replace("\n", "\r\n")
    out += [
        C("reg_check_ok", "good", ["check", "good.ledger"], {"good.ledger": GOOD}),
        C("reg_check_ok", "crlf", ["check", "w.ledger"], {"w.ledger": crlf}),
        C("reg_check_ok", "empty", ["check", "e.ledger"], {"e.ledger": ""}),
        C("reg_check_ok", "only_comments", ["check", "c.ledger"], {"c.ledger": "# a\n\n#b\n"}),
        C("reg_check_ok", "no_final_newline", ["check", "n.ledger"], {"n.ledger": GOOD.rstrip("\n")}),
        C("reg_check_ok", "strict_no_dups", ["check", "-s", "good.ledger"], {"good.ledger": GOOD}),
        C("reg_check_ok", "two_records", ["check", "l.ledger"],
          {"l.ledger": ledger("A1|2024-01-01|Bolt|1|1.00", "B1|2024-01-02|X|2|2.00")}),
    ]
    bad = ledger(
        "a100|2024-03-15|Bolt|1|1.00",          # lowercase id
        "1AB|2024-03-15|Bolt|1|1.00",           # digit first
        "ABCDEFGHI|2024-03-15|Bolt|1|1.00",     # 9 chars
        "|2024-03-15|Bolt|1|1.00",              # empty id
        "AB-1|2024-03-15|Bolt|1|1.00",          # bad char
        "A1|2024-3-15|Bolt|1|1.00",             # short date
        "A2|2024/03/15|Bolt|1|1.00",
        "A3|1899-12-31|Bolt|1|1.00",            # year range
        "A4|2100-01-01|Bolt|1|1.00",
        "A5|2024-13-01|Bolt|1|1.00",
        "A6|2024-00-10|Bolt|1|1.00",
        "A7|2024-01-00|Bolt|1|1.00",
        "A8|2024-01-32|Bolt|1|1.00",
        "A9|2024-1a-01|Bolt|1|1.00",
        "B1|2024-01-01||1|1.00",                # empty item
        "B2|2024-01-01| Bolt|1|1.00",           # leading space
        "B3|2024-01-01|Bolt |1|1.00",           # trailing space
        "B4|2024-01-01|Bo\tlt|1|1.00",          # control char
        "B5|2024-01-01|Bolt|0|1.00",            # qty
        "B6|2024-01-01|Bolt|-5|1.00",
        "B7|2024-01-01|Bolt|07|1.00",
        "B8|2024-01-01|Bolt|12a|1.00",
        "B9|2024-01-01|Bolt||1.00",
        "C1|2024-01-01|Bolt|1|1.0",             # price
        "C2|2024-01-01|Bolt|1|1",
        "C3|2024-01-01|Bolt|1|0.00",
        "C4|2024-01-01|Bolt|1|01.50",
        "C5|2024-01-01|Bolt|1|123456.00",
        "C6|2024-01-01|Bolt|1|1,50",
        "C7|2024-01-01|Bolt|1|.50",
        "C8|2024-01-01|Bolt|1|1.5x",
        "C9|2024-01-01|Bolt|1",                 # field count
        "D1|2024-01-01|Bolt|1|1.00|extra",
        "just some text",
        "D2|2024-01-01|Bolt|1|0.01",            # valid (min price)
        "D3|2024-01-01|Bolt|999|0.50",          # valid
        "1|2|3|4|5",                            # bad id first
        "E1|bad|  |0|x",                        # first failing field wins: date
    )
    out += [
        C("reg_check_errors", "field_errors", ["check", "bad.ledger"], {"bad.ledger": bad}, invalid_exit=True),
        C("reg_check_errors", "long_line", ["check", "long.ledger"],
          {"long.ledger": ledger("A1|2024-01-01|Bolt|1|1.00", "X" * 256, "A2|2024-01-01|Bolt|1|1.00",
                                 "A3|2024-01-01|" + "Y" * 20 + "|1|" + "1" * 220 + ".00")},
          invalid_exit=True),
        C("reg_check_errors", "len_255_vs_256", ["check", "l.ledger"],
          {"l.ledger": ledger("Z" * 255, "Z" * 256, "#" + "c" * 300)}, invalid_exit=True),
        C("reg_check_errors", "all_bad", ["check", "-s", "b.ledger"],
          {"b.ledger": ledger("x", "y|z", "", "A|B|C|D|E")}, invalid_exit=True),
    ]
    mixed = GOOD + ledger("BAD|2024-02-30|Thing|5|1.00", "E5|2024-02-28|Nut M8, zinc|40|0.12",
                          "F1|2024-07-04|Crate|2|15.00")
    out += [
        C("reg_sum", "good", ["sum", "good.ledger"], {"good.ledger": GOOD}),
        C("reg_sum", "mixed", ["sum", "m.ledger"], {"m.ledger": mixed}),
        C("reg_sum", "empty", ["sum", "e.ledger"], {"e.ledger": "# nothing\n"}),
        C("reg_sum", "big_total", ["sum", "b.ledger"],
          {"b.ledger": ledger(*[f"K{i}|2020-05-05|Engine part {i}|999|99999.99" for i in range(40)])}),
        C("reg_sum", "cents", ["sum", "c.ledger"],
          {"c.ledger": ledger("A|2021-01-01|a|3|0.07", "B|2021-01-01|b|1|0.01", "C|2021-01-01|c|7|10.10")}),
    ]
    out += [
        C("reg_fmt", "good", ["fmt", "good.ledger"], {"good.ledger": GOOD}),
        C("reg_fmt", "mixed", ["fmt", "m.ledger"], {"m.ledger": mixed}),
        C("reg_fmt", "quoting", ["fmt", "q.ledger"],
          {"q.ledger": ledger('Q1|2022-02-02|say "hi"|1|1.00', 'Q2|2022-02-02|a,b,c|2|2.00',
                              'Q3|2022-02-02|"|3|3.00', "Q4|2022-02-02|it's ok; fine|4|4.00",
                              'Q5|2022-02-02|x ""y"", z|5|5.05')}),
        C("reg_fmt", "empty", ["fmt", "e.ledger"], {"e.ledger": ""}),
    ]
    out += [
        C("reg_stdin", "check_stdin", ["check", "-"], stdin=GOOD),
        C("reg_stdin", "check_stdin_bad", ["check", "-"], stdin=ledger("A|2024-01-01|x|1|1.00", "oops"),
          invalid_exit=True),
        C("reg_stdin", "sum_stdin", ["sum", "-"], stdin=mixed),
        C("reg_stdin", "fmt_stdin", ["fmt", "-"], stdin=mixed),
        C("reg_stdin", "subdir_name", ["check", "data/in.ledger"], {"data/in.ledger": ledger("A|2024-01-01|x|1|1.00", "q")},
          invalid_exit=True),
    ]
    out += [
        C("reg_cli", "version", ["--version"]),
        C("reg_cli", "help", ["--help"]),
        C("reg_cli", "no_args", []),
        C("reg_cli", "unknown_cmd", ["list", "x"]),
        C("reg_cli", "missing_file_arg", ["check"]),
        C("reg_cli", "too_many", ["sum", "a", "b"], {"a": GOOD, "b": GOOD}),
        C("reg_cli", "strict_on_sum", ["sum", "-s", "a"], {"a": GOOD}),
        C("reg_cli", "cannot_open", ["check", "nope.ledger"]),
        C("reg_cli", "cannot_open_fmt", ["fmt", "missing/x"]),
        C("reg_cli", "strict_only", ["check", "-s"]),
        C("reg_cli", "version_extra", ["--version", "x"]),
    ]
    # ---------------- bug 1: quantity 1000 ----------------
    q = ledger("Q1|2024-01-01|Box|1000|2.50", "Q2|2024-01-01|Box|999|1.00", "Q3|2024-01-01|Box|1001|1.00",
               "Q4|2024-01-01|Box|1|1.00", "Q5|2024-01-01|Box|9999|1.00", "Q6|2024-01-01|Box|01000|1.00")
    out += [
        C("bug_qty", "check", ["check", "q.ledger"], {"q.ledger": q}, invalid_exit=True),
        C("bug_qty", "sum", ["sum", "q.ledger"], {"q.ledger": q}),
        C("bug_qty", "fmt", ["fmt", "q.ledger"], {"q.ledger": q}),
        C("bug_qty", "only_1000", ["check", "-"], stdin=ledger("Z9|2010-10-10|Sheet|1000|0.10")),
    ]
    # ---------------- bug 2: days per month ----------------
    d = ledger("D1|2024-04-31|x|1|1.00", "D2|2024-04-30|x|1|1.00", "D3|2024-02-29|x|1|1.00",
               "D4|2023-02-29|x|1|1.00", "D5|1900-02-29|x|1|1.00", "D6|2000-02-29|x|1|1.00",
               "D7|2024-06-31|x|1|1.00", "D8|2024-05-31|x|1|1.00", "D9|2024-09-31|x|1|1.00",
               "E1|2024-11-31|x|1|1.00", "E2|2024-12-31|x|1|1.00", "E3|2024-08-31|x|1|1.00")
    out += [
        C("bug_dates", "check", ["check", "d.ledger"], {"d.ledger": d}, invalid_exit=True),
        C("bug_dates", "fmt", ["fmt", "d.ledger"], {"d.ledger": d}),
        C("bug_dates", "april_only", ["check", "-"], stdin=ledger("AP|2099-04-31|x|1|1.00", "AQ|1900-04-30|x|1|1.00"),
          invalid_exit=True),
        C("bug_dates", "sum", ["sum", "-"], stdin=d),
    ]
    # ---------------- bug 3: strict duplicate check ----------------
    dup = ledger("A1|2024-01-01|x|1|1.00", "B2|2024-01-01|y|2|1.00", "A1|2024-01-02|z|3|1.00",
                 "bad line", "B2|2024-01-03|w|4|1.00", "A1|2024-01-04|v|5|1.00", "A10|2024-01-04|u|6|1.00")
    out += [
        C("bug_strict", "nonstrict_check", ["check", "dup.ledger"], {"dup.ledger": dup}, invalid_exit=True),
        C("bug_strict", "strict_check", ["check", "-s", "dup.ledger"], {"dup.ledger": dup}, invalid_exit=True),
        C("bug_strict", "nonstrict_ok", ["check", "-"], stdin=ledger("A|2024-01-01|x|1|1.00", "A|2024-01-01|x|1|1.00")),
        C("bug_strict", "sum_counts_dups", ["sum", "dup.ledger"], {"dup.ledger": dup}),
        C("bug_strict", "fmt_keeps_dups", ["fmt", "dup.ledger"], {"dup.ledger": dup}),
        C("bug_strict", "strict_invalid_first", ["check", "-s", "-"],
          stdin=ledger("A|2024-13-01|x|1|1.00", "A|2024-01-01|x|1|1.00", "A|2024-01-01|x|1|1.00"),
          invalid_exit=True),
    ]
    # ---------------- bug 4: long item names ----------------
    def it(n, ch="w"):
        return (ch * n)
    lng = ledger("L1|2024-01-01|" + it(31) + "|1|1.00", "L2|2024-01-01|" + it(32) + "|1|1.00",
                 "L3|2024-01-01|" + it(40) + "|1|1.00", "L4|2024-01-01|" + it(47) + "|1|1.00",
                 "L5|2024-01-01|" + it(200, "Q") + "|1|1.00", "L6|2024-01-01|ok|1|1.00")
    out += [
        C("bug_item", "check", ["check", "l.ledger"], {"l.ledger": lng}, invalid_exit=True),
        C("bug_item", "fmt", ["fmt", "l.ledger"], {"l.ledger": lng}),
        C("bug_item", "sum", ["sum", "-"], stdin=lng),
        C("bug_item", "len_48", ["check", "-"], stdin=ledger("L7|2024-01-01|" + it(48, "a") + "|1|1.00"),
          invalid_exit=True),
        C("bug_item", "len_200", ["check", "-s", "-"],
          stdin=ledger("L8|2024-01-01|" + "Long name " * 20 + "|1|1.00", "L9|2024-01-01|after|1|1.00"),
          invalid_exit=True),
    ]
    # ---------------- change request: exit status 3 ----------------
    out += [
        C("change_exit", "invalid_is_3", ["check", "x.ledger"], {"x.ledger": ledger("nope")}),
        C("change_exit", "valid_is_0", ["check", "x.ledger"], {"x.ledger": GOOD}),
        C("change_exit", "strict_dup_is_3", ["check", "-s", "-"],
          stdin=ledger("A|2024-01-01|x|1|1.00", "A|2024-01-01|x|1|1.00")),
        C("change_exit", "sum_invalid_is_0", ["sum", "x.ledger"], {"x.ledger": ledger("nope")}),
        C("change_exit", "fmt_invalid_is_0", ["fmt", "-"], stdin=ledger("nope")),
        C("change_exit", "usage_still_2", ["check", "a", "b"]),
        C("change_exit", "open_still_2", ["check", "-s", "none"]),
        C("change_exit", "many_invalid", ["check", "-"], stdin=ledger(*["bad"] * 300)),
    ]
    return out


def run(binary, case):
    d = tempfile.mkdtemp(prefix="ledger-case-")
    try:
        for name, content in case["files"].items():
            p = os.path.join(d, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(content)
        try:
            p = subprocess.run([binary] + case["args"], cwd=d, input=case["stdin"].encode(), capture_output=True,
                               timeout=10, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})
        except subprocess.TimeoutExpired:
            return None
        return {"stdout": p.stdout.decode("utf-8", "replace"), "stderr": p.stderr.decode("utf-8", "replace"),
                "exit": p.returncode}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    tmp = tempfile.mkdtemp(prefix="ledger-build-")
    fixed, orig = os.path.join(tmp, "fixed"), os.path.join(tmp, "orig")
    subprocess.run([os.path.join(HERE, "build.sh"), SRC, fixed, "-DFIXED"], check=True)
    subprocess.run([os.path.join(HERE, "build.sh"), SRC, orig], check=True)
    out, fails = [], {}
    for c in cases():
        r = run(fixed, c)
        assert r is not None, c["name"]
        c.update(r)
        assert (r["exit"] == 3) == c["invalid_exit"] or c["group"] == "change_exit", c["name"]
        o = run(orig, c)
        same = o is not None and o["stdout"] == r["stdout"] and o["stderr"] == r["stderr"] and (
            o["exit"] == r["exit"] or (c["invalid_exit"] and o["exit"] == 1))
        if c["group"].startswith("reg_"):
            assert same, f"regression case differs on shipped build: {c['name']} {o}"
        elif not same:
            fails.setdefault(c["group"], []).append(c["name"])
        out.append(c)
    for g in sorted({c["group"] for c in out if not c["group"].startswith("reg_")}):
        assert g in fails, f"bug group {g} passes on the shipped build"
        print(f"{g}: shipped build fails {fails[g]}")
    with open(os.path.join(HERE, "golden.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print(len(out), "cases written")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
