"""Visible tests. Run: python3 -m unittest discover -s tests -t ."""
import asyncio
import unittest

from jobrun import Job, JobState, RateLimit, Scheduler, TokenBucket
from jobrun.clock import Deadlock, run

S, F, T, C, K = (JobState.SUCCEEDED, JobState.FAILED, JobState.TIMED_OUT, JobState.CANCELLED,
                 JobState.SKIPPED)


def now():
    return asyncio.get_running_loop().time()


def job_fn(seconds=1.0, fail_until=0, log=None, value=None):
    """Sleeps `seconds`; raises on attempts <= fail_until; appends (name, attempt, start) to log."""
    async def fn(ctx):
        if log is not None:
            log.append((ctx.name, ctx.attempt, now()))
        await asyncio.sleep(seconds)
        if ctx.attempt <= fail_until:
            raise RuntimeError(f"{ctx.name} attempt {ctx.attempt}")
        return value if value is not None else ctx.name
    return fn


def run_sched(build, **kw):
    async def main():
        s = Scheduler(**kw)
        build(s)
        return s, await s.run()
    return run(main())


class BasicTests(unittest.TestCase):
    def test_chain_passes_results(self):
        seen = {}

        async def report(ctx):
            seen.update(ctx.results)
            return "ok"

        s, summ = run_sched(lambda s: [s.add(Job("a", job_fn(1, value=1))), s.add(Job("b", job_fn(2, value=2))),
                                       s.add(Job("r", report, deps=("a", "b")))])
        self.assertEqual(seen, {"a": 1, "b": 2})
        self.assertTrue(summ.ok)
        self.assertEqual(summ.results["r"].value, "ok")
        self.assertAlmostEqual(summ.results["r"].started_at, 2.0)
        self.assertAlmostEqual(summ.finished_at, 2.0)

    def test_jobs_added_in_any_order(self):
        log = []
        s, summ = run_sched(lambda s: [s.add(Job("c", job_fn(1, log=log), deps=("b",))),
                                       s.add(Job("b", job_fn(1, log=log), deps=("a",))),
                                       s.add(Job("a", job_fn(1, log=log)))])
        self.assertEqual([n for n, _, _ in log], ["a", "b", "c"])
        self.assertTrue(summ.ok)

    def test_failure_skips_dependents_transitively(self):
        s, summ = run_sched(lambda s: [s.add(Job("a", job_fn(1, fail_until=9))),
                                       s.add(Job("b", job_fn(1), deps=("a",))),
                                       s.add(Job("c", job_fn(1), deps=("b",))),
                                       s.add(Job("d", job_fn(1)))])
        self.assertEqual({n: r.state for n, r in summ.results.items()}, {"a": F, "b": K, "c": K, "d": S})
        self.assertEqual((summ.failed, summ.skipped, summ.succeeded), (1, 2, 1))
        self.assertIn("RuntimeError", summ.results["a"].error)

    def test_retries_until_success(self):
        log = []
        s, summ = run_sched(lambda s: s.add(Job("a", job_fn(1, fail_until=2, log=log), retries=3)))
        self.assertEqual(summ.results["a"].state, S)
        self.assertEqual(summ.results["a"].attempts, 3)
        self.assertEqual([a for _, a, _ in log], [1, 2, 3])
        self.assertEqual(summ.attempts, 3)

    def test_retries_exhausted(self):
        s, summ = run_sched(lambda s: s.add(Job("a", job_fn(0.5, fail_until=99), retries=2, backoff=0.1)))
        self.assertEqual(summ.results["a"].state, F)
        self.assertEqual(summ.results["a"].attempts, 3)
        self.assertEqual(len(s.events.of_kind("retry")), 2)

    def test_timeout(self):
        s, summ = run_sched(lambda s: [s.add(Job("slow", job_fn(10), timeout=2)),
                                       s.add(Job("after", job_fn(1), deps=("slow",)))])
        self.assertEqual(summ.results["slow"].state, T)
        self.assertEqual(summ.results["after"].state, K)
        self.assertAlmostEqual(summ.results["slow"].finished_at, 2.0)
        self.assertEqual(summ.timed_out, 1)

    def test_concurrency_limit(self):
        s, summ = run_sched(lambda s: [s.add(Job(f"j{i}", job_fn(1))) for i in range(5)], max_concurrency=2)
        self.assertTrue(summ.ok)
        self.assertAlmostEqual(summ.finished_at, 3.0)
        starts = sorted(e.time for e in s.events.of_kind("start"))
        self.assertEqual(starts, [0, 0, 1, 1, 2])

    def test_rate_limit_spacing(self):
        s, summ = run_sched(lambda s: [s.add(Job(f"j{i}", job_fn(0), tags=("api",))) for i in range(4)],
                            max_concurrency=10, rate_limits={"api": RateLimit(rate=2, burst=2)})
        starts = sorted(e.time for e in s.events.of_kind("start"))
        self.assertEqual(starts, [0, 0, 0.5, 1.0])

    def test_validation(self):
        async def noop(ctx):
            return None
        for build, exc in [
            (lambda s: s.add(Job("a", noop, deps=("missing",))), ValueError),
            (lambda s: s.add(Job("a", noop, deps=("a",))), ValueError),
            (lambda s: [s.add(Job("a", noop, deps=("b",))), s.add(Job("b", noop, deps=("a",)))], ValueError),
        ]:
            with self.assertRaises(exc):
                run_sched(build)
        s = Scheduler()
        s.add(Job("a", noop))
        with self.assertRaises(ValueError):
            s.add(Job("a", noop))
        with self.assertRaises(KeyError):
            s.cancel("nope")


class CancelTests(unittest.TestCase):
    def test_cancel_before_run(self):
        log = []

        def build(s):
            s.add(Job("a", job_fn(1, log=log)))
            s.add(Job("b", job_fn(1, log=log)))
            self.assertTrue(s.cancel("a"))

        s, summ = run_sched(build)
        self.assertEqual(summ.results["a"].state, C)
        self.assertEqual(summ.results["b"].state, S)
        self.assertEqual([n for n, _, _ in log], ["b"])
        self.assertFalse(s.cancel("a"))

    def test_cancel_waiting_job(self):
        log = []

        async def main():
            s = Scheduler()
            s.add(Job("a", job_fn(5, log=log)))
            s.add(Job("b", job_fn(1, log=log), deps=("a",)))

            async def later():
                await asyncio.sleep(1)
                return s.cancel("b")

            t = asyncio.ensure_future(later())
            summ = await s.run()
            return summ, await t

        summ, returned = run(main())
        self.assertTrue(returned)
        self.assertEqual(summ.results["b"].state, C)
        self.assertAlmostEqual(summ.results["b"].finished_at, 1.0)
        self.assertEqual([n for n, _, _ in log], ["a"])


class EventAndSummaryTests(unittest.TestCase):
    def test_one_terminal_event_per_job(self):
        s, summ = run_sched(lambda s: [s.add(Job("a", job_fn(1, fail_until=1), retries=1)),
                                       s.add(Job("b", job_fn(1), deps=("a",)))])
        for name in ("a", "b"):
            kinds = [e.kind for e in s.events.terminal(name)]
            self.assertEqual(kinds, ["succeeded"])
        self.assertEqual([e.kind for e in s.events.for_job("a")], ["start", "error", "retry", "start", "succeeded"])

    def test_summary_text(self):
        s, summ = run_sched(lambda s: [s.add(Job("a", job_fn(1))), s.add(Job("b", job_fn(1, fail_until=1)))])
        text = str(summ)
        self.assertIn("2 jobs: succeeded 1, failed 1; 2 attempts", text)
        self.assertEqual(summ.counts(), {"succeeded": 1, "failed": 1, "timed_out": 0, "cancelled": 0,
                                         "skipped": 0})


class ClockAndBucketTests(unittest.TestCase):
    def test_virtual_time_is_instant(self):
        async def main():
            await asyncio.sleep(3600)
            return now()
        self.assertEqual(run(main()), 3600.0)

    def test_deadlock_is_reported(self):
        async def main():
            await asyncio.Event().wait()
        with self.assertRaises(Deadlock):
            run(main())

    def test_token_bucket(self):
        b = TokenBucket(rate=2, burst=3)
        self.assertEqual(b.tokens(0.0), 3)
        for _ in range(3):
            self.assertEqual(b.wait_time(0.0), 0.0)
            b.take(0.0)
        self.assertAlmostEqual(b.wait_time(0.0), 0.5)
        self.assertAlmostEqual(b.tokens(1.0), 2.0)
        self.assertLessEqual(b.tokens(100.0), 3)


if __name__ == "__main__":
    unittest.main()
