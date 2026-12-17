#!/bin/bash
# bench-run.sh <host:port|port> <model-name> "<label>" ["notes"]
# One fixed speed test against a running llama-server: a ~9k-token code prompt (built from this repo's
# own reference solutions, so every run gets the same text), 128 tokens of answer, prompt cache off.
# Appends a row to results/bench-results.jsonl.
#   MODEL_ID=<id>   model id to request (needed for llama-server router mode; default: <model-name>)
set -euo pipefail
if [ $# -lt 3 ]; then echo "usage: $0 <host:port|port> <model-name> \"<label>\" [\"notes\"]" >&2; exit 2; fi
target=$1; [[ "$target" == *:* ]] || target=127.0.0.1:$target
REPO=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$REPO/results"
req=$(mktemp); trap 'rm -f "$req"' EXIT
python3 - "$req" "$REPO" "${MODEL_ID:-$2}" <<'EOF'
import glob, json, os, sys
out, repo, model = sys.argv[1:]
files = sorted(f for f in glob.glob(os.path.join(repo, "suite", "reference", "**", "*.py"), recursive=True))
text = "".join(open(f, encoding="utf-8").read() for f in files)[:38000]
json.dump({"model": model, "prompt": text + "\n\nSummarize the above in one paragraph.", "n_predict": 128,
           "cache_prompt": False}, open(out, "w"))
EOF
curl -s -m 1800 -H "Content-Type: application/json" "http://$target/completion" -d @"$req" | python3 -c '
import json, sys, datetime
t = json.load(sys.stdin)["timings"]
model, label, notes, out = sys.argv[1:5]
row = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "model": model, "label": label,
       "prompt_tokens": t["prompt_n"], "prompt_tps": round(t["prompt_per_second"], 1),
       "gen_tps": round(t["predicted_per_second"], 2), "notes": notes}
open(out, "a").write(json.dumps(row) + "\n")
print(json.dumps(row))' "$2" "$3" "${4:-}" "$REPO/results/bench-results.jsonl"
