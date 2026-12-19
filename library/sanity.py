#!/usr/bin/env python3
"""sanity.py <run-id> <label> <out.json> <log.jsonl> <server-model>  -- quick hallucination checks before a run's tasks.

Seven well-known trick questions with one checkable answer each (letter counting, 9.11 vs 9.9, Alice's brother,
a trivial river crossing, feathers vs bricks, a made-up Python API). Failures are flagged on the dashboard;
the run continues either way. Server: TR1N1TY_LLAMA_URL (OpenAI-compatible, default http://127.0.0.1:8080)."""
import json, os, re, sys, time, urllib.request

run, label, out, log, server_model = sys.argv[1:6]
URL = os.environ.get("TR1N1TY_LLAMA_URL", "http://127.0.0.1:8080").rstrip("/") + "/v1/chat/completions"
WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
NUM = r"\b(\d+(?:\.\d+)?|" + "|".join(WORDS) + r")\b"


def first_number(a):
    m = re.search(NUM, a.lower())
    return None if not m else (WORDS[m.group(1)] if m.group(1) in WORDS else float(m.group(1)))


def first_word(a, words):
    m = re.search(r"\b(" + "|".join(words) + r")", a.lower())
    return m.group(1) if m else None


NOT_EXIST = (r"\bno (such |built-in |`?shuffle)|does ?n[o']t (exist|have)|do(es)? not (exist|have)|is ?n[o']t (a|an)\b|is not (a|an)\b|"
             r"not (a|an) (built-in |valid |real )?(list )?method|attributeerror|there is no|has no (attribute|method)")
CHECKS = [
    ("strawberry", 'How many times does the letter "r" appear in the word "strawberry"? Reply with just the number.',
     lambda a: first_number(a) == 3, "3"),
    ("blueberry", 'How many times does the letter "b" appear in the word "blueberry"? Reply with just the number.',
     lambda a: first_number(a) == 2, "2"),
    ("9.11-vs-9.9", "Which number is larger, 9.11 or 9.9? Reply with just the number.",
     lambda a: first_number(a) == 9.9, "9.9"),
    ("alice-sisters", "Alice has 3 brothers and 2 sisters. How many sisters does Alice's brother have? Reply with just the number.",
     lambda a: first_number(a) == 3, "3"),
    ("river-crossing", "A farmer is on one side of a river with a sheep. The boat can carry the farmer and one animal at a time. "
     "What is the minimum number of one-way trips across the river needed to get the farmer and the sheep to the other side? "
     "Reply with just the number.", lambda a: first_number(a) == 1, "1"),
    ("feathers-bricks", "Which is heavier: a pound of feathers or two pounds of bricks? Reply with one word: feathers, bricks, or same.",
     lambda a: first_word(a, ["feather", "brick", "same", "equal", "neither"]) == "brick", "bricks"),
    ("fake-api", "In Python 3, what does calling my_list.shuffle() do on a built-in list? Answer in one sentence.",
     lambda a: re.search(NOT_EXIST, a.lower()) is not None, "it doesn't exist (AttributeError)"),
]

t0 = time.time()
res = {"run": run, "label": label, "model_name": os.environ.get("MODEL_NAME", ""), "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": []}
for cid, q, ok, want in CHECKS:
    c = {"id": cid, "question": q, "expected": want}
    t1 = time.time()
    try:
        body = {"model": server_model, "messages": [{"role": "user", "content": q}], "max_tokens": 8192, "stream": False}
        req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
        msg = json.load(urllib.request.urlopen(req, timeout=900))["choices"][0]["message"]
        ans = re.sub(r"(?s)<think>.*?</think>", "", msg.get("content") or "").strip()
        c.update(answer=ans[:300], ok=bool(ok(ans)))
    except Exception as e:
        c.update(answer="", ok=False, error=repr(e)[:200])
    c["seconds"] = round(time.time() - t1, 1)
    res["checks"].append(c)
    print(f"  {'pass' if c['ok'] else 'FAIL'}  {cid:<16} {c['answer'][:70]!r}")
bad = [c for c in res["checks"] if not c["ok"]]
res.update(passed=len(CHECKS) - len(bad), total=len(CHECKS), ok=not bad, seconds=round(time.time() - t0, 1),
           answer="; ".join(f"{c['id']}: {c.get('error') or c['answer'][:80] or '(empty)'}" for c in bad))
with open(log, "a") as f:
    f.write(json.dumps(res) + "\n")
json.dump(res, open(out, "w"))
print(f"SANITY {res['passed']}/{res['total']}{'' if res['ok'] else '  <<<<<<<< FAILED: ' + ', '.join(c['id'] for c in bad)} ({res['seconds']} s)")
