"""Run summary."""
from dataclasses import dataclass, field
from typing import Dict, Optional

from .job import JobResult, JobState


@dataclass
class Summary:
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    timed_out: int = 0
    cancelled: int = 0
    skipped: int = 0
    attempts: int = 0                  # function calls over all jobs
    circuit_open: bool = False         # True if max_failures was reached
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    results: Dict[str, JobResult] = field(default_factory=dict)

    def counts(self) -> Dict[str, int]:
        return {s.value: getattr(self, s.value) for s in (JobState.SUCCEEDED, JobState.FAILED,
                                                          JobState.TIMED_OUT, JobState.CANCELLED,
                                                          JobState.SKIPPED)}

    @property
    def ok(self) -> bool:
        return self.total == self.succeeded

    def __str__(self) -> str:
        return format_summary(self)


def build_summary(results, started_at=None, finished_at=None, circuit_open=False) -> Summary:
    s = Summary(started_at=started_at, finished_at=finished_at, circuit_open=circuit_open)
    for r in results:
        s.results[r.name] = r
        s.total += 1
        s.attempts += r.attempts
        if r.state.is_terminal:
            setattr(s, r.state.value, getattr(s, r.state.value) + 1)
    return s


def format_summary(s: Summary) -> str:
    width = max([len(n) for n in s.results] + [3])
    lines = [f"{'job':<{width}}  {'state':<10} {'tries':>5}  {'start':>9} {'end':>9}  error"]
    for r in s.results.values():
        start = "-" if r.started_at is None else f"{r.started_at:9.3f}"
        end = "-" if r.finished_at is None else f"{r.finished_at:9.3f}"
        lines.append(f"{r.name:<{width}}  {r.state.value:<10} {r.attempts:>5}  {start:>9} {end:>9}  "
                     f"{r.error or ''}".rstrip())
    counts = ", ".join(f"{k} {v}" for k, v in s.counts().items() if v)
    lines.append(f"{s.total} jobs: {counts or 'none'}; {s.attempts} attempts"
                 + ("; circuit open" if s.circuit_open else ""))
    return "\n".join(lines)
