# Task: fix the `Conveyor` job queue (Elixir/OTP) and add graceful draining

This directory is `Conveyor`, a small Elixir/OTP application (a Mix project, no dependencies) that
runs named in-memory job queues. Several services use it; they call only the public functions of
the `Conveyor` module.

    mix.exs                          Mix project, application callback Conveyor.Application
    lib/conveyor.ex                  public API (client side): start_queue, stop_queue, whereis,
                                     enqueue, status, await, info, drain (stub)
    lib/conveyor/application.ex      supervision tree: Registry, Task.Supervisor, DynamicSupervisor
    lib/conveyor/queue.ex            the queue GenServer (one per queue name)
    lib/conveyor/runner.ex           runs a job function and turns raise/throw into an outcome
    test/test_helper.exs             test helpers (blocking jobs, polling)
    test/conveyor_test.exs           visible ExUnit tests (they pass on the current code)

Use the `elixir` / `mix` that come first on `PATH` (Elixir 1.20 on Erlang/OTP 28; check with
`elixir --version`). Build and test with `mix compile` and `mix test`. Everything works offline.

`mix test` passes, but users have reported the bugs below. Your job:

1. **Find and fix the root cause of every bug report**, so that the code follows the contract in
   this file. Several bugs are about OTP itself: supervision, restarts, links and monitors, process
   ownership, races between processes.
2. **Implement `Conveyor.drain/2`** exactly as specified below.
3. Keep the public API unchanged: every public function of `Conveyor` keeps its name, arity and
   return values as documented here. `start_queue/2` must keep returning (and `whereis/1` keep
   finding) **the pid of the queue GenServer itself**, the process that the API calls: the tests
   kill it with `Process.exit(pid, :kill)` to simulate a crash and pause it with
   `:sys.suspend/1`. Apart from that you may restructure freely: change internals, add modules,
   add processes or children to the supervision tree.
4. Do not change `mix.exs` and do not add dependencies (the grader uses the original `mix.exs`).
   Do not modify `test/conveyor_test.exs` or `test/test_helper.exs`; you may add your own test
   files in `test/`.

Work in the current directory.

## The contract

A **job** is a zero-arity function plus an `id` (any term) that is unique within its queue. A queue
runs at most `max_concurrency` jobs at the same time, each in its own process, and starts them in
the order they were enqueued (FIFO). A job's **outcome** is one of:

- `{:done, value}`: the function returned `value`
- `{:failed, {:raised, message}}`: it raised an exception (`Exception.message/1`)
- `{:failed, {:thrown, value}}`: it threw `value`
- `{:failed, {:exit, reason}}`: its process exited with `reason` without returning, for example
  `exit(:boom)` gives `{:exit, :boom}`, `exit({:shutdown, :x})` gives `{:exit, {:shutdown, :x}}`,
  and a job process killed with `Process.exit(pid, :kill)` gives `{:exit, :killed}`.

A job that ended in any of these ways is **finished**: its slot is free for the next pending job,
every caller waiting for it in `await` gets the outcome, and the outcome is **kept** (`status`,
`await`) until the queue is stopped.

Functions (`name` is any term):

- `start_queue(name, opts)` -> `{:ok, pid}` | `{:error, :already_started}`. Options:
  `max_concurrency` (default 2), `call_timeout` in ms (default 5000; the timeout of the client
  calls made by `enqueue`, `status` and `info`).
- `stop_queue(name)` -> `:ok` | `{:error, :no_queue}`. Stops the queue for good (it is not
  restarted). **By the time it returns**, the queue's running job processes have exited. Pending
  jobs never start. The queue's results are forgotten: a new queue started later with the same
  name starts empty.
- `whereis(name)` -> pid of the queue process, or `nil`.
- `enqueue(name, id, fun)` -> `{:ok, :queued}` | `{:ok, :duplicate}` | `{:error, reason}`.
  **A job id runs at most once per queue**: if the queue already knows the id (pending, running,
  or finished and kept), the call returns `{:ok, :duplicate}` and the new function is never run.
  On a call timeout `enqueue` retries the call once (callers also retry on their own); a timed-out
  call may still be processed by the queue later, so retries rely on the duplicate rule. If the
  retry also times out it returns `{:error, :timeout}`.
- `status(name, id)` -> `:pending` | `:running` | outcome | `:not_found`.
- `await(name, id, timeout)` (timeout in ms or `:infinity`) -> the outcome as soon as the job
  finishes (at once if it already has), `:not_found` for an unknown id, or `{:error, :timeout}`
  when `timeout` ms pass first.
- `info(name)` -> `%{pending: p, running: r, waiters: w, finished: f}`: number of pending jobs,
  running jobs, callers currently blocked in `await` for this queue, and kept outcomes.

**Errors.** Every function above (except `whereis`) returns `{:error, :no_queue}` when the queue
is not running: never started, stopped, or crashed and not (yet) restarted. This includes the
races where the queue dies after the caller looked it up or while the call is in progress. **No
`Conveyor` function may raise or exit because of the state of a queue process.**

**Waiters.** A caller counts in `info.waiters` only while it is blocked in `await`. When `await`
returns `{:error, :timeout}`, that caller is already no longer counted. If a waiting caller process
dies, the queue stops counting it within a second. (Long-running queues must not accumulate
waiter entries.)

**Crashes and restarts.** If a queue process crashes or is killed, `Conveyor.QueueSup` restarts it
under the same name with the same options (restart intensity: 100 restarts in 5 s; the tests stay
well below that). Then:
- the job processes that the dead queue process had started are killed (they all exit within
  0.5 s of the crash; no orphaned job processes, ever);
- pending and running jobs of the crashed instance are lost (their ids are `:not_found` and may be
  enqueued again);
- **outcomes of finished jobs survive** any number of crashes: `status`, `await` and
  `info.finished` still see them, and their ids are still duplicates.

Results of different queues are independent.

## Bug reports

1. "Our mailer enqueues with `call_timeout: 50`. When the queue is busy, some emails go out twice.
   Also, enqueueing an id that is currently running, or that already finished, runs the job again."
2. "Jobs that call `exit/1` or whose process gets killed show `:running` forever, `await` on them
   never returns, and after `max_concurrency` such jobs the queue stops starting jobs at all."
3. "After a queue process crashed, the job processes it had started kept running (we see them in
   the observer, and they pile up). `stop_queue` leaves running jobs alive, too."
4. "When a queue process crashes it is gone for good; every call fails until we restart the node."
5. "When a queue restarts, all outcomes of finished jobs are lost: `status` says `:not_found`, and
   the same ids can be enqueued and run again."
6. "Any `Conveyor` call for a queue that does not exist raises a `MatchError`, and calls made while
   a queue is crashing sometimes exit the caller with `:noproc`."
7. "The memory of our long-running queues keeps growing. `info/1` shows thousands of waiters even
   though nobody is waiting: callers whose `await` timed out, or that died, are still counted."

## New feature: `Conveyor.drain(name, timeout_ms)`

Graceful shutdown with a deadline (`timeout_ms` is a non-negative integer):

- Returns `{:error, :no_queue}` if the queue is not running, and `{:error, :draining}` if a drain
  of this queue is already in progress.
- From the moment the drain starts, `enqueue` on that queue returns `{:error, :draining}` (for any
  id, known or not). `status`, `await` and `info` keep working normally.
- Draining finishes the work that is already there: running jobs keep running, and **pending jobs
  keep being started** in FIFO order as slots free up, still at most `max_concurrency` at a time.
- If every job has finished before the deadline, `drain` returns
  `{:ok, %{done: d, failed: f}}` as soon as the last one finishes, where `d` / `f` count the jobs
  that finished with `{:done, _}` / `{:failed, _}` **after the drain started** (jobs finished
  earlier are not counted). An idle queue returns `{:ok, %{done: 0, failed: 0}}` at once.
- Otherwise, when `timeout_ms` has passed, every job still running is killed, every job still
  pending is dropped (never started), and `drain` returns promptly (within a few hundred ms of the
  deadline) with
  `{:timeout, %{done: d, failed: f, killed: killed_ids, dropped: dropped_ids}}`, where `killed_ids`
  and `dropped_ids` are lists sorted with `Enum.sort/1`. Every caller blocked in `await` for a
  killed or dropped job gets `{:failed, :drain_timeout}`.
- In both cases the queue then stops for good, exactly like `stop_queue`: **by the time `drain`
  returns**, the queue process and all its job processes have exited, the queue is not restarted,
  its results are forgotten, and calls for that name return `{:error, :no_queue}` until a new
  queue is started with that name.

## How your work is graded (hidden tests)

The grader copies your project, restores the original `mix.exs`, replaces `test/` with the
original visible tests plus hidden ExUnit tests (and its own `test_helper.exs` with the same
helpers), runs `mix compile` (**if it does not compile, the score is 0**), then runs each hidden
test file separately with `mix test <file> --seed 0`, with the VM limited to 4 schedulers and a
timeout per test, so a hang only fails its own test. The hidden tests use only the public API
above plus `Process.exit/2`, `:sys.suspend/1` and `:sys.resume/1` on queue pids. They include:

- regression tests for every bug report and tests of every rule of the contract above, including
  crash/restart scenarios (`Process.exit(queue_pid, :kill)`, several times in a row) and killed jobs;
- an `enqueue` that times out because the queue process is suspended, then is resumed;
- calls from many processes racing with a queue being killed;
- a seeded stress test: 40 processes enqueue (and some await) 1000 jobs over 60 ids, including
  jobs that raise, throw and exit; every id must run exactly once with the right outcome;
- a process-leak check: the number of processes in the VM (`Process.list/0`) after `stop_queue`
  must be back to the number before `start_queue` (no leaked job, waiter or helper processes);
- the drain feature, including its deadline (timeouts in the tests are small, e.g. 100-200 ms).

Scoring (20 points): visible tests 1, duplicates and retries 2.5, jobs that exit or are killed
1.5, supervision/restarts/results surviving crashes 5, missing or crashing queues 1.5, waiters 1.5,
stress + leak check 2.5, drain 4.5.
