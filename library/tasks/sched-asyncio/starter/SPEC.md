# jobrun: specification

`jobrun` runs a DAG of async jobs with dependencies, retries with exponential backoff, a global
concurrency limit, per-tag rate limits (token buckets), timeouts and cancellation, and records an
event log and a summary. This document is the contract; the tests and the users rely on it.

```python
from jobrun import Job, RateLimit, Scheduler, run

async def fetch(ctx):                       # ctx: JobContext(name, attempt, results, clock)
    ...
    return value

async def main():
    s = Scheduler(max_concurrency=4, rate_limits={"api": RateLimit(rate=2, burst=3)})
    s.add(Job("fetch", fetch, tags=("api",), retries=3, backoff=0.5, timeout=10))
    s.add(Job("report", make_report, deps=("fetch",)))
    summary = await s.run()
    print(summary)

run(main())          # jobrun.run = deterministic virtual-time loop; asyncio.run(main()) also works
```

## 1. Jobs

`Job(name, fn, deps=(), tags=(), retries=0, backoff=1.0, max_backoff=None, timeout=None)`

- `fn` is an async function, called as `await fn(ctx)` once per attempt. `ctx.attempt` is 1 for the
  first attempt, 2 for the first retry, and so on. `ctx.results` maps each dependency's name to the
  value it returned.
- `deps`: names of jobs that must **succeed** before this job may start.
- `tags`: labels. Tags that have a `RateLimit` in the scheduler limit how often the job's attempts start.
- `retries`: extra attempts after a failed attempt (so at most `retries + 1` attempts).
- `timeout`: seconds an attempt may run (None = unlimited).

Jobs may be added in any order. `run()` raises `ValueError` for an unknown dependency, a job that
depends on itself, or a dependency cycle; `RuntimeError` if called twice. `add()` after `run()` has
started raises `RuntimeError`; a duplicate name raises `ValueError`.

## 2. States

`pending` (waiting for dependencies, a slot or tokens; never ran yet), `running`, `retry_wait` (an
attempt failed, the next one has not started yet), and the terminal states `succeeded`, `failed`,
`timed_out`, `cancelled`, `skipped`. Every job ends in exactly one terminal state and never leaves it.

## 3. Life of a job

1. The job waits until all its dependencies have succeeded. **While waiting for dependencies (or for a
   retry, step 5) a job holds no concurrency slot and no rate-limit tokens.**
2. Each attempt (the first one and every retry) then:
   a. acquires one of the `max_concurrency` slots,
   b. waits for rate-limit tokens: one token from the bucket of **each** of its tags that has a limit,
      all taken at the same instant, as soon as every one of those buckets has a token,
   c. calls the function right away (event `start`).
3. The attempt ends when the function has finished:
   - it returns: the job ends `succeeded` with that value;
   - it raises: the attempt failed (event `error`);
   - it is still running after `timeout` seconds: the function is cancelled (it receives
     `asyncio.CancelledError`) and the attempt failed by timing out (event `timeout`). The attempt
     only ends, and its slot is only released, when the function has actually finished, including
     any cleanup it does after the cancellation (`finally:` blocks may await).
   (If a function finishes exactly at the timeout instant, either outcome is acceptable.)
4. A failed attempt is retried if the job has made at most `retries` attempts so far.
5. Retry delay: after attempt `k` (1-based) failed, the job waits
   `min(backoff * 2**(k-1), max_backoff)` seconds (no cap if `max_backoff` is None), counted from the
   end of attempt `k` (event `retry`, detail = the delay), then goes back to step 2: the retry needs a
   slot and tokens like any attempt. Example: `backoff=1, max_backoff=3`: delays 1, 2, 3, 3, ...
6. If no retry is left, the job ends `failed` if its **last** attempt raised, `timed_out` if its
   **last** attempt timed out. Earlier attempts do not matter.

## 4. Dependencies that do not succeed

When a job ends in any terminal state other than `succeeded`, each of its dependents that has not
ended yet ends **immediately**: `cancelled` if the job was cancelled, `skipped` otherwise (failed,
timed out or skipped). This applies transitively. A job therefore takes its state from the first of
its dependencies that ends unsuccessfully, and its function never runs.

## 5. Cancellation

`Scheduler.cancel(name)`: `KeyError` for an unknown job. Returns `False` (and changes nothing) if the
job is already in a terminal state. Otherwise returns `True`, and the job **will end `cancelled`**:

- called before `run()`: the job ends `cancelled` when `run()` starts; its function never runs;
- job waiting (dependencies, slot, tokens, retry delay): it ends `cancelled` immediately and its
  function does not run (again);
- job running: the function is cancelled (it receives `asyncio.CancelledError`); the job ends
  `cancelled` once the function has finished, and is never retried. This holds even if the function
  happens to return or raise at the same instant: after `cancel()` returned `True`, the job ends
  `cancelled`, never `succeeded`, `failed` or `timed_out`.

Its dependents end `cancelled` (section 4).

## 6. Guarantees (all hold at every instant of a run)

- At most `max_concurrency` job functions are running. A function counts as running from its call
  until it has returned or raised, including cleanup after a cancellation.
- Rate limits: a tag's bucket holds at most `burst` tokens, starts full, and refills continuously at
  `rate` tokens per second. So for every rate-limited tag, in any time window of length `d`, at most
  `burst + rate * d` attempts of jobs with that tag start, no matter how long the tag was idle before.
- A job never starts before all its dependencies have succeeded, never makes more than `retries + 1`
  attempts, and its function never runs twice at the same time.
- When `run()` returns, every job is in a terminal state and every task the scheduler created has
  finished: no job function (even a cancelled one doing cleanup) and no internal task is still running.

## 7. Events and summary

`scheduler.events` is the event log: `Event(time, job, kind, attempt, detail)`. Kinds: `start`,
`error`, `timeout`, `retry` (per attempt), and exactly one terminal event per job whose kind is the
job's final state (`succeeded`, `failed`, `timed_out`, `cancelled`, `skipped`).

`run()` returns a `Summary`: `total`, one count per terminal state (`succeeded`, `failed`,
`timed_out`, `cancelled`, `skipped`; they add up to `total`), `attempts` (attempts started, all jobs),
`results` (name -> `JobResult(name, state, attempts, value, error, started_at, finished_at)`).

## 8. Time

The scheduler reads time only through its clock (`jobrun.clock`). Under `jobrun.run()` /
`VirtualTimeLoop` time is virtual: sleeps and timeouts complete instantly in real time but in the right
order, so tests are exact. If everything blocks forever, the virtual loop raises
`jobrun.clock.Deadlock` instead of hanging.
