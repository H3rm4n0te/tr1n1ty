"""The job scheduler."""
import asyncio
from typing import Dict, List, Optional

from . import graph
from .clock import Clock, LoopClock
from .events import ERROR, RETRY, START, TIMEOUT, Event, EventLog
from .job import Job, JobContext, JobResult, JobState
from .ratelimit import RateLimit, TokenBucket
from .summary import Summary, build_summary

_OK, _ERROR, _TIMEOUT, _CANCELLED = "ok", "error", "timeout", "cancelled"


class _Entry:
    """Runtime bookkeeping for one job during a run."""

    def __init__(self, job: Job):
        self.job = job
        self.state = JobState.PENDING
        self.attempts = 0
        self.value = None
        self.error: Optional[str] = None
        self.started_at: Optional[float] = None
        self.finished_at: Optional[float] = None
        self.cancel_requested = False
        self.task: Optional[asyncio.Task] = None      # the job's own task (_job_main)
        self.fn_task: Optional[asyncio.Task] = None   # the running attempt's function
        self.dependents: List["_Entry"] = []
        self.deps_left = len(job.deps)
        self.deps_ready: Optional[asyncio.Event] = None
        self.last_failure = JobState.FAILED            # final state if no more retries happen

    def result(self) -> JobResult:
        return JobResult(self.job.name, self.state, self.attempts, self.value, self.error,
                         self.started_at, self.finished_at)


class Scheduler:
    """Runs a DAG of jobs.

    max_concurrency  attempts that may run at the same time (over all jobs)
    rate_limits      {tag: RateLimit}; every attempt of a job takes one token from the bucket of each
                     of its tags that has a limit
    clock            time source (default LoopClock: the running event loop's time)
    max_failures     circuit breaker: after this many jobs ended failed/timed_out, stop (None = off)
    """

    def __init__(self, *, max_concurrency: int = 4, rate_limits: Optional[Dict[str, RateLimit]] = None,
                 clock: Optional[Clock] = None, max_failures: Optional[int] = None):
        if not isinstance(max_concurrency, int) or max_concurrency < 1:
            raise ValueError("max_concurrency must be an int >= 1")
        if max_failures is not None and (not isinstance(max_failures, int) or max_failures < 1):
            raise ValueError("max_failures must be None or an int >= 1")
        self.max_concurrency = max_concurrency
        self.max_failures = max_failures
        self.rate_limits = dict(rate_limits or {})
        for tag, lim in self.rate_limits.items():
            if not isinstance(lim, RateLimit):
                raise TypeError(f"rate limit for tag {tag!r} must be a RateLimit")
        self.clock = clock or LoopClock()
        self.events = EventLog()
        self._jobs: Dict[str, _Entry] = {}
        self._phase = "new"          # new -> running -> done
        self._slots: Optional[asyncio.Semaphore] = None
        self._buckets: Dict[str, TokenBucket] = {}
        self._failures = 0
        self._circuit_open = False

    # ------------------------------------------------------------------ public API
    def add(self, job: Job) -> Job:
        if self._phase != "new":
            raise RuntimeError("jobs can only be added before run()")
        if job.name in self._jobs:
            raise ValueError(f"duplicate job name {job.name!r}")
        self._jobs[job.name] = _Entry(job)
        return job

    def add_job(self, name: str, fn, **kwargs) -> Job:
        return self.add(Job(name, fn, **kwargs))

    def state(self, name: str) -> JobState:
        return self._jobs[name].state

    def result(self, name: str) -> JobResult:
        return self._jobs[name].result()

    def cancel(self, name: str) -> bool:
        """Cancel a job and, through it, every job that depends on it.

        Returns False if the job already reached a terminal state, else True; after True the job
        ends CANCELLED. Works before and during run().
        """
        e = self._jobs[name]
        if e.state.is_terminal:
            return False
        e.cancel_requested = True
        if self._phase != "running":
            return True                       # applied when run() starts
        if e.fn_task is not None:
            if not e.fn_task.done():
                e.fn_task.cancel()            # _attempt sees cancel_requested when the function ends
        elif e.task is not None:
            e.task.cancel()                   # waiting: wake it up with CancelledError
        return True

    async def run(self) -> Summary:
        if self._phase != "new":
            raise RuntimeError("run() can only be called once")
        deps = {n: e.job.deps for n, e in self._jobs.items()}
        graph.validate(deps)
        order = [self._jobs[n] for n in graph.topo_order(deps)]
        self._phase = "running"
        started = self.clock.now()
        self._slots = asyncio.Semaphore(self.max_concurrency)
        self._buckets = {tag: TokenBucket(lim.rate, lim.burst) for tag, lim in self.rate_limits.items()}
        for e in order:
            e.deps_ready = asyncio.Event()
            if e.deps_left == 0:
                e.deps_ready.set()
            for d in e.job.deps:
                self._jobs[d].dependents.append(e)
        for e in order:
            e.task = asyncio.create_task(self._job_main(e), name=f"jobrun:{e.job.name}")
        for e in order:
            if e.cancel_requested and not e.state.is_terminal:
                self._resolve(e, JobState.CANCELLED, "cancelled")
        tasks = [e.task for e in order]
        try:
            if tasks:
                await asyncio.wait(tasks)
        except asyncio.CancelledError:
            for e in order:
                self.cancel(e.job.name)
            await asyncio.wait(tasks)
            raise
        finally:
            self._phase = "done"
        for t in tasks:
            if not t.cancelled() and t.exception() is not None:
                raise t.exception()
        return build_summary([self._jobs[n].result() for n in self._jobs], started, self.clock.now(),
                             self._circuit_open)

    # ------------------------------------------------------------------ internals
    def _log(self, e: Optional[_Entry], kind: str, attempt=None, detail=""):
        self.events.append(Event(self.clock.now(), e.job.name if e else None, kind, attempt, detail))

    def _finish(self, e: _Entry, state: JobState, error=None, value=None):
        """Put job `e` into terminal `state` and propagate to its dependents."""
        if e.state.is_terminal:
            return
        e.state = state
        e.finished_at = self.clock.now()
        e.value = value
        if state is JobState.SUCCEEDED:
            e.error = None
        elif error is not None:
            e.error = error
        self._log(e, state.value, detail=error or "")
        if state is JobState.SUCCEEDED:
            for d in e.dependents:
                d.deps_left -= 1
                if d.deps_left == 0:
                    d.deps_ready.set()
        else:
            follow = JobState.CANCELLED if state is JobState.CANCELLED else JobState.SKIPPED
            for d in e.dependents:
                self._resolve(d, follow, f"dependency {e.job.name} {state.value}")
        if state in (JobState.FAILED, JobState.TIMED_OUT):
            self._failures += 1
            if (self.max_failures is not None and not self._circuit_open
                    and self._failures >= self.max_failures):
                self._open_circuit()

    def _resolve(self, e: _Entry, state: JobState, reason: str):
        """End a job that is not running from the outside, and stop its task."""
        if e.state.is_terminal:
            return
        self._finish(e, state, reason)
        if e.task is not None and e.task is not asyncio.current_task():
            e.task.cancel()

    def _open_circuit(self):
        self._circuit_open = True
        self._log(None, "circuit_open", detail=f"{self._failures} failures")
        for e in list(self._jobs.values()):
            if not e.state.is_terminal and e.attempts == 0:
                self._resolve(e, JobState.CANCELLED, "circuit open")
        for e in list(self._jobs.values()):
            if e.state is JobState.RETRY_WAIT:
                self._resolve(e, e.last_failure, "circuit open")

    async def _job_main(self, e: _Entry):
        job = e.job
        try:
            if e.deps_left:
                await e.deps_ready.wait()
            while True:
                async with self._slots:
                    await self._take_tokens(e)
                    outcome, value = await self._attempt(e)
                if outcome == _OK:
                    self._finish(e, JobState.SUCCEEDED, value=value)
                    return
                if outcome == _CANCELLED:
                    self._finish(e, JobState.CANCELLED, "cancelled")
                    return
                e.last_failure = JobState.TIMED_OUT if outcome == _TIMEOUT else JobState.FAILED
                if e.attempts > job.retries or self._circuit_open:
                    self._finish(e, e.last_failure)
                    return
                delay = job.retry_delay(e.attempts)
                e.state = JobState.RETRY_WAIT
                self._log(e, RETRY, e.attempts, f"{delay:g}")
                await self.clock.sleep(delay)
        except asyncio.CancelledError:
            if e.state.is_terminal:          # resolved from outside (dependency, circuit breaker)
                return
            if e.cancel_requested:
                self._finish(e, JobState.CANCELLED, "cancelled")
                return
            raise

    async def _take_tokens(self, e: _Entry):
        """Wait until every rate-limited tag of the job has a token, then take them all at once."""
        buckets = [self._buckets[t] for t in sorted(set(e.job.tags)) if t in self._buckets]
        while buckets:
            now = self.clock.now()
            wait = max(b.wait_time(now) for b in buckets)
            if wait <= 0:
                for b in buckets:
                    b.take(now)
                return
            await self.clock.sleep(wait)

    async def _attempt(self, e: _Entry):
        """Run one attempt of the job's function. Returns (outcome, value)."""
        job = e.job
        e.attempts += 1
        n = e.attempts
        if e.started_at is None:
            e.started_at = self.clock.now()
        e.state = JobState.RUNNING
        self._log(e, START, n)
        ctx = JobContext(job.name, n, {d: self._jobs[d].value for d in job.deps}, self.clock)
        fn_task = asyncio.create_task(job.fn(ctx), name=f"jobrun:{job.name}#{n}")
        e.fn_task = fn_task
        timed_out = False
        try:
            done, _ = await asyncio.wait({fn_task}, timeout=job.timeout)
            if not done:
                timed_out = True
                fn_task.cancel()
                await asyncio.wait({fn_task})       # let the function finish its cleanup
        except asyncio.CancelledError:
            fn_task.cancel()
            await asyncio.wait({fn_task})
            raise
        finally:
            e.fn_task = None
        exc = None if fn_task.cancelled() else fn_task.exception()
        if e.cancel_requested:
            return _CANCELLED, None
        if timed_out:
            e.error = "timeout"
            self._log(e, TIMEOUT, n)
            return _TIMEOUT, None
        if fn_task.cancelled():
            exc = asyncio.CancelledError("job function was cancelled")
        if exc is not None:
            e.error = repr(exc)
            self._log(e, ERROR, n, repr(exc))
            return _ERROR, exc
        return _OK, fn_task.result()
