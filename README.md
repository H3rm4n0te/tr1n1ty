# tr1n1ty

A benchmark for **local coding agents**. It gives an AI agent realistic programming jobs from a growing
**task library**, lets it work on its own, grades the result with hidden tests, and shows everything in a
small web dashboard.

It answers two questions for any model + settings combination you run locally:

- **Did it do the job right?** (points out of 20 per task)
- **How long did it take?** (minutes)

It was built to tune a llama.cpp + [OpenCode](https://opencode.ai) setup, but any model OpenCode can talk to works.

## The task library (25 tasks, 20 points each)

Tasks were added in waves as models got better (`origin` v1, v2, v3, v4) plus four spares. Instead of
separate suites, every task lives in one library and is tagged in `library/catalog.json` by language and skill,
so you can run a profile, a tag or any list of tasks.

| Task | Lang | What the agent must do |
|---|---|---|
| `bugfix` | Python | Find and fix a billing bug in a small invoicing library, add a regression test |
| `feature` | Python | Add warehouse locations across a ~10-file stock-keeping app |
| `refactor` | Python | Remove copy-paste from a report script without changing any output (hidden golden tests) |
| `bash` | Bash | Write a log-summary script: exact output, validity rules and exit codes |
| `csvq` | Python | Build a CSV query CLI from scratch, with tests and stretch features |
| `bigfix` | Python | Fix 4 user-reported bugs in a ~30k-token room-booking library |
| `feature2` | Python | Add a query language, a `find` command and saved queries to an issue tracker |
| `perf` | Python | Make a slow report script 10-30x faster with byte-identical output |
| `jsapp` | JavaScript | Extend a Node.js key-value store (optimistic versions, history, compaction, stats) |
| `interp` | Python | Write an interpreter for a small language from a written spec |
| `migrate` | Elixir + SQL | Ecto/PostgreSQL billing app: schema v1 to v3 data migrations plus bug fixes |
| `otp` | Elixir | Fix an OTP job queue (supervision, crashes, idempotency) and add a graceful drain |
| `android` | Kotlin | Fix an offline-first notes module (coroutines, Flow) and add a feature |
| `swift` | Swift | Fix a Swift 6 feed package (concurrency, caching, decoding, retry) and add a feature |
| `blackbox` | Python | Re-create a stripped C binary's exact behaviour from the outside |
| `merge` | Python | Write a 3-way merge tool that matches `git merge-file` (spare) |
| `migrate-sqlite` | Python + SQL | SQLite schema migrations v1 to v3 (spare) |
| `sched-asyncio` | Python | Fix concurrency bugs in an asyncio DAG job scheduler (spare) |
| `cache-c` | C | Fix a thread-safe LRU cache library and add TTL expiry; ASan/TSan checked (spare) |
| `cpp` | C++20 | Fix bugs in an event-processing library (templates, lifetimes, threads) and add an `IntervalMap`; ASan/TSan/UBSan checked |
| `rust` | Rust | Fix a counter-store crate and CLI (concurrency, parsing, errors) and add queries |
| `asm-arm64` | AArch64 assembly | Write a nine-function library in hand-written assembly, called from C |
| `asm-x86` | x86-64 assembly | Write an eight-function library (incl. SIMD) in hand-written assembly; cross-assembled, run under qemu |
| `bin-patch` | Machine code | Fix bugs in a compiled AArch64 program by patching its bytes; no source given |
| `bin-format` | Python | Write a reader/writer for a binary archive format with compression, from a spec |

Profiles: `quick` = bigfix, bash, otp; `core` = migrate, otp, android, swift, blackbox, perf, interp, bash;
`systems` = cpp, rust, asm-arm64, asm-x86, bin-patch, bin-format, cache-c;
`full` = all 25. Tags: any language, skill or origin, e.g. `tag:elixir`, `tag:concurrency`, `tag:v3`.

Each task lives in `library/tasks/<task>/`: `TASK.md` (the prompt the agent gets), `starter/` (the code it
starts from), `hidden/` (tests the agent never sees), `grade.py`, and sometimes `setup.sh`.
`library/reference/<task>/` holds a solution that scores 20/20. Check the graders on your machine with:

```sh
library/check-refs.py             # every reference should score 20/20
library/check-refs.py --starter   # and every untouched starter 4/20 or less
```

Agents vary from run to run. Run each setup at least twice before drawing conclusions.

## Requirements

- Linux, `bash`, `git`, `gawk`, `gcc`, Python 3.10+
- [OpenCode](https://opencode.ai) 2.x on your PATH (or set `OPENCODE_BIN`), configured with the model you want to test
- A model server (for example llama.cpp's `llama-server`)
- Per task, only if you run it: Node.js 20+ (`jsapp`), Elixir with Hex (tested with Elixir 1.20 / OTP 28) and PostgreSQL
  server binaries (`initdb`, `pg_ctl`) on PATH (`migrate`, `otp`; the grader starts a throwaway database, offline),
  JDK 21 + `kotlinc` (`android`; libraries are vendored), Swift 6 (`swift`), `setarch` (`cache-c`),
  `g++` and `clang++` with C++20 (`cpp`), Rust + `cargo` (`rust`; no crates needed), an AArch64 (arm64) host
  (`asm-arm64`, `bin-patch`), `x86_64-linux-gnu-as`/`-ld` binutils, `clang` and `qemu-x86_64`
  (`asm-x86`; also on x86-64 hosts).
  Graders also look in `~/.local/bin`, so user-local toolchains work without root.

## Run tasks

```sh
library/run.sh "<label>" <opencode-model> ["notes"]

# example: two runs of the core profile for the same setup
SELECT=core MODEL_NAME="My model Q8" library/run.sh "q8 tuned r1" local/my-model "ctx 128k"
SELECT=core MODEL_NAME="My model Q8" library/run.sh "q8 tuned r2" local/my-model "ctx 128k"
SELECT="tag:elixir perf" library/run.sh "q8 tuned r3" local/my-model
```

Before the tasks, every run asks the model seven quick **sanity checks**: well-known trick questions with one
right answer each (`library/sanity.py`):

| Check | Question | Right answer |
|---|---|---|
| strawberry | How many r's in "strawberry"? | 3 |
| blueberry | How many b's in "blueberry"? | 2 |
| 9.11-vs-9.9 | Which is larger, 9.11 or 9.9? | 9.9 |
| alice-sisters | Alice has 3 brothers and 2 sisters. How many sisters does her brother have? | 3 |
| river-crossing | A farmer and a sheep; the boat carries the farmer and one animal. Minimum one-way trips? | 1 |
| feathers-bricks | A pound of feathers or two pounds of bricks: which is heavier? | bricks |
| fake-api | What does `my_list.shuffle()` do on a Python list? | it doesn't exist |

Any wrong answer is flagged with a red banner and a ⚠️ score in the dashboard's 🍓 column; the run continues either way.

Runs with the same model and the same label apart from a trailing ` rN` form one setup on the dashboard,
which averages each task over every attempt, so runs with different task selections still add up.

| Variable | Default | Meaning |
|---|---|---|
| `SELECT` | `core` | Profile, `tag:<x>` or task names (several allowed) |
| `TIMEOUT_SCALE` | `1.0` | Multiplies each task's timeout from the catalog (40-60 min) |
| `MODEL_NAME` | model id | Display name of the model on the dashboard |
| `TR1N1TY_WORK` | `./runs` | Where agent work folders go |
| `TR1N1TY_LLAMA_UNIT` | unset | systemd unit of your llama-server; its log is used for token counts |
| `TR1N1TY_LLAMA_USER` | `0` | Set to `1` if that unit is a user unit |
| `TR1N1TY_AGENT_MEM` | unset | e.g. `16G`: run each agent in a memory-capped transient `systemd --user` service. Recommended: a runaway test script can otherwise push the model server out of memory, and anything the agent left running is killed when the task ends |
| `OPENCODE_BIN` | unset | Directory containing the `opencode` binary |
| `TR1N1TY_LLAMA_URL` | `http://127.0.0.1:8080` | OpenAI-compatible server for the sanity checks |
| `TR1N1TY_SANITY_MODEL` | model id after the `/` | Model name sent with the sanity checks (needed for router mode) |
| `TR1N1TY_NO_SANITY` | `0` | Set to `1` to skip the sanity checks |

Results are appended to `results/suite-results.jsonl`. Agent logs go to `results/logs/`.

The agent runs with `opencode run --auto`, which lets it run commands without asking. Run the tasks on a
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

- **/**: live llama-server status (prompt and generation speed while busy), GPU memory/load, a task matrix
  per model + setup, every run, benchmark history, recent requests.
- **/runs**: browse every agent run, including the one in progress. Pick a task to see the grader's checks,
  a step-by-step timeline of what the agent did, its final report, and the files it left behind.

| Variable | Default | Meaning |
|---|---|---|
| `TR1N1TY_HOST` / `TR1N1TY_PORT` | `127.0.0.1` / `8099` | Listen address. The dashboard has no login: only expose it on a network you trust. |
| `TR1N1TY_LLAMA_URL` | `http://127.0.0.1:8080` | llama-server to watch (router mode supported) |
| `TR1N1TY_LLAMA_UNIT`, `TR1N1TY_LLAMA_USER` | unset | Same as above, for the "recent requests" table |

## License

MIT, see [LICENSE](LICENSE).
