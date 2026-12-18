"""Grader for bin-format: KRA binary archive reader/writer (Python, stdlib only).

Scoring (20 points):
  API unit tests (hidden/test_api.py)                                                     2.5
    uvarint ok .25, uvarint errors .25, zigzag .25, crc32 .25, klz_compress vectors .75,
    klz round trip .25, klz_decompress errors .5
  unpack of 10 golden archives (v2 raw/lz, v1, edge values), values + types compared       4
  list (3 golden, exact text) .5, cat (8 cases incl. not found) .5, CLI usage/io errors .5   1.5
  pack byte-identical: --codec raw (6 inputs) 2, --codec lz (8 inputs) 2                   4
  pack bad input (18 cases): exit 11, "error: bad input:", no output file                  1
  seeded random round trips (3 seeds x 2 codecs): pack, unpack equal, verify OK            1
  corruption (48 archives, one defect each, verify/unpack/list/cat): exit code, stderr
    "error: KIND:" one line, empty stdout, 10 s limit                                       3.5
  performance: pack raw 3M records exact bytes <= 60 s & 300 MB RSS                         1
               verify / list / cat / unpack of the ~55 MB archive, each <= 60 s & 300 MB     1 (.25 each)
               pack --codec lz of 200k records exact bytes <= 30 s                           .5
"""
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work, run_hidden  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
HID = os.path.join(HERE, "hidden")
GEN = os.path.join(HERE, "starter", "gen_big.py")
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C.UTF-8"}
ENV["PATH"] = os.path.expanduser("~/.local/bin") + os.pathsep + ENV.get("PATH", "")

WRAP = r'''
import json, resource, subprocess, sys, time
out, err, timeout = sys.argv[1], sys.argv[2], float(sys.argv[3])
t = time.monotonic()
try:
    with open(out, "wb") as o, open(err, "wb") as e:
        rc = subprocess.run(sys.argv[4:], stdout=o, stderr=e, timeout=timeout).returncode
except subprocess.TimeoutExpired:
    rc = 124
print(json.dumps({"rc": rc, "secs": time.monotonic() - t,
                  "rss_mb": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024}))
'''

EXIT_CODES = {"not found": 1, "usage": 2, "bad magic": 3, "unsupported version": 4, "truncated": 5, "bad crc": 6,
              "bad varint": 7, "offset out of range": 8, "unknown record type": 9, "corrupt": 10, "bad input": 11,
              "io": 12}
API_WEIGHTS = {"test_uvarint_ok": .25, "test_uvarint_errors": .25, "test_zigzag": .25, "test_crc32": .25,
               "test_klz_compress_vectors": .75, "test_klz_roundtrip": .25, "test_klz_decompress_errors": .5}


def cli(w, args, timeout=20, stdin=None):
    try:
        p = subprocess.run([sys.executable, "kra.py", *args], cwd=w, capture_output=True, timeout=timeout, env=ENV)
        return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


def measured(w, args, out, timeout):
    errf = out + ".err"
    try:
        p = subprocess.run([sys.executable, "-c", WRAP, out, errf, str(timeout), sys.executable, "kra.py", *args],
                           cwd=w, capture_output=True, text=True, timeout=timeout + 30, env=ENV)
        r = json.loads(p.stdout.strip().splitlines()[-1])
    except Exception as e:  # noqa: BLE001
        r = {"rc": 125, "secs": 0, "rss_mb": 0, "why": repr(e)[:100]}
    try:
        r["stderr"] = open(errf, "rb").read()[-200:].decode("utf-8", "replace")
    except OSError:
        r["stderr"] = ""
    return r


def sha_file(p):
    h = hashlib.sha256()
    try:
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
    except OSError:
        return None
    return h.hexdigest()


def _norm(o):
    if isinstance(o, bool):
        return ("B", o)
    if isinstance(o, int):
        return ("I", o)
    if isinstance(o, dict):
        return {k: _norm(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_norm(v) for v in o]
    return o


def parse_lines(text):
    """JSON lines -> normalized values (types kept, -0.0 distinguished). Raises ValueError on bad JSON."""
    res = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        res.append(_norm(json.loads(line, parse_float=lambda s: ("F", float(s).hex()),
                                    parse_constant=lambda s: ("C", s))))
    return res


def compare_jsonl(got_text, want_text):
    try:
        got = parse_lines(got_text)
    except ValueError as e:
        return False, f"output is not JSON lines: {str(e)[:80]}"
    want = parse_lines(want_text)
    if got == want:
        return True, ""
    for i, (g, x) in enumerate(zip(got, want)):
        if g != x:
            return False, f"line {i + 1}: got {str(g)[:70]} want {str(x)[:70]}"
    return False, f"{len(got)} lines, expected {len(want)}"


def compare_files(got_path, want_path):
    """Streaming version of compare_jsonl for big files (non-blank lines compared one by one)."""
    def lines(p):
        with open(p, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.strip():
                    yield line
    try:
        for g, x in __import__("itertools").zip_longest(lines(got_path), lines(want_path)):
            if g is None or x is None or parse_lines(g) != parse_lines(x):
                return False
    except ValueError:
        return False
    return True


def err_ok(rc, out, err, kind, code):
    lines = err.strip("\n").split("\n") if err.strip() else []
    if rc != code:
        return False, f"exit {rc} != {code}; stderr {err.strip()[-120:]!r}"
    if out:
        return False, f"stdout not empty: {out[:60]!r}"
    if len(lines) != 1 or not lines[0].startswith(f"error: {kind}:"):
        return False, f"stderr {err.strip()[-120:]!r}, want one line 'error: {kind}: ...'"
    return True, ""


def grade(workdir):
    c = Card("bin-format")
    w = copy_work(workdir)
    tmp = tempfile.mkdtemp(prefix="binfmt-")
    try:
        gold = os.path.join(tmp, "golden")
        shutil.copytree(os.path.join(HID, "golden"), gold)
        cases = json.load(open(os.path.join(gold, "cases.json"), encoding="utf-8"))
        has = os.path.isfile(os.path.join(w, "kra.py"))

        # ------------------------------------------------------------ API
        if has:
            os.environ["KRA_HIDDEN_VECTORS"] = os.path.join(gold, "klz_vectors.json")
            res = run_hidden(w, os.path.join(HID, "test_api.py"), "test_hidden_api.py", "test_hidden_api", timeout=120)
        else:
            res = {"__load__": "kra.py missing"}
        c.weighted(res, API_WEIGHTS, prefix="api/")

        # ------------------------------------------------------------ unpack goldens
        each = 4 / len(cases["decode"])
        for name in cases["decode"]:
            rc, out, err = cli(w, ["unpack", os.path.join(gold, "decode", name + ".kra")])
            if rc != 0:
                ok, note = False, f"exit {rc}: {err.strip()[-120:]}"
            else:
                ok, note = compare_jsonl(out, open(os.path.join(gold, "decode", name + ".jsonl"), encoding="utf-8").read())
            c.add(f"unpack/{name}", ok, each, note)

        # ------------------------------------------------------------ list / cat / cli errors
        each = .5 / len(cases["list"])
        for cs in cases["list"]:
            rc, out, err = cli(w, ["list", os.path.join(gold, cs["file"])])
            ok = rc == 0 and out == cs["stdout"]
            note = f"exit {rc} {err.strip()[-80:]}" if rc else f"got {out[:120]!r}"
            c.add(f"list/{os.path.basename(cs['file'])}", ok, each, note)
        each = .5 / len(cases["cat"])
        for i, cs in enumerate(cases["cat"]):
            rc, out, err = cli(w, ["cat", os.path.join(gold, cs["file"])] + cs["args"])
            if "exit" in cs:
                ok, note = err_ok(rc, out, err, cs["kind"], cs["exit"])
            elif rc != 0:
                ok, note = False, f"exit {rc}: {err.strip()[-100:]}"
            else:
                ok, note = compare_jsonl(out, cs["stdout"])
                ok = ok and len(out.strip().split("\n")) == 1
            c.add(f"cat/{i}:{' '.join(cs['args'])}", ok, each, note)
        f2 = os.path.join(gold, "decode", "v2_edge_raw.kra")
        missing = os.path.join(tmp, "does-not-exist.kra")
        usage = [([], "usage", 2), (["frobnicate", f2], "usage", 2), (["verify"], "usage", 2),
                 (["verify", missing], "io", 12), (["cat", f2, "edge", "-1"], "usage", 2),
                 (["cat", f2, "edge", "x1"], "usage", 2),
                 (["pack", os.path.join(gold, "pack", "edge.jsonl"), os.path.join(tmp, "u.kra"), "--codec", "zip"], "usage", 2),
                 (["pack", os.path.join(tmp, "missing.jsonl"), os.path.join(tmp, "u2.kra")], "io", 12)]
        each = .5 / len(usage)
        for args, kind, code in usage:
            rc, out, err = cli(w, args)
            ok, note = err_ok(rc, out, err, kind, code)
            c.add(f"cli/{' '.join(a if '/' not in a else os.path.basename(a) for a in args) or '(no args)'}", ok, each, note)

        # ------------------------------------------------------------ pack goldens
        raw_cases = [(p["name"], "raw") for p in cases["pack"] if "raw" in p["codecs"]]
        lz_cases = [(p["name"], "lz") for p in cases["pack"] if "lz" in p["codecs"]]
        for group, pts in ((raw_cases, 2), (lz_cases, 2)):
            each = pts / len(group)
            for name, codec in group:
                out = os.path.join(tmp, f"pack-{name}-{codec}.kra")
                rc, so, err = cli(w, ["pack", os.path.join(gold, "pack", name + ".jsonl"), out, "--codec", codec], timeout=60)
                want = open(os.path.join(gold, "pack", f"{name}.{codec}.kra"), "rb").read()
                if rc != 0:
                    ok, note = False, f"exit {rc}: {err.strip()[-100:]}"
                else:
                    got = open(out, "rb").read() if os.path.exists(out) else None
                    ok = got == want
                    if got is None:
                        note = "no output file"
                    elif not ok:
                        k = next((i for i in range(min(len(got), len(want))) if got[i] != want[i]), min(len(got), len(want)))
                        note = f"{len(got)} bytes vs {len(want)}; first difference at offset {k}"
                    else:
                        note = ""
                c.add(f"pack-{codec}/{name}", ok, each, note)

        # ------------------------------------------------------------ bad input
        each = 1 / len(cases["badinput"])
        for name in cases["badinput"]:
            out = os.path.join(tmp, f"bad-{name}.kra")
            rc, so, err = cli(w, ["pack", os.path.join(gold, "badinput", name + ".jsonl"), out])
            ok, note = err_ok(rc, so, err, "bad input", 11)
            if ok and os.path.exists(out):
                ok, note = False, "output file left behind"
            c.add(f"badinput/{name}", ok, each, note)

        # ------------------------------------------------------------ random round trips
        sys.path.insert(0, HID)
        import make_golden as MG  # noqa: E402
        import random
        each = 1 / 6
        for seed in (101, 202, 303):
            rnd = random.Random(seed)
            chunks = [{"name": f"c{i}-{rnd.randrange(10**6)}", "recs": [MG.rand_rec(rnd) for _ in range(rnd.randrange(0, 80))]}
                      for i in range(rnd.randrange(1, 6))]
            if seed == 202:
                chunks += [{"name": "rep", "recs": MG.repetitive(rnd, 200)}]
            text = MG.jsonl(chunks)
            src = os.path.join(tmp, f"rt{seed}.jsonl")
            open(src, "w", encoding="utf-8").write(text)
            for codec in ("raw", "lz"):
                out = os.path.join(tmp, f"rt{seed}-{codec}.kra")
                rc, so, err = cli(w, ["pack", src, out, "--codec", codec], timeout=60)
                if rc != 0:
                    c.add(f"roundtrip/{seed}-{codec}", False, each, f"pack exit {rc}: {err.strip()[-80:]}")
                    continue
                rc, so, err = cli(w, ["unpack", out])
                ok, note = (False, f"unpack exit {rc}: {err.strip()[-80:]}") if rc else compare_jsonl(so, text)
                if ok:
                    total = sum(len(ch["recs"]) for ch in chunks)
                    rc, so, err = cli(w, ["verify", out])
                    want = f"OK version=2 chunks={len(chunks)} records={total}\n"
                    ok, note = rc == 0 and so == want, f"verify gave {rc} {so[:60]!r}"
                c.add(f"roundtrip/{seed}-{codec}", ok, each, note)

        # ------------------------------------------------------------ corruption
        each = 3.5 / len(cases["corrupt"])

        def run_corrupt(cs):
            f = os.path.join(gold, "corrupt", cs["name"] + ".kra")
            args = [cs["cmd"], f] + (["alpha", "0"] if cs["cmd"] == "cat" else [])
            rc, out, err = cli(w, args, timeout=10)
            if rc == 124:
                return False, "timeout (10 s)"
            return err_ok(rc, out, err, cs["kind"], EXIT_CODES[cs["kind"]])

        with concurrent.futures.ThreadPoolExecutor(3) as ex:
            results = list(ex.map(run_corrupt, cases["corrupt"]))
        for cs, (ok, note) in zip(cases["corrupt"], results):
            c.add(f"corrupt/{cs['name']} ({cs['cmd']}, {cs['kind']})", ok, each, note)

        # ------------------------------------------------------------ performance
        L = json.load(open(os.path.join(HID, "large.json"), encoding="utf-8"))
        big = os.path.join(tmp, "big.jsonl")
        subprocess.run([sys.executable, GEN, big, "--seed", str(L["big_seed"])], check=True, timeout=120, env=ENV)
        big_kra = os.path.join(tmp, "big.kra")

        def limits(r, secs, mb):
            if r["rc"] == 124:
                return False, f"killed after {secs + 5} s"
            if r["rc"] != 0:
                return False, f"exit {r['rc']}: {r['stderr'].strip()[-100:]}"
            if r["secs"] > secs:
                return False, f"{r['secs']:.1f} s > {secs} s"
            if r["rss_mb"] > mb:
                return False, f"peak RSS {r['rss_mb']:.0f} MB > {mb} MB ({r['secs']:.1f} s)"
            return True, f"{r['secs']:.1f} s, {r['rss_mb']:.0f} MB"

        r = measured(w, ["pack", big, big_kra], os.path.join(tmp, "pack.out"), 65) if has else {"rc": 1, "stderr": "no kra.py"}
        ok, note = limits(r, 60, 300)
        exact = sha_file(big_kra) == L["big_kra_sha"]
        if ok and not exact:
            ok, note = False, "archive bytes differ from the golden archive (" + note + ")"
        c.add("perf/pack raw 3M records <= 60 s, 300 MB, exact bytes", ok, 1, note)
        if not exact:  # read tests need a correct archive: build it with the reference
            sys.path.insert(0, HID)
            import kra_ref
            if os.path.exists(big_kra):
                os.unlink(big_kra)
            kra_ref.write_archive(big, big_kra, "raw")
        slow = False
        cat_args = L["cat_args"]
        for name, args in (("verify", ["verify", big_kra]), ("list", ["list", big_kra]),
                           ("cat", ["cat", big_kra] + cat_args), ("unpack", ["unpack", big_kra])):
            if slow:
                c.add(f"perf/{name} <= 60 s, 300 MB", False, .25, "skipped: an earlier read command hit the time limit")
                continue
            out = os.path.join(tmp, f"perf-{name}.out")
            r = measured(w, args, out, 65) if has else {"rc": 1, "stderr": "no kra.py"}
            ok, note = limits(r, 60, 300)
            slow = r["rc"] == 124
            if ok:
                data_ok = True
                if name == "verify":
                    data_ok = open(out, encoding="utf-8", errors="replace").read() == L["verify_stdout"]
                elif name == "list":
                    data_ok = hashlib.sha256(open(out, "rb").read()).hexdigest() == L["list_stdout_sha"]
                elif name == "cat":
                    data_ok = compare_jsonl(open(out, encoding="utf-8", errors="replace").read(), L["cat_stdout"])[0]
                elif sha_file(out) != L["big_jsonl_sha"]:
                    data_ok = compare_files(out, big)
                if not data_ok:
                    ok, note = False, "wrong output (" + note + ")"
            c.add(f"perf/{name} <= 60 s, 300 MB", ok, .25, note)
            try:
                os.unlink(out)
            except OSError:
                pass
        lzin = os.path.join(tmp, "lz.jsonl")
        subprocess.run([sys.executable, GEN, lzin, "--seed", str(L["lz_seed"]), "--records", str(L["lz_records"])],
                       check=True, timeout=60, env=ENV)
        lzout = os.path.join(tmp, "lz.kra")
        r = measured(w, ["pack", lzin, lzout, "--codec", "lz"], os.path.join(tmp, "lz.out"), 35) if has else {"rc": 1, "stderr": "no kra.py"}
        ok, note = limits(r, 30, 10**6)
        if ok and sha_file(lzout) != L["lz_kra_sha"]:
            ok, note = False, "archive bytes differ from the golden archive (" + note + ")"
        c.add("perf/pack lz 200k records <= 30 s, exact bytes", ok, .5, note)
        return c.finish()
    finally:
        shutil.rmtree(os.path.dirname(w), ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    t0 = time.time()
    grade(sys.argv[1])
    print(f"grading time {time.time() - t0:.1f} s")
