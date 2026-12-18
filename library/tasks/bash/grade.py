import gzip, json, os, re, shutil, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work, run

HERE = os.path.dirname(os.path.abspath(__file__))
G = json.load(open(f"{HERE}/hidden/golden.json"))
POINTS = {"sample": 3, "n1": 1, "since": 2, "since_dec": 1, "stdin": 1, "edge": 2, "edge_since_year": 1,
          "gz_multi": 2, "ties": 1}
ERRORS = ["err_n", "err_opt", "err_since", "err_missing_val", "err_nofile"]


def grade(w):
    c = Card("bash")
    script = f"{w}/logstat.sh"
    src = open(script).read() if os.path.exists(script) else ""
    banned = re.findall(r"\b(python3?|perl|ruby|node)\b", src)
    c.add("logstat.sh exists, pure Bash (no python/perl/ruby/node)", src and not banned, 1, banned)
    ok_head = os.access(script, os.X_OK) and src.startswith("#!/usr/bin/env bash") and "set -euo pipefail" in src
    c.add("executable, shebang, set -euo pipefail", ok_head, 1)
    usable = bool(src) and not banned
    t = copy_work(w)
    open(f"{t}/edge1.log", "w").write(G["edge1"])
    with gzip.open(f"{t}/edge2.log.gz", "wt") as f:
        f.write(G["edge2"])
    shutil.copy(f"{HERE}/starter/access.log", f"{t}/access.log")
    os.chmod(f"{t}/logstat.sh", 0o755) if os.path.exists(f"{t}/logstat.sh") else None

    def go(case):
        g = G["gold"][case]
        stdin = open(f"{t}/{g['stdin']}") if g["stdin"] else subprocess.DEVNULL
        try:
            p = subprocess.run(["bash", "logstat.sh", *g["args"]], cwd=t, stdin=stdin, capture_output=True,
                               text=True, timeout=30)
            return p.returncode, p.stdout, g
        except subprocess.TimeoutExpired:
            return 124, "", g
    for case, pts in POINTS.items():
        rc, out, g = go(case) if usable else (None, "", G["gold"][case])
        c.add(f"output: {case} {' '.join(g['args'])}", usable and rc == 0 and out == g["out"], pts,
              repr(out[-120:]))
    errs = [(case, go(case)[0] if usable else None) for case in ERRORS]
    good = sum(1 for case, rc in errs if rc == G["gold"][case]["rc"])
    c.add("error exit codes (usage 2 / missing file 1)", good == len(ERRORS), 3, errs)
    rc, out, err = run(["bash", "test_logstat.sh"], t, timeout=120) if os.path.exists(f"{t}/test_logstat.sh") else (1, "", "missing")
    c.add("test_logstat.sh exists and passes", rc == 0, 1, (out + err)[-150:])
    shutil.rmtree(os.path.dirname(t), ignore_errors=True)
    return c.finish()


if __name__ == "__main__":
    grade(sys.argv[1])
