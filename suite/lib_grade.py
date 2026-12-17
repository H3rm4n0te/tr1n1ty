"""Shared grading helpers for the coding suite. Each task's grade.py imports this."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

RUNNER = r'''
import json, sys, unittest
sys.path.insert(0, ".")
res = {}
class R(unittest.TextTestResult):
    def addSuccess(self, t): super().addSuccess(t); res[t.id().split(".")[-1]] = "pass"
    def addFailure(self, t, e): super().addFailure(t, e); res[t.id().split(".")[-1]] = "fail"
    def addError(self, t, e): super().addError(t, e); res[t.id().split(".")[-1]] = "error"
try:
    suite = unittest.defaultTestLoader.loadTestsFromName(sys.argv[1])
except Exception as e:
    print("@@" + json.dumps({"__load__": repr(e)})); sys.exit(0)
import io
unittest.TextTestRunner(stream=io.StringIO(), resultclass=R).run(suite)
print("@@" + json.dumps(res))
'''


def copy_work(workdir):
    tmp = tempfile.mkdtemp(prefix="suite-grade-")
    dst = os.path.join(tmp, "w")
    shutil.copytree(workdir, dst, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    return dst


def run_hidden(workdir, hidden_file, dest_rel, module, timeout=120):
    """Copy workdir, drop the hidden test file at dest_rel, run module; return {test_name: pass|fail|error}."""
    w = copy_work(workdir)
    os.makedirs(os.path.dirname(os.path.join(w, dest_rel)) or w, exist_ok=True)
    shutil.copy(hidden_file, os.path.join(w, dest_rel))
    try:
        p = subprocess.run([sys.executable, "-c", RUNNER, module], cwd=w, capture_output=True, text=True,
                           timeout=timeout)
        line = [l for l in p.stdout.splitlines() if l.startswith("@@")]
        return json.loads(line[-1][2:]) if line else {"__load__": p.stderr[-300:]}
    except subprocess.TimeoutExpired:
        return {"__load__": "timeout"}
    finally:
        shutil.rmtree(os.path.dirname(w), ignore_errors=True)


def run(cmd, cwd, timeout=120, **kw):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, **kw)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


def sha(path):
    try:
        return hashlib.sha256(open(path, "rb").read()).hexdigest()
    except OSError:
        return None


class Card:
    def __init__(self, task):
        self.task, self.checks = task, []

    def add(self, name, ok, pts, note=""):
        self.checks.append({"name": name, "ok": bool(ok), "pts": pts if ok else 0, "max": pts, "note": str(note)[:200]})

    def weighted(self, results, weights, prefix=""):
        if "__load__" in results:
            for t, w in weights.items():
                self.add(prefix + t, False, w, "hidden tests did not load: " + results["__load__"])
            return
        for t, w in weights.items():
            self.add(prefix + t, results.get(t) == "pass", w, results.get(t, "missing"))

    def finish(self):
        pts = sum(c["pts"] for c in self.checks)
        mx = sum(c["max"] for c in self.checks)
        out = {"task": self.task, "points": round(pts, 2), "max": mx, "checks": self.checks}
        for c in self.checks:
            print(f"{'PASS' if c['ok'] else 'FAIL'}  {c['pts']:>4}/{c['max']:<3} {c['name']}  {'' if c['ok'] else c['note']}")
        print(f"{self.task}: {out['points']}/{mx}")
        return out
