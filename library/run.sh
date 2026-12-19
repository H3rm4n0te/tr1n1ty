#!/bin/bash
# run.sh <label> <opencode-model> [notes]  -- tr1n1ty task library runner
# Each selected task: fresh copy of tasks/<t>/starter in its own git repo, optional tasks/<t>/setup.sh,
# the OpenCode agent works on TASK.md under a timeout, then tasks/<t>/grade.py scores it out of 20 with hidden tests.
# One row per run is appended to results/suite-results.jsonl (the dashboard reads it).
#
# Environment (all optional):
#   SELECT="core"             profile (quick | core | full), tag:<lang|skill|origin>, or task names (see catalog.json)
#   TIMEOUT_SCALE=1.0         multiply every task's timeout
#   MODEL_NAME="..."          display name of the model for the dashboard (default: the OpenCode model id)
#   TR1N1TY_WORK=<dir>        where agent work folders go (default: <repo>/runs)
#   TR1N1TY_LLAMA_UNIT=<unit> systemd unit of your llama-server; its journal is used for token stats
#   TR1N1TY_LLAMA_USER=1      the unit is a user unit (journalctl --user-unit)
#   TR1N1TY_AGENT_MEM=16G     run each agent in a memory-capped transient user service (needs systemd --user);
#                             leftover processes the agent started are killed when the task ends
#   OPENCODE_BIN=<dir>        directory containing the opencode binary (prepended to PATH)
set -uo pipefail
if [ $# -lt 2 ]; then echo "usage: $0 <label> <opencode-model e.g. local/my-model> [notes]" >&2; exit 2; fi
label=$1 model=$2 notes=${3:-}
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/.." && pwd)
RES=$REPO/results
SELECT=${SELECT:-core}
mapfile -t SEL < <("$HERE/select.py" $SELECT) || exit 1
[ ${#SEL[@]} -gt 0 ] || { echo "nothing selected" >&2; exit 1; }
run=$(date +%Y%m%d-%H%M%S)-$(echo "$label" | tr -c 'a-zA-Z0-9' '-' | cut -c1-30)
root=${TR1N1TY_WORK:-$REPO/runs}/$run
mkdir -p "$root" "$RES/logs"
[ -n "${OPENCODE_BIN:-}" ] && export PATH=$OPENCODE_BIN:$PATH
command -v opencode >/dev/null || { echo "opencode not found on PATH (set OPENCODE_BIN)" >&2; exit 2; }

# Sanity checks (7 trick questions incl. strawberry) before the tasks: flagged on the dashboard if any fails; the run continues either way.
[ "${TR1N1TY_NO_SANITY:-0}" = 1 ] || python3 "$HERE/sanity.py" "$run" "$label" "$root/sanity.json" "$RES/sanity.jsonl" \
  "${TR1N1TY_SANITY_MODEL:-${model#*/}}" 2>&1 | tee -a "$RES/logs/$run.summary.txt" || true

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

agent() {  # agent <dir> <timeout> <title> <promptfile> <out> <err> <rcfile>
  local cmd='timeout "$1" opencode run --auto --archived --title "$2" -m "$3" --format json "$(cat "$4")" </dev/null > "$5" 2> "$6"; echo $? > "$7"'
  if [ -n "${TR1N1TY_AGENT_MEM:-}" ]; then
    systemd-run --user --wait --collect --quiet --unit="tr1n1ty-agent-$$-$RANDOM" -p MemoryMax="$TR1N1TY_AGENT_MEM" -p MemorySwapMax=0 \
      -E PATH="$PATH" -E HOME="$HOME" --working-directory="$1" bash -c "$cmd" _ "${@:2:2}" "$model" "${@:4}"
  else
    (cd "$1" && bash -c "$cmd" _ "${@:2:2}" "$model" "${@:4}")
  fi
}

TASKS=""
for line in "${SEL[@]}"; do
  t=${line% *}; to=$(python3 -c "print(int(${line#* } * ${TIMEOUT_SCALE:-1}))"); TASKS="$TASKS $t"
  dir=$root/$t; mkdir -p "$dir"
  cp -r "$HERE/tasks/$t/starter/." "$dir/"
  [ -x "$HERE/tasks/$t/setup.sh" ] && "$HERE/tasks/$t/setup.sh" "$dir" >/dev/null 2>&1
  (cd "$dir" && git init -q && git add -A && git -c user.name=bench -c user.email=bench@localhost commit -qm start --allow-empty)
  echo "[$(date +%T)] $run/$t: $model (timeout ${to}s)"
  L=$RES/logs/$run-$t; cp "$HERE/tasks/$t/TASK.md" "$L.prompt"; rm -f "$L.rc"
  since=$(date '+%Y-%m-%d %H:%M:%S'); start=$(date +%s)
  agent "$dir" "$to" "tr1n1ty $run $t" "$L.prompt" "$L.jsonl" "$L.err" "$L.rc"
  rc=$(cat "$L.rc" 2>/dev/null || echo 137); secs=$(( $(date +%s) - start ))
  stats=$(tokstats "$since")
  python3 -c "
import importlib.util, json, io, contextlib
spec = importlib.util.spec_from_file_location('g', '$HERE/tasks/$t/grade.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf):
        r = m.grade('$dir')
except Exception as e:
    r = {'points': 0, 'max': 20, 'error': repr(e)}
open('$L.grade.txt', 'w').write(buf.getvalue())
r.update({'wall_s': $secs, 'exit': $rc, 'timeout_s': $to, **json.loads('$stats')})
json.dump(r, open('$dir/suite-grade.json', 'w'))
print('$t:', r.get('points'), '/', r.get('max'))
"
done

python3 - "$RES" "$run" "$label" "$model" "$notes" "$root" "$TASKS" "$SELECT" <<'PY'
import json, sys, datetime, os
res, run, label, model, notes, root, tasks, select = sys.argv[1:]
per = {}
for t in tasks.split():
    try:
        r = json.load(open(f"{root}/{t}/suite-grade.json"))
    except Exception:
        r = {"points": 0, "max": 20, "wall_s": 0, "error": "no grade"}
    per[t] = {k: r.get(k) for k in ("points", "max", "wall_s", "exit", "timeout_s", "requests", "gen_tokens", "prompt_tokens")}
pts = sum(v["points"] or 0 for v in per.values()); mx = sum(v["max"] or 20 for v in per.values())
row = {"id": run, "time": datetime.datetime.now().isoformat(timespec="seconds"), "label": label, "model": model,
       "model_name": os.environ.get("MODEL_NAME") or model, "notes": notes, "select": select,
       "points": round(pts, 2), "max": mx, "pct": round(100 * pts / mx, 1) if mx else 0,
       "minutes": round(sum(v["wall_s"] or 0 for v in per.values()) / 60, 1), "tasks": per, "dir": root}
if os.path.exists(f"{root}/sanity.json"):
    row["sanity"] = json.load(open(f"{root}/sanity.json"))
open(f"{res}/suite-results.jsonl", "a").write(json.dumps(row) + "\n")
print(f"RUN {run}: {row['points']}/{mx} = {row['pct']}% in {row['minutes']} min")
for t, v in per.items():
    print(f"  {t:<15} {v['points']:>6}/{v['max']}  {round((v['wall_s'] or 0)/60, 1):>5} min")
PY
