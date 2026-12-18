#!/usr/bin/env python3
"""select.py <profile|tag:X|task names...>  -> prints "task timeout" lines from catalog.json.
profile: full | quick | core ; tag:elixir / tag:concurrency / tag:v3 (matches lang, skills or origin)."""
import json, os, sys
cat = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "catalog.json")))
T = cat["tasks"]
args = " ".join(sys.argv[1:]).split() or ["full"]
sel = []
for a in args:
    if a == "full":
        sel += list(T)
    elif a in cat["profiles"]:
        sel += cat["profiles"][a]
    elif a.startswith("tag:"):
        tag = a[4:]
        sel += [t for t, m in T.items() if tag in m["lang"] or tag in m["skills"] or tag == m["origin"]]
    elif a in T:
        sel.append(a)
    else:
        sys.exit(f"unknown task/profile/tag: {a}")
seen = set()
for t in sel:
    if t not in seen:
        seen.add(t); print(t, T[t]["timeout"])
