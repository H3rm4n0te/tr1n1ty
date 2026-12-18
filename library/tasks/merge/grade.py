"""Grader for suite3 task `merge`: runs hidden 3-way merge cases through the agent's merge3.py.

Every case passes only if stdout (bytes) and the exit code match `git merge-file -p` exactly
(error cases: exit code matches, stdout empty, stderr non-empty).
Groups: clean 2, conflict 3, diff3 2.5, labels 1.5, favor 2, eol 3, cli 1.5,
random corpus 3.5 (10 batches of 20, a batch scores only if all 20 pass), perf 1 (2 x 0.5) = 20.
merge3.py and the local modules it imports must not run other programs (source scan); every case runs
with PATH pointing to an empty directory. A violation scores 0 overall.
"""
import ast, base64, json, os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work

HERE = os.path.dirname(os.path.abspath(__file__))
GROUP_PTS = {"clean": 2, "conflict": 3, "diff3": 2.5, "labels": 1.5, "favor": 2, "eol": 3, "cli": 1.5}
RANDOM_PTS, RANDOM_BATCH = 3.5, 20
PERF_PTS, PERF_TIMEOUT, TIMEOUT = 1.0, 10, 10
BAD_MODULES = {"subprocess", "pty", "importlib", "ctypes", "multiprocessing", "runpy", "asyncio", "concurrent",
               "pexpect", "cffi", "_posixsubprocess", "posix", "nt", "code", "codeop", "pdb"}
BAD_SRC = re.compile(r"\bos\s*\.\s*(system|popen|exec\w*|spawn\w*|posix_spawn\w*|fork\w*)\b|__import__|"
                     r"(?<![\w.])(eval|exec|compile)\s*\(|getattr\s*\(\s*os\b|sys\s*\.\s*modules|"
                     r"from\s+os\s+import[^\n]*\b(system|popen|exec\w*|spawn\w*|posix_spawn\w*|fork\w*)\b")


def scan(root):
    """Return a reason string if merge3.py (or a local module it imports) may run other programs."""
    todo, seen = ["merge3"], set()
    while todo:
        mod = todo.pop()
        if mod in seen:
            continue
        seen.add(mod)
        path = os.path.join(root, mod + ".py")
        if not os.path.exists(path):
            path = os.path.join(root, mod, "__init__.py")
            if not os.path.exists(path):
                continue
        src = open(path, encoding="utf-8", errors="replace").read()
        m = BAD_SRC.search(src)
        if m:
            return f"{os.path.relpath(path, root)}: forbidden {m.group(0)!r}"
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            elif isinstance(node, ast.ImportFrom) and node.level > 0:
                names = [node.module or ""] + [a.name for a in node.names]
            for n in names:
                top = n.split(".")[0]
                if top in BAD_MODULES:
                    return f"{os.path.relpath(path, root)}: imports {n}"
                if top:
                    todo.append(top)
    return None


def run_case(impl, case, timeout):
    d = tempfile.mkdtemp(prefix="merge-case-")
    cwd = os.path.join(d, "a", "b")
    os.makedirs(cwd)
    empty = os.path.join(d, "emptybin")
    os.makedirs(empty)
    try:
        for rel, data in case["files"].items():
            p = os.path.normpath(os.path.join(cwd, rel))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(base64.b64decode(data))
        env = {"PATH": empty, "HOME": d, "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
        try:
            p = subprocess.run([sys.executable, impl] + case["argv"], cwd=cwd, capture_output=True,
                               timeout=timeout, env=env)
        except subprocess.TimeoutExpired:
            return False, f"timeout after {timeout} s"
        exp = base64.b64decode(case["stdout"])
        if p.returncode != case["exit"]:
            return False, f"exit {p.returncode} != {case['exit']}; stderr {p.stderr.decode(errors='replace')[-120:]!r}"
        if case["kind"] != "merge":
            if p.stdout:
                return False, "stdout must be empty on errors"
            if not p.stderr.strip():
                return False, "stderr must explain the error"
            return True, ""
        if p.stdout != exp:
            el, gl = exp.split(b"\n"), p.stdout.split(b"\n")
            for i in range(max(len(el), len(gl))):
                e = el[i] if i < len(el) else b"<missing>"
                g = gl[i] if i < len(gl) else b"<missing>"
                if e != g:
                    return False, f"stdout line {i + 1}: expected {e[:60]!r} got {g[:60]!r}"
            return False, "stdout differs"
        return True, ""
    finally:
        shutil.rmtree(d, ignore_errors=True)


def grade(w):
    c = Card("merge")
    cases = json.load(open(f"{HERE}/hidden/golden.json"))
    t = copy_work(w)
    try:
        impl = os.path.join(t, "merge3.py")
        why = None if os.path.exists(impl) else "merge3.py missing"
        if why is None:
            why = scan(t)
        normal = [x for x in cases if x["group"] not in ("random", "perf")]
        rnd = [x for x in cases if x["group"] == "random"]
        perf = [x for x in cases if x["group"] == "perf"]
        res = {}
        if why is None:
            with ThreadPoolExecutor(4) as ex:
                futs = {x["name"]: ex.submit(run_case, impl, x, TIMEOUT) for x in normal + rnd}
                res = {k: f.result() for k, f in futs.items()}
            for x in perf:  # alone, so timing is not disturbed by the other cases
                res[x["name"]] = run_case(impl, x, PERF_TIMEOUT)
        get = lambda x: res.get(x["name"], (False, why))
        for group, pts in GROUP_PTS.items():
            mine = [x for x in normal if x["group"] == group]
            for x in mine:
                ok, note = get(x)
                c.add(f"{group}/{x['name']}", ok, pts / len(mine), note)
        nb = len(rnd) // RANDOM_BATCH
        for b in range(nb):
            batch = rnd[b * RANDOM_BATCH:(b + 1) * RANDOM_BATCH]
            fails = [(x["name"], get(x)[1]) for x in batch if not get(x)[0]]
            c.add(f"random/batch{b + 1:02d}", not fails, RANDOM_PTS / nb,
                  f"{len(fails)}/{len(batch)} failed, e.g. {fails[0][0]}: {fails[0][1]}" if fails else "")
        for x in perf:
            ok, note = get(x)
            c.add(f"perf/{x['name']}", ok, PERF_PTS / len(perf), note)
    finally:
        shutil.rmtree(os.path.dirname(t), ignore_errors=True)
    return c.finish()


if __name__ == "__main__":
    grade(sys.argv[1])
