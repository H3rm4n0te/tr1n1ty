#!/usr/bin/env python3
"""check-refs.py [tasks...]: grade every reference/<task> (and optionally starter with --starter) on a temp copy."""
import importlib.util, io, contextlib, json, os, shutil, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
tasks = args or list(json.load(open(os.path.join(HERE, "catalog.json")))["tasks"])
kinds = ["reference"] + (["starter"] if "--starter" in sys.argv else [])
for t in tasks:
    spec = importlib.util.spec_from_file_location("g_" + t.replace("-", "_"), os.path.join(HERE, "tasks", t, "grade.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    for k in kinds:
        src = os.path.join(HERE, "reference", t) if k == "reference" else os.path.join(HERE, "tasks", t, "starter")
        tmp = tempfile.mkdtemp(prefix=f"libchk-{t}-"); w = os.path.join(tmp, t)
        shutil.copytree(src, w, ignore=shutil.ignore_patterns("_build", ".build", "__pycache__", "grade.json", "suite-grade.json"))
        setup = os.path.join(HERE, "tasks", t, "setup.sh")
        if k == "starter" and os.access(setup, os.X_OK):
            subprocess.run([setup, w], capture_output=True)
        buf = io.StringIO(); t0 = time.time()
        try:
            with contextlib.redirect_stdout(buf):
                r = m.grade(w)
            res = f"{r['points']}/{r['max']}"
        except Exception as e:
            res = f"ERROR {e!r}"
        print(f"{t:<15} {k:<9} {res:<10} {time.time()-t0:6.1f}s", flush=True)
        shutil.rmtree(tmp, ignore_errors=True)
