"""The scheduler's event log."""
from dataclasses import dataclass
from typing import Iterator, List, Optional

# Event kinds.
START = "start"            # an attempt's function is called (attempt = its number)
ERROR = "error"            # an attempt raised (detail = repr of the exception)
TIMEOUT = "timeout"        # an attempt hit the job's timeout
RETRY = "retry"            # a retry was scheduled (detail = delay in seconds)
# Terminal kinds (exactly one per job): the JobState values.
TERMINAL_KINDS = ("succeeded", "failed", "timed_out", "cancelled", "skipped")


@dataclass(frozen=True)
class Event:
    time: float
    job: Optional[str]
    kind: str
    attempt: Optional[int] = None
    detail: str = ""

    def __str__(self):
        att = f" #{self.attempt}" if self.attempt is not None else ""
        det = f" ({self.detail})" if self.detail else ""
        return f"{self.time:10.3f}  {self.job or '-'}{att}  {self.kind}{det}"


class EventLog:
    def __init__(self):
        self._events: List[Event] = []

    def append(self, event: Event) -> None:
        self._events.append(event)

    def __iter__(self) -> Iterator[Event]:
        return iter(self._events)

    def __len__(self) -> int:
        return len(self._events)

    def __getitem__(self, i):
        return self._events[i]

    def for_job(self, name: str) -> List[Event]:
        return [e for e in self._events if e.job == name]

    def of_kind(self, *kinds: str) -> List[Event]:
        return [e for e in self._events if e.kind in kinds]

    def terminal(self, name: str) -> List[Event]:
        return [e for e in self._events if e.job == name and e.kind in TERMINAL_KINDS]

    def dump(self) -> str:
        return "\n".join(str(e) for e in self._events)
