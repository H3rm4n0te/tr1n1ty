#!/bin/bash
# run-suite.sh <label> <opencode-model> [notes]
# Runs each coding task with the OpenCode agent in a fresh git repo, grades the result with hidden
# tests, and appends one row per suite run to results/suite-results.jsonl.
#
# Environment (all optional):
#   SUITE_TASKS="bigfix feature2 perf jsapp interp"   tasks to run, in order (default: all five)
#   SUITE_TIMEOUT=2400        seconds per task
#   TR1N1TY_WORK=<dir>        where agent work folders go (default: <repo>/runs)
#   TR1N1TY_LLAMA_UNIT=<unit> systemd unit of your llama-server; its journal is used for token stats
#   TR1N1TY_LLAMA_USER=1      the unit is a user unit (journalctl --user-unit)
#   OPENCODE_BIN=<dir>        directory containing the opencode binary (prepended to PATH)
set -uo pipefail
if [ $# -lt 2 ]; then echo "usage: $0 <label> <opencode-model e.g. local/my-model> [notes]" >&2; exit 2; fi
label=$1 model=$2 notes=${3:-}
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/.." && pwd)
RES=$REPO/results
TASKS=${SUITE_TASKS:-bigfix feature2 perf jsapp interp}
TO=${SUITE_TIMEOUT:-2400}
run=$(date +%Y%m%d-%H%M%S)-$(echo "$label" | tr -c 'a-zA-Z0-9' '-' | cut -c1-30)
root=${TR1N1TY_WORK:-$REPO/runs}/$run
mkdir -p "$root" "$RES/logs"
[ -n "${OPENCODE_BIN:-}" ] && export PATH=$OPENCODE_BIN:$PATH
command -v opencode >/dev/null || { echo "opencode not found on PATH (set OPENCODE_BIN)" >&2; exit 2; }

tokstats() {  # tokstats "<since>" -> JSON token totals from the llama-server journal in that window
  local unit=${TR1N1TY_LLAMA_UNIT:-}
  if [ -z "$unit" ]; then echo '{}'; return; fi
  local sel=(-u "$unit"); [ "${TR1N1TY_LLAMA_USER:-0}" = 1 ] && sel=(--user-unit "$unit")
  journalctl "${sel[@]}" --since "$1" --no-pager -o cat 2>/dev/null | python3 -c '
import re, sys, json
p = g = pt = gt = n = 0
for l in sys.stdin:
    m = re.search(r"(prompt eval|eval) time =\s+([\d.]+) ms /\s+(\d+) tokens", l)
    if not m: continue
    if m.group(1) == "prompt eval": p += int(m.group(3)); pt += float(m.group(2)); n += 1
    else: g += int(m.group(3)); gt += float(m.group(2))
print(json.dumps({"requests": n, "prompt_tokens": p, "prompt_s": round(pt/1000), "gen_tokens": g, "gen_s": round(gt/1000)}))'
}

for t in $TASKS; do
  [ -d "$HERE/tasks/$t" ] || { echo "unknown task: $t" >&2; continue; }
  dir=$root/$t; mkdir -p "$dir"
  cp -r "$HERE/tasks/$t/starter/." "$dir/"; prompt=$(cat "$HERE/tasks/$t/TASK.md")
  (cd "$dir" && git init -q && git add -A && git -c user.name=bench -c user.email=bench@localhost commit -qm start --allow-empty)
  echo "[$(date +%T)] $run/$t: $model" | tee "$RES/current-run.txt"
  since=$(date '+%Y-%m-%d %H:%M:%S'); start=$(date +%s)
  (cd "$dir" && timeout "$TO" opencode run --auto --archived --title "tr1n1ty $run $t" -m "$model" --format json \
     "$prompt" </dev/null > "$RES/logs/$run-$t.jsonl" 2> "$RES/logs/$run-$t.err")
  rc=$?; secs=$(( $(date +%s) - start ))
  stats=$(tokstats "$since")
  python3 - "$HERE/tasks/$t/grade.py" "$dir" "$RES/logs/$run-$t.grade.txt" "$secs" "$rc" "$stats" <<'PY' 2>&1 | tee -a "$RES/logs/$run.summary.txt"
import importlib.util, json, sys, io, contextlib
g, d, out, secs, rc, stats = sys.argv[1:]
spec = importlib.util.spec_from_file_location("g", g); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    r = m.grade(d)
open(out, "w").write(buf.getvalue())
r.update({"wall_s": int(secs), "exit": int(rc), **json.loads(stats or "{}")})
json.dump(r, open(f"{d}/suite-grade.json", "w"))
print(buf.getvalue().splitlines()[-1] if buf.getvalue() else "no output")
PY
done

python3 - "$RES" "$run" "$label" "$model" "$notes" "$root" "$TASKS" <<'PY'
import json, sys, datetime
res, run, label, model, notes, root, tasks = sys.argv[1:]
per = {}
for t in tasks.split():
    try:
        r = json.load(open(f"{root}/{t}/suite-grade.json"))
    except Exception:
        r = {"points": 0, "max": 20, "wall_s": 0, "error": "no grade"}
    per[t] = {k: r.get(k) for k in ("points", "max", "wall_s", "exit", "requests", "gen_tokens", "prompt_tokens")}
pts = sum(v["points"] or 0 for v in per.values()); mx = sum(v["max"] or 20 for v in per.values())
mins = sum(v["wall_s"] or 0 for v in per.values()) / 60
row = {"id": run, "time": datetime.datetime.now().isoformat(timespec="seconds"), "label": label, "model": model,
       "notes": notes, "points": round(pts, 2), "max": mx, "minutes": round(mins, 1),
       "pts_per_min": round(pts / mins, 2) if mins else 0, "tasks": per}
open(f"{res}/suite-results.jsonl", "a").write(json.dumps(row) + "\n")
print(f"SUITE {run}: {row['points']}/{mx} in {row['minutes']} min")
for t, v in per.items():
    print(f"  {t:<9} {v['points']:>6}/{v['max']}  {round((v['wall_s'] or 0)/60, 1):>5} min")
PY
echo "[$(date +%T)] done $run" >> "$RES/current-run.txt"
