"""Job definitions, states and per-job results."""
import enum
import inspect
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional


class JobState(enum.Enum):
    PENDING = "pending"          # waiting for dependencies, a concurrency slot or rate-limit tokens
    RUNNING = "running"          # an attempt's function is executing
    RETRY_WAIT = "retry_wait"    # an attempt failed; waiting for the next attempt to start
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"

    @property
    def is_terminal(self) -> bool:
        return self in TERMINAL_STATES


TERMINAL_STATES = frozenset({JobState.SUCCEEDED, JobState.FAILED, JobState.TIMED_OUT,
                             JobState.CANCELLED, JobState.SKIPPED})


@dataclass
class JobContext:
    """Passed to the job function on every attempt."""
    name: str
    attempt: int                       # 1 for the first attempt, 2 for the first retry, ...
    results: dict                      # dependency name -> value returned by that dependency
    clock: Any = field(repr=False, default=None)

    def now(self) -> float:
        return self.clock.now()


@dataclass
class Job:
    """A unit of work.

    fn          async function called as ``await fn(ctx)`` for every attempt (ctx: JobContext)
    deps        names of jobs that must succeed before this job starts
    tags        labels; a tag with a rate limit configured on the scheduler limits this job's attempts
    retries     extra attempts after a failed or timed-out attempt (0 = run once)
    backoff     base delay in seconds before a retry (see retry_delay)
    max_backoff upper bound for a single retry delay (None = no bound)
    timeout     seconds an attempt may run before it is cancelled (None = no limit)
    """
    name: str
    fn: Callable[[JobContext], Awaitable[Any]]
    deps: tuple = ()
    tags: tuple = ()
    retries: int = 0
    backoff: float = 1.0
    max_backoff: Optional[float] = None
    timeout: Optional[float] = None

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("job name must be a non-empty string")
        if not inspect.iscoroutinefunction(self.fn) and not inspect.iscoroutinefunction(
                getattr(self.fn, "__call__", None)):
            raise TypeError(f"job {self.name!r}: fn must be an async function")
        if isinstance(self.deps, str) or isinstance(self.tags, str):
            raise TypeError(f"job {self.name!r}: deps and tags must be sequences of strings")
        self.deps = tuple(self.deps)
        self.tags = tuple(self.tags)
        if len(set(self.deps)) != len(self.deps):
            raise ValueError(f"job {self.name!r}: duplicate dependency")
        if not isinstance(self.retries, int) or self.retries < 0:
            raise ValueError(f"job {self.name!r}: retries must be an int >= 0")
        if self.backoff < 0:
            raise ValueError(f"job {self.name!r}: backoff must be >= 0")
        if self.max_backoff is not None and self.max_backoff < 0:
            raise ValueError(f"job {self.name!r}: max_backoff must be >= 0")
        if self.timeout is not None and self.timeout <= 0:
            raise ValueError(f"job {self.name!r}: timeout must be > 0")

    def retry_delay(self, failed_attempt: int) -> float:
        """Seconds to wait after attempt number `failed_attempt` (1-based) failed.

        backoff, 2*backoff, 4*backoff, ... capped at max_backoff.
        """
        delay = self.backoff * (2 ** (failed_attempt - 1))
        if self.max_backoff is not None:
            delay = min(delay, self.max_backoff)
        return delay


@dataclass
class JobResult:
    name: str
    state: JobState
    attempts: int = 0                    # number of times fn was called
    value: Any = None                    # return value when SUCCEEDED
    error: Optional[str] = None          # repr of the last exception, "timeout", or a reason
    started_at: Optional[float] = None   # start of the first attempt
    finished_at: Optional[float] = None  # when the job reached its terminal state
