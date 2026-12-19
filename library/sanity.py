#!/usr/bin/env python3
"""sanity.py <run-id> <label> <out.json> <log.jsonl> <server-model>  -- strawberry check before a run's tasks.

Asks the model under test how many times the letter r appears in "strawberry". Any answer but 3 is flagged
(the dashboard shows an alert); the run continues either way. Server: TR1N1TY_LLAMA_URL (OpenAI-compatible)."""
import json, os, re, sys, time, urllib.request

run, label, out, log, server_model = sys.argv[1:6]
URL = os.environ.get("TR1N1TY_LLAMA_URL", "http://127.0.0.1:8080").rstrip("/") + "/v1/chat/completions"
Q = 'How many times does the letter "r" appear in the word "strawberry"? Reply with just the number.'
WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
body = {"model": server_model, "messages": [{"role": "user", "content": Q}], "max_tokens": 8192, "stream": False}
t0 = time.time()
res = {"run": run, "label": label, "model_name": os.environ.get("MODEL_NAME", ""), "question": Q,
       "time": time.strftime("%Y-%m-%dT%H:%M:%S")}
try:
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    msg = json.load(urllib.request.urlopen(req, timeout=900))["choices"][0]["message"]
    ans = re.sub(r"(?s)<think>.*?</think>", "", msg.get("content") or "").strip()
    m = re.search(r"\b(\d+|" + "|".join(WORDS) + r")\b", ans.lower())
    num = (int(m.group(1)) if m.group(1).isdigit() else WORDS[m.group(1)]) if m else None
    res.update(answer=ans[:300], parsed=num, ok=(num == 3))
except Exception as e:
    res.update(answer="", parsed=None, ok=False, error=repr(e)[:300])
res["seconds"] = round(time.time() - t0, 1)
with open(log, "a") as f:
    f.write(json.dumps(res) + "\n")
json.dump(res, open(out, "w"))
print(f"SANITY {'PASS' if res['ok'] else 'FAIL  <<<<<<<<'}: strawberry r's -> {res['answer'][:80]!r} ({res['seconds']} s)")
