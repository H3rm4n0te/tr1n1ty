# Task: fix the `jobrun` job scheduler and add a circuit breaker

This directory holds `jobrun`, a Python 3.12 asyncio package (standard library only) that runs a DAG
of async jobs with dependencies, retries with exponential backoff, a global concurrency limit,
per-tag rate limits (token buckets), timeouts and cancellation. **`SPEC.md` is the contract: read
all of it first.** Every behavior below is defined there.

Files: `jobrun/scheduler.py` (the scheduler), `jobrun/job.py`, `jobrun/ratelimit.py`,
`jobrun/events.py`, `jobrun/graph.py`, `jobrun/summary.py`, `jobrun/clock.py` (time source and a
deterministic **virtual-time** event loop: `jobrun.run(coro)` runs a coroutine where sleeps and
timeouts take no real time; if everything blocks forever it raises `jobrun.clock.Deadlock` instead
of hanging). Visible tests: `python3 -m unittest discover -s tests -t .` (they pass today).
Demo: `python3 examples/demo.py`.

## Part 1: reported problems

Users report the problems below. Each one has a **different root cause** in the code. Find and fix
the causes so that the package behaves as `SPEC.md` says. Reproduce each problem with a small test
first (use `jobrun.run` and the virtual clock; `tests/test_scheduler.py` shows how).

1. **Deadlock.** With a small `max_concurrency`, pipelines where a job that has dependents fails an
   attempt and must retry sometimes never finish: under `jobrun.run()` they end with
   `jobrun.clock.Deadlock`, in production they hang. (`examples/demo.py` shows it.)
2. **Retries ignore rate limits.** When an attempt of a rate-limited job fails, the retries start
   faster than the tag's rate limit allows.
3. **Rate-limit bursts after a quiet period.** After a tag has been idle for a while, more jobs with
   that tag start at the same moment than its `burst` allows.
4. **`cancel()` on a running job does not stick.** The job's function is cancelled, but then the job
   is retried (its function runs again) and ends `succeeded` or `failed` instead of `cancelled`.
5. **Timeouts do not wait for cleanup.** When an attempt times out, the scheduler moves on while the
   job function is still running its cleanup (`finally:` blocks that await): more job functions
   were active at once than `max_concurrency`, a job's next attempt started while its previous one
   was still cleaning up, and functions were still running after `run()` returned.
6. **Wrong retry delays.** The waits between attempts do not follow the documented backoff schedule.
7. **Wrong final state and summary counts with timeouts.** A job whose first attempt timed out and
   whose last attempt raised an exception is reported (and counted in the summary) as `timed_out`.
8. **Cancelling a job marks its dependents `skipped`.** They must end `cancelled`.

## Part 2: new feature, `max_failures` circuit breaker

Add a keyword argument `Scheduler(..., max_failures=None)`.

- `None` (default): no circuit breaker; behavior unchanged. Otherwise it must be an `int >= 1`, else
  the constructor raises `ValueError`.
- The scheduler counts the jobs that have **ended** `failed` or `timed_out` (final states only:
  failed attempts that are retried, `skipped` and `cancelled` jobs do not count). At the moment this
  count reaches `max_failures`, the **circuit opens**, once per run:
  1. The job whose ending opened the circuit is handled normally first: its dependents end
     `skipped` as usual (SPEC.md section 4).
  2. An event with `kind == "circuit_open"` and `job == None` is logged (exactly once per run).
  3. Every job that has not started its first attempt yet (state `pending`: waiting for
     dependencies, a slot or tokens) ends `cancelled` immediately, in that same instant; its
     function never runs. (Their dependents therefore end `cancelled` too.)
  4. Then every job waiting for its next attempt (state `retry_wait`, i.e. its last attempt failed
     and the next one has not started) ends immediately with the outcome of its last attempt:
     `failed` if it raised, `timed_out` if it timed out. No further attempt is made.
  5. Attempts that are running continue until they finish. If such an attempt succeeds, the job
     ends `succeeded`; if it fails or times out, the job ends `failed` / `timed_out` without any
     retry.
- `Summary` gets a new field `circuit_open: bool` (`True` if the circuit opened during the run, else
  `False`).
- `cancel()` and everything else keep working as specified.

## Rules and how your work is checked

- Keep the public API and the event kinds of `SPEC.md`. Do not modify `jobrun/clock.py` or
  `tests/test_scheduler.py`: both are replaced by their original versions before grading. You may add
  more test files.
- Python 3 standard library only. Work in the current directory.
- Hidden tests (you do not see them) import `jobrun` and run everything under `jobrun.clock`'s
  virtual-time loop:
  - one regression test per reported problem above (exact behavior from `SPEC.md`, including event
    times on the virtual clock);
  - tests of the circuit breaker exactly as specified above;
  - a seeded stress test: hundreds of random DAGs with failing and slow jobs, retries, timeouts with
    cleanup, rate-limited tags and `cancel()` calls at random moments (including the same virtual
    instant as other events), checking every guarantee in SPEC.md section 6 and the rules of sections
    3-5 and 7 on every run;
  - the visible tests, unchanged.
  Each hidden test runs in its own process with a time limit; a deadlock or hang counts as a failure.
