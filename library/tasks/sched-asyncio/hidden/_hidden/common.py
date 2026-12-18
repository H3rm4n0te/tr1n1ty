"""Helpers shared by the hidden tests."""
import asyncio

from jobrun import clock as vclock

EPS = 1e-6


def run(coro, max_time=100000):
    return vclock.run(coro, max_time=max_time, max_steps=2_000_000)


def now():
    return asyncio.get_running_loop().time()


class Rec:
    """Records every call of every instrumented job function."""

    def __init__(self):
        self.calls = {}          # name -> list of dicts
        self.live = 0
        self.max_live = 0
        self.seq = 0
        self.active = set()
        self.overlap = []

    def tick(self):
        self.seq += 1
        return self.seq

    def fn(self, name, plan, cleanup=0.0, value=None):
        """plan: list of (duration, 'ok'|'raise'); the last entry repeats."""
        rec = self

        async def job_fn(ctx):
            c = {"attempt": ctx.attempt, "start": now(), "start_seq": rec.tick(), "outcome": None,
                 "cancel_at": None, "end": None}
            rec.calls.setdefault(name, []).append(c)
            if name in rec.active:
                rec.overlap.append((name, c["start"]))
            rec.active.add(name)
            rec.live += 1
            rec.max_live = max(rec.max_live, rec.live)
            dur, kind = plan[min(ctx.attempt - 1, len(plan) - 1)]
            try:
                if dur:
                    await asyncio.sleep(dur)
                if kind == "raise":
                    c["outcome"] = "raise"
                    raise ValueError(f"{name} attempt {ctx.attempt} failed")
                c["outcome"] = "ok"
                return value if value is not None else f"{name}:{ctx.attempt}"
            except asyncio.CancelledError:
                c["outcome"] = "cancelled"
                c["cancel_at"] = now()
                if cleanup:
                    await asyncio.sleep(cleanup)
                raise
            finally:
                rec.live -= 1
                rec.active.discard(name)
                c["end"] = now()
                c["end_seq"] = rec.tick()

        return job_fn

    def starts(self, name):
        return [c["start"] for c in self.calls.get(name, [])]


async def cancel_at(sched, t, name, out=None):
    await asyncio.sleep(t - now())
    r = sched.cancel(name)
    if out is not None:
        out.append((name, t, r))
    return r
