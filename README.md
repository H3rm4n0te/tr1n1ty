# tr1n1ty

A benchmark for **local coding agents**. It gives an AI agent five realistic programming jobs, lets it work
on its own, grades the result with hidden tests, and shows everything in a small web dashboard.

It answers two questions for any model + settings combination you run locally:

- **Did it do the job right?** (score out of 100)
- **How long did it take?** (minutes)

It was built to tune a llama.cpp + [OpenCode](https://opencode.ai) setup, but any model OpenCode can talk to works.

## The five tasks (20 points each)

| Task | What the agent must do | How it is graded |
|---|---|---|
| `bigfix` | Fix 4 user-reported bugs in a ~30k-token room-booking library (each a different root cause) | Hidden tests, original tests untouched, regression tests added |
| `feature2` | Add a query language, a `find` command and saved queries to an issue tracker | Hidden API + CLI tests, frozen tests unchanged, docs |
| `perf` | Make a slow report script 10-30x faster with byte-identical output | Golden outputs on hidden edge cases + timing on a large input |
| `jsapp` | Extend a Node.js key-value store (optimistic versions, history, compaction, stats) | Hidden tests; `node --test` passes, starter tests unchanged |
| `interp` | Write an interpreter for a small language from a written spec | Golden outputs on hidden programs, including error cases |

Each task lives in `suite/tasks/<task>/`: `TASK.md` (the prompt the agent gets), `starter/` (the code it
starts from), `hidden/` (tests the agent never sees) and `grade.py`. `suite/reference/<task>/` holds a
solution that scores 20/20, so you can check the graders yourself.

Agents vary from run to run. Run each setup at least twice before drawing conclusions.

## Requirements

- Linux, `bash`, `git`, Python 3.10+
- [OpenCode](https://opencode.ai) 2.x on your PATH (or set `OPENCODE_BIN`), configured with the model you want to test
- Node.js 20+ (for the `jsapp` task)
- A model server (for example llama.cpp's `llama-server`)

## Run the coding suite

```sh
suite/run-suite.sh "<label>" <opencode-model> ["notes"]

# example: two runs of the same setup
suite/run-suite.sh "q8 tuned r1" local/my-model "ctx 128k, flash attention"
suite/run-suite.sh "q8 tuned r2" local/my-model "ctx 128k, flash attention"
```

Runs with the same label apart from a trailing ` rN` are averaged together on the dashboard.

| Variable | Default | Meaning |
|---|---|---|
| `SUITE_TASKS` | all five | Subset to run, e.g. `"bigfix perf"` |
| `SUITE_TIMEOUT` | `2400` | Seconds per task |
| `TR1N1TY_WORK` | `./runs` | Where agent work folders go |
| `TR1N1TY_LLAMA_UNIT` | unset | systemd unit of your llama-server; its log is used for token counts |
| `TR1N1TY_LLAMA_USER` | `0` | Set to `1` if that unit is a user unit |
| `OPENCODE_BIN` | unset | Directory containing the `opencode` binary |

Results are appended to `results/suite-results.jsonl`. Agent logs go to `results/logs/`.

The agent runs with `opencode run --auto`, which lets it run commands without asking. Run the suite on a
machine or account where that is acceptable.

## Speed benchmark

```sh
bench/bench-run.sh <port|host:port> <model-name> "<label>" ["notes"]
```

Sends one fixed ~9k-token code prompt (prompt cache off) and 128 tokens of answer to a running
`llama-server`, and appends prompt and generation speed to `results/bench-results.jsonl`.
For llama-server router mode, set `MODEL_ID` to the model id to load.

## Dashboard

```sh
python3 dashboard/server.py          # http://127.0.0.1:8099
```

- **/**: live llama-server status (prompt and generation speed while busy), GPU memory/load, suite summary
  per setup, every suite run, benchmark history, recent requests.
- **/runs**: browse every agent run, including the one in progress. Pick a task to see the grader's checks,
  a step-by-step timeline of what the agent did, its final report, and the files it left behind.

| Variable | Default | Meaning |
|---|---|---|
| `TR1N1TY_HOST` / `TR1N1TY_PORT` | `127.0.0.1` / `8099` | Listen address. The dashboard has no login: only expose it on a network you trust. |
| `TR1N1TY_LLAMA_URL` | `http://127.0.0.1:8080` | llama-server to watch (router mode supported) |
| `TR1N1TY_LLAMA_UNIT`, `TR1N1TY_LLAMA_USER` | unset | Same as above, for the "recent requests" table |

## License

MIT, see [LICENSE](LICENSE).
