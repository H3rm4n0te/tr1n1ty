#!/usr/bin/env python3
"""tr1n1ty dashboard: live llama-server status, benchmark history, coding-suite results and an agent-run browser.

Settings (environment variables, all optional):
  TR1N1TY_HOST / TR1N1TY_PORT   where the dashboard listens (default 127.0.0.1:8099)
  TR1N1TY_LLAMA_URL             llama-server base URL (default http://127.0.0.1:8080); router mode is supported
  TR1N1TY_LLAMA_UNIT            systemd unit of llama-server, for the "recent requests" table
  TR1N1TY_LLAMA_USER=1          that unit is a user unit
  TR1N1TY_WORK                  agent work folders (default <repo>/runs)

Pages: /  (status + results), /runs (agent runs browser)
API:   /api/status /api/requests /api/suite /api/bench /api/agentruns /api/agenttask /api/agentfile
"""
import json, os, re, subprocess, threading, time, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
RES = os.path.join(REPO, "results")
BENCH = os.path.join(RES, "bench-results.jsonl")
SUITE = os.path.join(RES, "suite-results.jsonl")
SANITY = os.path.join(RES, "sanity.jsonl")
WORK = os.environ.get("TR1N1TY_WORK") or os.path.join(REPO, "runs")
LLAMA_URL = os.environ.get("TR1N1TY_LLAMA_URL", "http://127.0.0.1:8080").rstrip("/")
LLAMA_UNIT = os.environ.get("TR1N1TY_LLAMA_UNIT", "")
LLAMA_USER = os.environ.get("TR1N1TY_LLAMA_USER", "0") == "1"
SERVERS = [{"key": "llama", "name": "llama-server", "where": urllib.parse.urlparse(LLAMA_URL).netloc, "url": LLAMA_URL}]
_gpu_cache = {"t": 0, "data": []}
_prev = {}  # (server, slot) -> progress tracking
_lock = threading.Lock()


def get_json(url, timeout=2):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def model_name(path):
    b = os.path.basename(path or "")
    b = re.sub(r"-\d{5}-of-\d{5}", "", b).replace(".gguf", "")
    return b.replace("-UD-", " UD-") or None


def server_status(s):
    out = {k: s[k] for k in ("key", "name", "where", "url")}
    try:
        out["healthy"] = get_json(s["url"] + "/health").get("status") == "ok"
    except Exception:
        out["healthy"] = False
    q = ""  # router mode: per-model endpoints need ?model=<loaded model id>
    if out["healthy"]:
        try:
            props = get_json(s["url"] + "/props")
            if props.get("role") == "router":
                ids = [m["id"] for m in get_json(s["url"] + "/models").get("data", [])
                       if (m.get("status") or {}).get("value") in ("loaded", "loading")]
                if not ids:
                    out["name"] = "no model loaded (router)"
                    out["slots"] = []
                    return out
                out["model_id"] = ids[0]
                q = "?model=" + urllib.parse.quote(ids[0])
                props = get_json(s["url"] + "/props" + q)
            out["name"] = model_name(props.get("model_path")) or s["name"]
        except Exception:
            pass
    out["slots"] = []
    if not out["healthy"]:
        return out
    try:
        slots = get_json(s["url"] + "/slots" + q)
    except Exception:
        return out
    now = time.time()
    for sl in slots:
        nt = sl.get("next_token") or {}
        if isinstance(nt, list):
            nt = nt[0] if nt else {}
        done = sl.get("n_prompt_tokens_processed", 0) or 0
        dec = nt.get("n_decoded", 0) or 0
        busy = bool(sl.get("is_processing"))
        # Counters move in ubatch-sized jumps (2048 tokens), so speeds are averages since the
        # request (or its answer phase) started, not per-refresh deltas.
        key = (s["key"], sl["id"])
        rate_p = rate_g = None
        elapsed = 0.0
        with _lock:
            st = _prev.get(key)
            if not busy:
                _prev.pop(key, None)
            else:
                if not st or st["task"] != sl.get("id_task"):
                    st = _prev[key] = {"task": sl.get("id_task"), "start": now, "base": done, "gen_start": None, "gen_base": 0}
                if dec > 0 and st["gen_start"] is None:
                    st["gen_start"], st["gen_base"] = now, dec
                elapsed = now - st["start"]
                prompt_end = st["gen_start"] or now
                if done > st["base"] and prompt_end > st["start"]:
                    rate_p = (done - st["base"]) / (prompt_end - st["start"])
                if st["gen_start"] and now - st["gen_start"] >= 2 and dec > st["gen_base"]:
                    rate_g = (dec - st["gen_base"]) / (now - st["gen_start"])
        out["slots"].append({
            "id": sl["id"], "busy": busy, "n_ctx": sl.get("n_ctx"), "elapsed": elapsed,
            "prompt_queued": sl.get("n_prompt_tokens", 0), "prompt_done": done,
            "prompt_cached": sl.get("n_prompt_tokens_cache", 0), "decoded": dec,
            "prompt_rate": rate_p, "gen_rate": rate_g,
        })
    return out



TIMING = re.compile(r"^(\S+) .*print_timing: id\s+(\d+) \| task (\d+) \|\s+(prompt eval|eval) time =\s+([\d.]+) ms /\s+(\d+) tokens.*?([\d.]+) tokens per second")


def recent_requests(limit=15):
    if not LLAMA_UNIT:
        return []
    sel = ["--user-unit", LLAMA_UNIT] if LLAMA_USER else ["-u", LLAMA_UNIT]
    try:
        txt = subprocess.run(["journalctl", *sel, "-b", "--no-pager", "-o", "short-iso", "-n", "400"],
                             capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return []
    rows = {}
    for line in txt.splitlines():
        m = TIMING.match(line)
        if not m:
            continue
        ts, slot, task, kind, ms, n, tps = m.groups()
        r = rows.setdefault((task, ts[:16]), {"server": "llama-server", "time": ts, "task": int(task)})
        if kind == "prompt eval":
            r.update(prompt_tokens=int(n), prompt_tps=float(tps), prompt_s=float(ms) / 1000)
        else:
            r.update(gen_tokens=int(n), gen_tps=float(tps), gen_s=float(ms) / 1000)
            r["time"] = ts
    return sorted(rows.values(), key=lambda r: r["time"], reverse=True)[:limit]


def bench_rows():
    return sorted(jsonl(BENCH), key=lambda r: r.get("time", ""), reverse=True)


def gpus():
    if time.time() - _gpu_cache["t"] < 5:
        return _gpu_cache["data"]
    rows = []
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=index,name,memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=8).stdout
        for line in out.strip().splitlines():
            i, name, mu, mt, util, temp, pw = [x.strip() for x in line.split(",")]
            if "N/A" in mu or "N/A" in mt:  # unified-memory GPUs report no VRAM -> use system memory
                mi = dict(l.split(":", 1) for l in open("/proc/meminfo"))
                kb = lambda k: float(mi[k].split()[0])
                mt = kb("MemTotal") / 1024; mu = mt - kb("MemAvailable") / 1024
            rows.append({"index": int(i), "name": name.replace("NVIDIA GeForce ", ""), "mem_used": float(mu), "mem_total": float(mt),
                         "util": float(util), "temp": float(temp), "power": None if "N/A" in pw else float(pw)})
    except Exception:
        pass
    _gpu_cache.update(t=time.time(), data=rows)
    return rows



def jsonl(path):
    out = []
    try:
        for line in open(path):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except FileNotFoundError:
        pass
    return out



def setup_of(label):
    """Runs of the same setup share a label and differ only in a trailing ' rN' (e.g. 'q8 tuned r1', 'q8 tuned r2')."""
    return re.sub(r"\s+r\d+$", "", label or "")


def suite_running():
    return subprocess.run(["pgrep", "-c", "-x", "run.sh"], capture_output=True, text=True).stdout.strip() not in ("", "0")


def catalog_order():
    try:
        return list(json.load(open(os.path.join(REPO, "library", "catalog.json")))["tasks"])
    except Exception:
        return []


def suite_runs():
    """Runs may cover different task selections, so setups are compared per task (average of every graded attempt)."""
    runs = []
    for r in jsonl(SUITE):
        lab = r.get("label", "")
        runs.append({"time": r.get("time"), "label": lab, "model": r.get("model_name") or r.get("model"), "setup": setup_of(lab),
                     "points": r.get("points"), "max": r.get("max"), "minutes": r.get("minutes"), "notes": r.get("notes"),
                     "tasks": {k: v.get("points") for k, v in (r.get("tasks") or {}).items()}, "sanity": r.get("sanity")})
    order = catalog_order()
    seen = {t for r in runs for t in r["tasks"]}
    tasks = [t for t in order if t in seen] + sorted(seen - set(order))
    groups = {}
    for r in runs:
        k = (r["model"], r["setup"])
        g = groups.setdefault(k, {"model": k[0], "setup": k[1], "runs": 0, "cells": {}, "mins": [], "last": ""})
        g["runs"] += 1; g["last"] = max(g["last"], r["time"] or "")
        if r.get("sanity"):
            sv = r["sanity"]
            g.setdefault("sanity", []).append({"ok": bool(sv.get("ok")), "answer": sv.get("answer", ""), "label": r["label"],
                                               "time": sv.get("time", ""), "error": sv.get("error", ""),
                                               "passed": sv.get("passed", 1 if sv.get("ok") else 0), "total": sv.get("total", 1)})
        if r["minutes"] is not None:
            g["mins"].append(r["minutes"])
        for t, p in r["tasks"].items():
            if p is not None:
                g["cells"].setdefault(t, []).append(p)
    summ = []
    for g in groups.values():
        cells = {t: {"avg": sum(v) / len(v), "n": len(v), "worst": min(v)} for t, v in g["cells"].items()}
        pct = 100 * sum(c["avg"] for c in cells.values()) / (20 * len(cells)) if cells else 0
        summ.append({"model": g["model"], "setup": g["setup"], "runs": g["runs"], "pct": pct, "tasks_covered": len(cells),
                     "cells": cells, "avg_min": sum(g["mins"]) / len(g["mins"]) if g["mins"] else None, "last": g["last"],
                     "sanity": g.get("sanity", [])})
    summ.sort(key=lambda g: (-g["tasks_covered"], -g["pct"]))
    # strawberry check: failed answers, including runs still in progress (no results row yet)
    done = {r["label"] for r in runs}
    fails = [{"model": g["model"], **x} for g in summ for x in g["sanity"] if not x["ok"]]
    fails += [{"model": x.get("model_name") or "", "ok": False, "answer": x.get("answer", ""), "label": x.get("label", ""),
               "time": x.get("time", ""), "error": x.get("error", "")}
              for x in jsonl(SANITY) if x.get("label") not in done and not x.get("ok")]
    return {"summary": summ, "tasks": tasks, "runs": runs[::-1], "running": suite_running(), "sanity_fails": fails}


# ---------- agent runs browser (/runs) ----------
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".pytest_cache", ".venv", "venv", ".mypy_cache"}
ID_RE = re.compile(r"^\d{8}-\d{6}-[A-Za-z0-9._-]+$")
TASK_RE = re.compile(r"^[a-z0-9_-]+$")


def task_grade(work, task):
    try:
        return json.load(open(os.path.join(work, task, "suite-grade.json")))
    except Exception:
        return None


def agent_runs():
    running_now = suite_running()
    res = {r.get("id", ""): r for r in jsonl(SUITE)}
    dirs = sorted(d for d in os.listdir(WORK) if ID_RE.match(d)) if os.path.isdir(WORK) else []
    out = []
    for d in dirs:
        r = res.get(d)
        tasks = {}
        if r:
            lab = r.get("label", "")
            for t, v in (r.get("tasks") or {}).items():
                tasks[t] = {"points": v.get("points"), "max": v.get("max"), "min": round((v.get("wall_s") or 0) / 60, 1)}
            status = "done"
        else:
            lab = re.sub(r"^\d{8}-\d{6}-|-$", "", d).replace("-", " ")
            for t in sorted(os.listdir(os.path.join(WORK, d)), key=lambda t: os.path.getmtime(os.path.join(WORK, d, t))):
                if os.path.isdir(os.path.join(WORK, d, t)) and TASK_RE.match(t):
                    g = task_grade(os.path.join(WORK, d), t)
                    tasks[t] = {"points": g.get("points"), "max": g.get("max"), "min": round((g.get("wall_s") or 0) / 60, 1)} if g else {"points": None, "max": 20, "min": None}
            age = time.time() - os.path.getmtime(os.path.join(WORK, d))
            status = "running" if running_now and (d == dirs[-1] or age < 3600) else "unfinished"
        out.append({"suite": "main", "id": d, "label": lab, "model": (r or {}).get("model_name") or (r or {}).get("model", ""), "setup": setup_of(lab),
                    "status": status, "time": (r or {}).get("time") or f"{d[:4]}-{d[4:6]}-{d[6:8]}T{d[9:11]}:{d[11:13]}",
                    "points": (r or {}).get("points"), "max": (r or {}).get("max"), "minutes": (r or {}).get("minutes"),
                    "notes": (r or {}).get("notes", ""), "tasks": tasks})
    out.sort(key=lambda x: x["id"][:15], reverse=True)
    return out


def _task_paths(sk, id_, task):
    if sk != "main" or not ID_RE.match(id_ or "") or not TASK_RE.match(task or ""):
        return None
    d = os.path.join(WORK, id_, task)
    if not os.path.isdir(d):
        return None
    return d, os.path.join(RES, "logs", f"{id_}-{task}")


def _short(s, n):
    s = str(s or "")
    return s if len(s) <= n else s[:n] + f"\n… ({len(s) - n} more chars)"


def agent_task(sk, id_, task):
    p = _task_paths(sk, id_, task)
    if not p:
        return None
    d, lg = p
    ev = jsonl(lg + ".jsonl")
    t0 = ev[0]["timestamp"] if ev and ev[0].get("timestamp") else None
    timeline, texts, tools = [], [], {}
    tok = {"output": 0, "reasoning": 0, "input": 0, "cache_read": 0, "steps": 0, "max_ctx": 0}
    changed = []
    for e in ev:
        pt = e.get("part") or {}
        ts = round((e.get("timestamp", t0 or 0) - (t0 or 0)) / 1000)
        if pt.get("type") == "tool":
            st = pt.get("state") or {}
            inp = st.get("input") or {}
            tool = pt.get("tool", "?")
            tools[tool] = tools.get(tool, 0) + 1
            if tool == "shell":
                what = inp.get("command", "")
            elif tool in ("read", "write", "edit"):
                what = inp.get("path", "")
                if tool in ("write", "edit") and what:
                    rel = os.path.relpath(what, d) if os.path.isabs(what) else what
                    if rel not in changed:
                        changed.append(rel)
                if tool == "edit":
                    what += "\n--- old\n" + _short(inp.get("oldString"), 1500) + "\n+++ new\n" + _short(inp.get("newString"), 1500)
                elif tool == "write":
                    what += f"  ({len(inp.get('content') or '')} chars)"
            else:
                what = json.dumps(inp)[:400]
            tm = st.get("time") or {}
            dur = round((tm.get("end", 0) - tm.get("start", 0)) / 1000, 1) if tm.get("end") else None
            timeline.append({"t": ts, "kind": "tool", "tool": tool, "what": _short(what, 4000), "status": st.get("status"),
                             "dur": dur, "out": _short(st.get("output"), 2500)})
        elif pt.get("type") == "text" and pt.get("text"):
            texts.append(pt["text"])
            timeline.append({"t": ts, "kind": "text", "what": _short(pt["text"], 3000)})
        elif pt.get("type") == "step-finish":
            k = pt.get("tokens") or {}
            tok["steps"] += 1
            tok["output"] += k.get("output", 0); tok["reasoning"] += k.get("reasoning", 0); tok["input"] += k.get("input", 0)
            cr = (k.get("cache") or {}).get("read", 0)
            tok["cache_read"] += cr
            tok["max_ctx"] = max(tok["max_ctx"], k.get("input", 0) + cr + k.get("output", 0))
    grade_txt = ""
    try:
        grade_txt = open(lg + ".grade.txt", errors="replace").read()
    except FileNotFoundError:
        pass
    checks = []
    for line in grade_txt.splitlines():
        m = re.match(r"^(PASS|FAIL|PART\w*)\s+([\d.]+)/([\d.]+)\s+(.*)$", line.strip())
        if m:
            checks.append({"ok": m.group(1), "got": float(m.group(2)), "max": float(m.group(3)), "name": m.group(4).strip()})
    err = ""
    try:
        err = open(lg + ".err", errors="replace").read()[-3000:]
    except FileNotFoundError:
        pass
    files = []
    for root, dirs, fs in os.walk(d):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(fs):
            fp = os.path.join(root, f)
            rel = os.path.relpath(fp, d)
            if rel == "suite-grade.json":
                continue
            files.append({"path": rel, "size": os.path.getsize(fp), "changed": rel in changed})
            if len(files) >= 400:
                break
    return {"grade": task_grade(os.path.dirname(d), task), "grade_txt": grade_txt, "checks": checks, "timeline": timeline,
            "report": texts[-1] if texts else "", "tools": tools, "tokens": tok, "err": err, "files": files,
            "elapsed": timeline[-1]["t"] if timeline else 0}


def agent_file(sk, id_, task, rel):
    p = _task_paths(sk, id_, task)
    if not p or not rel:
        return None
    base = os.path.realpath(p[0])
    fp = os.path.realpath(os.path.join(base, rel))
    if not fp.startswith(base + os.sep) or not os.path.isfile(fp):
        return None
    with open(fp, "rb") as f:
        b = f.read(300001)
    if b"\0" in b[:4000]:
        return "(binary file)"
    t = b[:300000].decode("utf-8", "replace")
    return t + ("\n… (truncated at 300 KB)" if len(b) > 300000 else "")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def page(self, name):
        with open(os.path.join(HERE, name), "rb") as f:
            return self.send(200, f.read(), "text/html; charset=utf-8")

    def do_GET(self):
        path = self.path.split("?")[0]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}
        if path in ("/", "/index.html"):
            return self.page("index.html")
        if path == "/runs":
            return self.page("runs.html")
        if path == "/api/status":
            data = {"time": time.time(), "servers": [server_status(s) for s in SERVERS], "gpus": gpus()}
            return self.send(200, json.dumps(data), "application/json")
        if path == "/api/requests":
            return self.send(200, json.dumps(recent_requests()), "application/json")
        if path == "/api/suite":
            return self.send(200, json.dumps(suite_runs()), "application/json")
        if path == "/api/bench":
            return self.send(200, json.dumps(bench_rows()), "application/json")
        if path == "/api/agentruns":
            return self.send(200, json.dumps(agent_runs()), "application/json")
        if path == "/api/agenttask":
            r = agent_task(q.get("s"), q.get("id"), q.get("t"))
            return self.send(200 if r else 404, json.dumps(r) if r else "not found", "application/json")
        if path == "/api/agentfile":
            r = agent_file(q.get("s"), q.get("id"), q.get("t"), q.get("p"))
            return self.send(200 if r is not None else 404, r if r is not None else "not found", "text/plain; charset=utf-8")
        self.send(404, "not found", "text/plain")


if __name__ == "__main__":
    host = os.environ.get("TR1N1TY_HOST", "127.0.0.1")
    port = int(os.environ.get("TR1N1TY_PORT", "8099"))
    print(f"tr1n1ty dashboard on http://{host}:{port}")
    ThreadingHTTPServer((host, port), H).serve_forever()
