"""Time source for jobrun, plus a deterministic virtual-time event loop.

DO NOT MODIFY THIS FILE. The test harness depends on it and it is replaced by the original
version whenever the test suite runs.

The scheduler never reads the wall clock itself; it asks a ``Clock``. The default ``LoopClock``
reads the running event loop's time and sleeps with ``asyncio.sleep``. Under ``VirtualTimeLoop``
the loop's time is virtual: whenever no task is ready to run, the loop jumps straight to the next
timer instead of waiting. Every sleep, timeout and backoff therefore happens in virtual time, so
tests are exact and finish instantly. Use ``run()`` like ``asyncio.run()``.

If, under ``VirtualTimeLoop``, no task is ready and no timer is pending while the main coroutine
has not finished, nothing could ever happen again: the loop raises ``Deadlock`` instead of
hanging forever. (With a real event loop the same program would simply hang.)

Do not use threads or real I/O under ``VirtualTimeLoop``.
"""
import asyncio
import selectors

__all__ = ["Clock", "LoopClock", "VirtualTimeLoop", "Deadlock", "VirtualTimeExceeded", "run",
           "pending_tasks"]


class Deadlock(RuntimeError):
    """Raised by VirtualTimeLoop when every task is blocked and no timer is pending."""


class VirtualTimeExceeded(RuntimeError):
    """Raised by VirtualTimeLoop when virtual time or the step budget runs past its limit."""


class Clock:
    """Interface of a time source: ``now()`` in seconds and ``await sleep(seconds)``."""

    def now(self) -> float:
        raise NotImplementedError

    async def sleep(self, seconds: float) -> None:
        raise NotImplementedError


class LoopClock(Clock):
    """Default clock: the running event loop's time (virtual under VirtualTimeLoop)."""

    def now(self) -> float:
        return asyncio.get_running_loop().time()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(max(0.0, seconds))


class _VirtualSelector:
    """Wraps a real selector; instead of blocking for `timeout` it advances virtual time."""

    def __init__(self, loop, real):
        self._loop = loop
        self._real = real

    def select(self, timeout=None):
        loop = self._loop
        loop._steps += 1
        if loop._max_steps is not None and loop._steps > loop._max_steps:
            raise VirtualTimeExceeded(f"more than {loop._max_steps} event loop iterations "
                                      f"(virtual time {loop._time:g}); a busy loop?")
        events = self._real.select(0)
        if events:
            return events
        if timeout is None:
            raise Deadlock(f"deadlock at virtual time {loop._time:g}: no task can run and no timer is "
                           f"pending, but the main coroutine has not finished")
        if timeout > 0:
            loop._advance(timeout)
        return []

    def __getattr__(self, name):
        return getattr(self._real, name)


class VirtualTimeLoop(asyncio.SelectorEventLoop):
    """An asyncio event loop whose clock is virtual (starts at `start`, 0.0 by default)."""

    def __init__(self, *, start=0.0, max_time=None, max_steps=None):
        self._time = float(start)
        self._max_time = max_time
        self._max_steps = max_steps
        self._steps = 0
        super().__init__(_VirtualSelector(self, selectors.DefaultSelector()))
        self._clock_resolution = 1e-9

    def time(self):
        return self._time

    def _advance(self, dt):
        self._time += dt
        if self._max_time is not None and self._time > self._max_time:
            raise VirtualTimeExceeded(f"virtual time passed {self._max_time:g} s")


def pending_tasks(loop=None):
    """Tasks of the running (or given) loop that have not finished, excluding the current task."""
    loop = loop or asyncio.get_running_loop()
    try:
        current = asyncio.current_task(loop)
    except RuntimeError:
        current = None
    return [t for t in asyncio.all_tasks(loop) if t is not current and not t.done()]


def _cancel_all(loop):
    tasks = [t for t in asyncio.all_tasks(loop) if not t.done()]
    for t in tasks:
        t.cancel()
    if tasks:
        try:
            loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
        except (Deadlock, VirtualTimeExceeded):
            pass


def run(main, *, max_time=None, max_steps=2_000_000):
    """Run coroutine `main` on a fresh VirtualTimeLoop and return its result (like asyncio.run).

    Tasks still pending when `main` returns are cancelled before the loop is closed.
    Raises Deadlock if everything blocks forever, VirtualTimeExceeded if virtual time passes
    `max_time` seconds or the loop iterates more than `max_steps` times.
    """
    loop = VirtualTimeLoop(max_time=max_time, max_steps=max_steps)
    try:
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(main)
    finally:
        try:
            _cancel_all(loop)
        finally:
            asyncio.set_event_loop(None)
            loop.close()
