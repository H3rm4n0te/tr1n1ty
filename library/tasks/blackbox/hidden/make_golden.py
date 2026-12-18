#!/usr/bin/env python3
"""Build-time tool: generates the hidden test cases and their expected results by running the compiled
original (hidden/src/tabfmt.c). Writes hidden/golden.json.

    python3 hidden/make_golden.py            # compile, generate, run, write golden.json
    python3 hidden/make_golden.py --verify   # re-run the binary and compare with golden.json
"""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

PEOPLE = ("name,age,city,score\n"
          "Alice,34,Paris,88.5\n"
          "bob,27,Berlin,92\n"
          "Carol,34,Tokyo,79.25\n"
          "dave,,Rome,\n"
          "Eve,41,Oslo,100\n")
SALES = ("region qty price item\n"
         "north 12 3.50 widget\n"
         "south 7 12.25 gadget\n"
         "east 30 0.99 bolt\n"
         "west 7 4.5 nut\n"
         "north 3 120 engine\n")
FILES = ("file report\n"
         "file10.txt a\n"
         "file2.txt b\n"
         "file1.txt c\n"
         "File3.txt d\n"
         "file02.txt e\n"
         "file2.txt f\n"
         "a01 g\n"
         "a1 h\n"
         "a001b i\n"
         "10 j\n"
         "9b k\n")
MIXED = ("id,val,note\n"
         "1,5,ok\n"
         "2,-3,\n"
         "3,abc,x\n"
         "4,,y\n"
         "5,+.5,z\n"
         "6,7.,w\n"
         "7,1e3,v\n"
         "8,-0,u\n")
UNI = ("word,lang,n\n"
       "東京,ja,1\n"
       "서울,ko,22\n"
       "café,fr,333\n"
       "café,fr,4\n"
       "🍕🍣,emoji,5\n"
       "ＡＢＣ,full,66\n"
       "plain,en,7\n")


def C(group, name, args, stdin="", files=None):
    return {"group": group, "name": name, "args": args, "stdin": stdin, "files": files or {}}


def fixed_cases():
    P = {"people.csv": PEOPLE}
    S = {"sales.txt": SALES}
    cs = []
    # ---- basic
    cs += [
        C("basic", "ws_default", ["sales.txt"], files=S),
        C("basic", "stdin_default", [], SALES),
        C("basic", "sep_pipe", ["-S", " | ", "sales.txt"], files=S),
        C("basic", "sep_empty", ["--sep=", "sales.txt"], files=S),
        C("basic", "rule", ["-r", "sales.txt"], files=S),
        C("basic", "rule_sep", ["--rule", "-S", "|", "sales.txt"], files=S),
        C("basic", "no_header", ["-H", "sales.txt"], files=S),
        C("basic", "no_header_rule", ["-H", "-r", "sales.txt"], files=S),
        C("basic", "ragged", [], "a b c\n1 2\n3 4 5 6 7\nx\n"),
        C("basic", "crlf_blank_lines", [], "k v\r\n\r\none 1\r\n\n   \n\ttwo\t22\r\n"),
        C("basic", "header_only", ["-r"], "alpha beta gamma\n"),
        C("basic", "empty_input", ["-r", "--sum"], ""),
        C("basic", "no_trailing_newline", [], "x y\nlong-value 2"),
    ]
    # ---- columns
    cs += [
        C("columns", "names", ["-d", ",", "-c", "city,name", "people.csv"], files=P),
        C("columns", "indexes", ["-d", ",", "-c", "3,1", "people.csv"], files=P),
        C("columns", "range", ["-d", ",", "-c", "2-3", "people.csv"], files=P),
        C("columns", "open_range", ["-d", ",", "-c", "3-", "people.csv"], files=P),
        C("columns", "reverse_range", ["-d", ",", "-c", "4-2", "people.csv"], files=P),
        C("columns", "duplicate", ["-d", ",", "-c", "name,1,name", "people.csv"], files=P),
        C("columns", "mixed", ["-d", ",", "--columns=score,1-2", "people.csv"], files=P),
        C("columns", "attached", ["-d,", "-cage", "people.csv"], files=P),
        C("columns", "no_header_index", ["-H", "-c", "3,1", "sales.txt"], files=S),
        C("columns", "ragged_names", ["-c", "4,1"], "a b\n1 2 3 4\n"),
        C("columns", "last_wins", ["-c", "1", "-c", "item,qty", "sales.txt"], files=S),
        C("columns", "digit_name", ["-c", "2", "-r"], "2 x\na b\n"),
    ]
    # ---- sorting
    cs += [
        C("sorting", "string", ["-s", "region", "sales.txt"], files=S),
        C("sorting", "string_case", ["-d", ",", "-s", "name", "people.csv"], files=P),
        C("sorting", "numeric", ["-s", "qty:n", "sales.txt"], files=S),
        C("sorting", "numeric_rev", ["-s", "price:nr", "sales.txt"], files=S),
        C("sorting", "numeric_vs_text", ["-s", "price:n"], SALES),
        C("sorting", "numeric_nonnum", ["-d", ",", "-s", "val:n", "-"], MIXED),
        C("sorting", "numeric_nonnum_rev", ["-d", ",", "-s", "val:rn"], MIXED),
        C("sorting", "string_rev_stable", ["-s", "qty:r"], SALES),
        C("sorting", "multi_key", ["-s", "qty:n,region", "sales.txt"], files=S),
        C("sorting", "multi_key2", ["-d", ",", "-s", "age:nr,name:r", "people.csv"], files=P),
        C("sorting", "natural", ["-s", "file:v"], FILES),
        C("sorting", "natural_rev", ["-s", "1:vr", "-c", "1"], FILES),
        C("sorting", "plain_vs_natural", ["-s", "file", "-c", "file"], FILES),
        C("sorting", "by_hidden_col", ["-c", "item", "-s", "price:n", "sales.txt"], files=S),
        C("sorting", "no_header", ["-H", "-s", "2:n,1", "sales.txt"], files=S),
        C("sorting", "numeric_ties", ["-s", "v:n"], "k v\na 1.0\nb 1\nc 01\nd -0\ne 0\nf +1\n"),
        C("sorting", "empty_cells_string", ["-d", ",", "-s", "age"], PEOPLE),
    ]
    # ---- numeric detection / alignment
    cs += [
        C("numeric", "mixed_column", ["-d", ","], MIXED),
        C("numeric", "empties_ok", ["-d", ",", "people.csv"], files=P),
        C("numeric", "forms", [], "v w\n+.5 1e5\n7. 1,000\n-12 0x1F\n.25 -\n"),
        C("numeric", "header_alignment", ["-d", ","], "a-long-header,b\n1,x\n22,y\n"),
        C("numeric", "all_empty", ["-d", ",", "-r"], "a,b\n,1\n,2\n"),
        C("numeric", "fullwidth_digits", ["-d", ","], "n,m\n１２,3\n4,5\n"),
        C("numeric", "padded_csv", ["-d", ",", "--sum"], "name , amount\n x , 12 \ny,  3.5\n  z ,\n"),
    ]
    # ---- truncation
    long_txt = "id desc\n1 short\n2 a-rather-long-description\n3 exactly10c\n"
    cs += [
        C("trunc", "basic", ["-w", "10"], long_txt),
        C("trunc", "header", ["-w", "3"], long_txt),
        C("trunc", "width1", ["-w", "1"], long_txt),
        C("trunc", "numbers", ["--max-width=4", "sales.txt"], files=S),
        C("trunc", "wide_chars", ["-d", ",", "-w", "4"], UNI),
        C("trunc", "wide_chars5", ["-d", ",", "-w5"], "x\n東京大阪福岡\nab東京\n"),
        C("trunc", "combining", ["-w", "4"], "w\ncafés\nééééé\n"),
        C("trunc", "wide_enough", ["-w", "1000"], long_txt),
        C("trunc", "footer", ["-w", "4", "--avg", "sales.txt"], files=S),
    ]
    # ---- footers
    cs += [
        C("footer", "sum_ints", ["--sum", "-c", "region,qty", "sales.txt"], files=S),
        C("footer", "sum_decimals", ["--sum", "sales.txt"], files=S),
        C("footer", "avg", ["--avg", "sales.txt"], files=S),
        C("footer", "both", ["--avg", "--sum", "-r", "sales.txt"], files=S),
        C("footer", "first_col_numeric", ["--sum", "-c", "qty,region,price", "sales.txt"], files=S),
        C("footer", "empties", ["-d", ",", "--sum", "--avg", "people.csv"], files=P),
        C("footer", "negative", ["--sum", "--avg"], "k v\na -1.5\nb 0.25\nc -3\n"),
        C("footer", "rounding", ["--avg"], "k v\na 1.005\nb 2.675\nc 0.125\n"),
        C("footer", "rounding2", ["--sum", "--avg"], "k v w\na 0.1 2\nb 0.2 3\nc 0.4 2\nd 0.15 2\n"),
        C("footer", "header_only", ["--sum", "--avg"], "a b\n"),
        C("footer", "no_header", ["-H", "--sum", "sales.txt"], files=S),
        C("footer", "sep", ["-S", "|", "--sum", "-c", "2-3", "sales.txt"], files=S),
        C("footer", "big", ["--sum", "--avg"], "k v\na 123456789012345678\nb 98765.4321\n"),
        C("footer", "neg_zero", ["--sum", "--avg"], "k v\na -0.001\nb -0.000\n"),
    ]
    # ---- unicode
    cs += [
        C("unicode", "table", ["-d", ","], UNI),
        C("unicode", "sorted", ["-d", ",", "-s", "word", "-r"], UNI),
        C("unicode", "right_aligned", ["-d", ",", "-c", "n,word", "--sum"], UNI),
        C("unicode", "header_wide", [], "名前 値\nab 1\nabcdef 2\n"),
        C("unicode", "zero_width", ["-d", ","], "a,b\nx​y,1\n️,2\nhangulᄀ,3\n"),
        C("unicode", "select_by_name", ["-d", ",", "-c", "値,名前"], "名前,値\n東,1\n"),
    ]
    # ---- input handling
    q = ('name,quote,n\n'
         '"Smith, J","He said ""hi""",1\n'
         '  plain  ,  "  kept  "  ,2\n'
         '"a"b c ,x,3\n'
         ',"",4\n')
    cs += [
        C("input", "two_files", ["a.txt", "b.txt"], files={"a.txt": "k v\nx 1\n", "b.txt": "k v\ny 2\nz 3\n"}),
        C("input", "two_files_noheader", ["-H", "a.txt", "b.txt"], files={"a.txt": "k v\nx 1\n", "b.txt": "k v\ny 2\n"}),
        C("input", "file_and_stdin", ["a.txt", "-"], "h h\nfrom stdin\n", {"a.txt": "c d\nfrom file\n"}),
        C("input", "first_file_empty", ["e.txt", "a.txt"], files={"e.txt": "\n\n", "a.txt": "k v\nx 1\n"}),
        C("input", "header_wider_later", ["a.txt", "b.txt"], files={"a.txt": "a b\n1 2\n", "b.txt": "p q r s\n3 4 5 6\n"}),
        C("input", "quotes", ["-d", ","], q),
        C("input", "semicolon", ["-d", ";"], "a;b;c\n1;;3\n;x;\n"),
        C("input", "tab", ["-d", "\\t"], "a b\tc\n1 2\t 3 \n"),
        C("input", "pipe_empty_fields", ["--delim=|"], "a|b|c\n|2|\n1||\n"),
        C("input", "ws_tabs", [], "a\t\tb   c\n1\t2 \t 3\n"),
        C("input", "dashdash", ["--", "-x.txt"], files={"-x.txt": "k\nv\n"}),
        C("input", "options_after_files", ["sales.txt", "-c", "item"], files=S),
        C("input", "spaces_in_delim_mode", ["-d", ","], "a , b\n x y , z\n"),
    ]
    # ---- errors
    cs += [
        C("errors", "unknown_long", ["--foo", "sales.txt"], files=S),
        C("errors", "unknown_short", ["-x"], SALES),
        C("errors", "bundled", ["-Hr"], SALES),
        C("errors", "missing_arg_short", ["sales.txt", "-w"], files=S),
        C("errors", "missing_arg_long", ["--sort"], SALES),
        C("errors", "flag_with_value", ["--rule=yes"], SALES),
        C("errors", "width_zero", ["-w", "0"], SALES),
        C("errors", "width_text", ["--max-width", "abc"], SALES),
        C("errors", "width_big", ["-w", "1001"], SALES),
        C("errors", "width_neg", ["-w", "-3"], SALES),
        C("errors", "delim_long", ["-d", "ab"], SALES),
        C("errors", "delim_empty", ["-d", ""], SALES),
        C("errors", "delim_nonascii", ["-d", "é"], SALES),
        C("errors", "col_unknown", ["-c", "region,nope"], SALES),
        C("errors", "col_zero", ["-c", "0"], SALES),
        C("errors", "col_too_big", ["-c", "5"], SALES),
        C("errors", "range_out", ["-c", "2-9"], SALES),
        C("errors", "empty_item", ["-c", "1,,2"], SALES),
        C("errors", "bad_flag", ["-s", "qty:x"], SALES),
        C("errors", "flag_nv", ["-s", "region,qty:nv"], SALES),
        C("errors", "empty_flags", ["-s", "qty:"], SALES),
        C("errors", "empty_col", ["-s", ":n"], SALES),
        C("errors", "dup_flag", ["-s", "qty:nrn"], SALES),
        C("errors", "sort_unknown", ["-s", "nope:n"], SALES),
        C("errors", "missing_file", ["sales.txt", "nofile.txt"], files=S),
        C("errors", "unterminated", ["-d", ",", "q.csv"], files={"q.csv": "a,b\n\n1,\"oops\n2,3\n"}),
        C("errors", "unterminated_stdin", ["-d", ","], "a,b\n1,2\n\"x,3\n"),
        C("errors", "help", ["--help"]),
        C("errors", "help_short_after", ["sales.txt", "-h", "--foo"], files=S),
        C("errors", "error_before_help", ["--foo", "--help"]),
        C("errors", "empty_input_bad_col", ["-c", "x"], ""),
    ]
    return cs


WORDS = ["apple", "Banana", "cherry", "date", "Elder", "fig", "grape", "kiwi", "lemon", "mango", "x", "zz",
         "Zebra", "alpha", "Beta", "東京", "서울", "naïve", "ü", "item7", "item10", "item2", "v1.10", "v1.9"]


def rand_cell(rng, kind, ws):
    if kind == "int":
        return str(rng.choice([rng.randint(-50, 200), rng.randint(0, 9), rng.randint(1000, 99999)]))
    if kind == "dec":
        d = rng.randint(1, 3)
        return f"{rng.uniform(-100, 1000):.{d}f}"
    if kind == "nat":
        return rng.choice(["f", "file", "v", "x-"]) + str(rng.randint(0, 120)) + rng.choice(["", "", ".txt", "b"])
    w = rng.choice(WORDS)
    if not ws and rng.random() < 0.15:
        w += rng.choice([" ", ", "]) + rng.choice(WORDS)
    return w


def random_cases(n=150, seed=20261217):
    rng = random.Random(seed)
    cs = []
    for i in range(n):
        ws = rng.random() < 0.4
        ncol = rng.randint(2, 6)
        kinds = [rng.choice(["int", "dec", "text", "text", "nat"]) for _ in range(ncol)]
        names = rng.sample(["id", "name", "qty", "price", "city", "code", "rank", "note", "total", "tag"], ncol)
        rows = []
        for _ in range(rng.randint(0, 12)):
            row = []
            for k in kinds:
                if not ws and rng.random() < 0.08:
                    row.append("")
                else:
                    row.append(rand_cell(rng, k, ws))
            if rng.random() < 0.05:
                row = row[:rng.randint(1, ncol)]
            rows.append(row)
        delim = None if ws else rng.choice([",", ",", ";", "|"])

        def fmt(cells):
            if ws:
                return " ".join(cells)
            out = []
            for c in cells:
                if delim in c or '"' in c or (c and rng.random() < 0.1):
                    out.append('"' + c.replace('"', '""') + '"')
                else:
                    out.append(c)
            return delim.join(out)
        text = "\n".join(fmt(r) for r in [names] + rows) + "\n"
        args = []
        if delim:
            args += rng.choice([["-d", delim], ["--delim=" + delim], ["-d" + delim]])
        noheader = rng.random() < 0.1
        if noheader:
            args.append("-H")
        refs = list(range(1, ncol + 1))
        if rng.random() < 0.5:
            items = []
            for _ in range(rng.randint(1, 3)):
                r = rng.random()
                j = rng.choice(refs)
                if r < 0.4 and not noheader:
                    items.append(names[j - 1])
                elif r < 0.75:
                    items.append(str(j))
                else:
                    k = rng.choice(refs)
                    items.append(f"{j}-{k}" if rng.random() < 0.7 else f"{j}-")
            args += ["-c", ",".join(items)]
        if rng.random() < 0.6:
            keys = []
            for _ in range(rng.randint(1, 2)):
                j = rng.choice(refs)
                col = names[j - 1] if (not noheader and rng.random() < 0.6) else str(j)
                flags = rng.choice(["", "", "n", "r", "nr", "v", "vr", "rn"])
                keys.append(col + (":" + flags if flags else ""))
            args += ["-s", ",".join(keys)]
        if rng.random() < 0.3:
            args += ["-w", str(rng.randint(2, 9))]
        if rng.random() < 0.2:
            args += ["-S", rng.choice([" | ", "|", " ", "\t", ""])]
        if rng.random() < 0.3:
            args.append("-r")
        if rng.random() < 0.35:
            args.append("--sum")
        if rng.random() < 0.3:
            args.append("--avg")
        if rng.random() < 0.04:
            args += ["-c", rng.choice(["nope", "0", "99", "1-99"])]
        if rng.random() < 0.03:
            args += ["-s", rng.choice(["1:q", "1:nv", ":r"])]
        if rng.random() < 0.5:
            cs.append(C("random", f"r{i:03d}", args, text))
        else:
            cs.append(C("random", f"r{i:03d}", args + ["data.txt"], "", {"data.txt": text}))
    return cs


def run_case(binary, case, tmp):
    d = tempfile.mkdtemp(dir=tmp)
    for name, content in case["files"].items():
        with open(os.path.join(d, name), "w", encoding="utf-8", newline="") as f:
            f.write(content)
    env = dict(os.environ, LC_ALL="C.UTF-8")
    p = subprocess.run([binary] + case["args"], cwd=d, input=case["stdin"].encode(), capture_output=True,
                       timeout=10, env=env)
    shutil.rmtree(d, ignore_errors=True)
    return p.returncode, p.stdout.decode("utf-8", "surrogateescape"), p.stderr.decode("utf-8", "surrogateescape")


def main():
    tmp = tempfile.mkdtemp(prefix="tabfmt-golden-")
    binary = os.path.join(tmp, "tabfmt")
    subprocess.run(["gcc", "-O2", "-s", "-o", binary, os.path.join(HERE, "src", "tabfmt.c")], check=True)
    golden_path = os.path.join(HERE, "golden.json")
    if "--verify" in sys.argv:
        cases = json.load(open(golden_path))
        bad = 0
        for c in cases:
            rc, out, err = run_case(binary, c, tmp)
            if (rc, out, err) != (c["exit"], c["stdout"], c["stderr"]):
                bad += 1
                print("MISMATCH", c["group"], c["name"])
        print(f"verified {len(cases)} cases, {bad} mismatches")
        shutil.rmtree(tmp, ignore_errors=True)
        sys.exit(1 if bad else 0)
    cases = fixed_cases() + random_cases()
    for c in cases:
        c["exit"], c["stdout"], c["stderr"] = run_case(binary, c, tmp)
    json.dump(cases, open(golden_path, "w"), ensure_ascii=False, indent=0)
    from collections import Counter
    print(Counter(c["group"] for c in cases))
    print("exit codes:", Counter((c["group"] == "random", c["exit"]) for c in cases))
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
