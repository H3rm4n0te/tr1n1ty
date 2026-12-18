"""Small demo: python3 examples/demo.py"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from jobrun import Job, RateLimit, Scheduler, run  # noqa: E402


def work(seconds, fail_attempts=0, value=None):
    async def fn(ctx):
        await asyncio.sleep(seconds)
        if ctx.attempt <= fail_attempts:
            raise RuntimeError(f"{ctx.name}: flaky (attempt {ctx.attempt})")
        return value if value is not None else f"{ctx.name} done"
    return fn


async def main():
    s = Scheduler(max_concurrency=2, rate_limits={"api": RateLimit(rate=1, burst=2)})
    s.add(Job("download", work(2, fail_attempts=1), tags=("api",), retries=2, backoff=0.5))
    s.add(Job("metadata", work(1), tags=("api",)))
    s.add(Job("thumbnails", work(3), deps=("download",), timeout=2.5))
    s.add(Job("index", work(1), deps=("download", "metadata")))
    s.add(Job("publish", work(0.5), deps=("index", "thumbnails")))
    summary = await s.run()
    print(s.events.dump())
    print()
    print(summary)


if __name__ == "__main__":
    run(main())
