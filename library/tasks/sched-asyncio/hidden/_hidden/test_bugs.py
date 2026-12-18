"""Hidden regression tests: one per problem reported in TASK.md."""
import asyncio
import unittest

from jobrun import Job, JobState, RateLimit, Scheduler
from jobrun.clock import pending_tasks

from .common import EPS, Rec, cancel_at, run

S, F, T, C, K = (JobState.SUCCEEDED, JobState.FAILED, JobState.TIMED_OUT, JobState.CANCELLED,
                 JobState.SKIPPED)


def close(a, b):
    return len(a) == len(b) and all(abs(x - y) < EPS for x, y in zip(a, b))


class Bugs(unittest.TestCase):
    def test_p1_no_deadlock_when_job_with_waiting_dependents_retries(self):
        rec = Rec()

        async def main():
            s = Scheduler(max_concurrency=2)
            s.add(Job("a", rec.fn("a", [(1, "raise"), (1, "ok")]), retries=1, backoff=1))
            for n in ("b", "c", "d"):
                s.add(Job(n, rec.fn(n, [(1, "ok")]), deps=("a",)))
            return await s.run()

        summ = run(main())
        self.assertEqual({n: r.state for n, r in summ.results.items()}, {n: S for n in "abcd"})
        self.assertEqual(summ.results["a"].attempts, 2)
        a_end = rec.calls["a"][1]["end"]
        self.assertTrue(all(rec.starts(n)[0] >= a_end - EPS for n in "bcd"))
        self.assertLessEqual(rec.max_live, 2)

    def test_p2_retries_respect_rate_limit(self):
        rec = Rec()

        async def main():
            s = Scheduler(max_concurrency=4, rate_limits={"api": RateLimit(rate=1, burst=1)})
            s.add(Job("x", rec.fn("x", [(0, "raise")]), tags=("api",), retries=2, backoff=0.125))
            return await s.run()

        summ = run(main())
        self.assertEqual(summ.results["x"].state, F)
        self.assertEqual(summ.results["x"].attempts, 3)
        self.assertTrue(close(rec.starts("x"), [0, 1, 2]), rec.starts("x"))

    def test_p2b_retry_waits_for_token_after_other_jobs(self):
        rec = Rec()

        async def main():
            s = Scheduler(max_concurrency=4, rate_limits={"api": RateLimit(rate=2, burst=2)})
            s.add(Job("x", rec.fn("x", [(0, "raise"), (0, "ok")]), tags=("api",), retries=1, backoff=0))
            s.add(Job("y", rec.fn("y", [(1, "ok")]), tags=("api",)))
            return await s.run()

        summ = run(main())
        self.assertEqual(summ.results["x"].state, S)
        # burst 2 is used by x#1 and y at t=0; x#2 must wait for the next token at t=0.5
        self.assertTrue(close(rec.starts("x"), [0, 0.5]), rec.starts("x"))

    def test_p3_bucket_never_holds_more_than_burst_after_idle(self):
        rec = Rec()

        async def main():
            s = Scheduler(max_concurrency=10, rate_limits={"db": RateLimit(rate=1, burst=2)})
            s.add(Job("w", rec.fn("w", [(10, "ok")])))
            s.add(Job("q0", rec.fn("q0", [(0, "ok")]), tags=("db",)))
            for i in range(1, 5):
                s.add(Job(f"q{i}", rec.fn(f"q{i}", [(0, "ok")]), tags=("db",), deps=("w",)))
            return await s.run()

        summ = run(main())
        self.assertTrue(summ.ok)
        starts = sorted(rec.starts(f"q{i}")[0] for i in range(1, 5))
        self.assertTrue(close(starts, [10, 10, 11, 12]), starts)

    def test_p4_cancel_running_job(self):
        rec = Rec()
        out = []

        async def main():
            s = Scheduler(max_concurrency=2)
            s.add(Job("a", rec.fn("a", [(5, "ok")]), retries=2, backoff=0.5))
            s.add(Job("z", rec.fn("z", [(0.5, "ok")])))
            canceller = asyncio.ensure_future(cancel_at(s, 1.0, "a", out))
            summ = await s.run()
            await canceller
            return summ

        summ = run(main())
        self.assertEqual(out, [("a", 1.0, True)])
        r = summ.results["a"]
        self.assertEqual(r.state, C)
        self.assertEqual(r.attempts, 1)
        self.assertEqual(len(rec.calls["a"]), 1)
        self.assertEqual(rec.calls["a"][0]["outcome"], "cancelled")
        self.assertAlmostEqual(r.finished_at, 1.0)
        self.assertEqual((summ.cancelled, summ.failed, summ.succeeded), (1, 0, 1))

    def test_p5_timeout_waits_for_function_cleanup(self):
        rec = Rec()
        leftovers = []

        async def main():
            s = Scheduler(max_concurrency=1)
            s.add(Job("t", rec.fn("t", [(5, "ok")], cleanup=2), timeout=1))
            s.add(Job("u", rec.fn("u", [(1, "ok")])))
            s.add(Job("r", rec.fn("r", [(5, "ok")], cleanup=1.5), timeout=0.5, retries=1, backoff=0.25))
            summ = await s.run()
            leftovers.extend(pending_tasks())
            leftovers.append(rec.live)
            return summ

        summ = run(main())
        self.assertEqual(leftovers, [0], "tasks or job functions still running after run() returned")
        self.assertEqual(rec.max_live, 1, "more job functions active at once than max_concurrency")
        self.assertEqual(rec.overlap, [])
        self.assertEqual(summ.results["t"].state, T)
        self.assertEqual(summ.results["r"].state, T)
        self.assertEqual(summ.results["u"].state, S)
        r = rec.calls["r"]
        self.assertGreaterEqual(r[1]["start"], r[0]["end"] + 0.25 - EPS)

    def test_p6_backoff_schedule(self):
        rec = Rec()

        async def main():
            s = Scheduler(max_concurrency=4)
            s.add(Job("x", rec.fn("x", [(0, "raise")]), retries=3, backoff=1, max_backoff=3))
            s.add(Job("y", rec.fn("y", [(0, "raise"), (0, "raise"), (0, "ok")]), retries=2, backoff=0.5))
            return await s.run()

        summ = run(main())
        self.assertTrue(close(rec.starts("x"), [0, 1, 3, 6]), rec.starts("x"))
        self.assertTrue(close(rec.starts("y"), [0, 0.5, 1.5]), rec.starts("y"))
        self.assertEqual((summ.results["x"].state, summ.results["y"].state), (F, S))

    def test_p7_final_state_and_counts_follow_last_attempt(self):
        rec = Rec()

        async def main():
            s = Scheduler(max_concurrency=4)
            s.add(Job("j", rec.fn("j", [(5, "ok"), (0, "raise")]), timeout=1, retries=1, backoff=1))
            s.add(Job("k", rec.fn("k", [(0, "raise"), (5, "ok")]), timeout=1, retries=1, backoff=1))
            s.add(Job("l", rec.fn("l", [(5, "ok"), (0.5, "ok")]), timeout=1, retries=1, backoff=1))
            s.add(Job("m", rec.fn("m", [(5, "ok"), (5, "ok"), (0, "raise")]), timeout=1, retries=2,
                      backoff=0.5))
            return await s.run()

        summ = run(main())
        got = {n: summ.results[n].state for n in "jklm"}
        self.assertEqual(got, {"j": F, "k": T, "l": S, "m": F})
        self.assertEqual((summ.succeeded, summ.failed, summ.timed_out), (1, 2, 1))
        self.assertEqual(summ.attempts, 9)

    def test_p8_dependents_of_cancelled_job_are_cancelled(self):
        rec = Rec()
        out = []

        async def main():
            s = Scheduler(max_concurrency=4)
            s.add(Job("w", rec.fn("w", [(5, "ok")])))
            s.add(Job("a", rec.fn("a", [(1, "ok")]), deps=("w",)))
            s.add(Job("b", rec.fn("b", [(1, "ok")]), deps=("a",)))
            s.add(Job("c", rec.fn("c", [(1, "ok")]), deps=("b", "w")))
            s.add(Job("d", rec.fn("d", [(1, "ok")]), deps=("w",)))
            s.add(Job("p", rec.fn("p", [(1, "ok")])))
            s.add(Job("q", rec.fn("q", [(1, "ok")]), deps=("p",)))
            s.cancel("p")
            canceller = asyncio.ensure_future(cancel_at(s, 1.0, "a", out))
            summ = await s.run()
            await canceller
            return s, summ

        s, summ = run(main())
        got = {n: r.state for n, r in summ.results.items()}
        self.assertEqual(got, {"w": S, "a": C, "b": C, "c": C, "d": S, "p": C, "q": C})
        for n in "bcq":
            self.assertEqual([e.kind for e in s.events.terminal(n)], ["cancelled"])
        self.assertAlmostEqual(summ.results["c"].finished_at, 1.0)
        self.assertEqual(summ.cancelled, 5)
        self.assertNotIn("a", rec.calls)


if __name__ == "__main__":
    unittest.main()
