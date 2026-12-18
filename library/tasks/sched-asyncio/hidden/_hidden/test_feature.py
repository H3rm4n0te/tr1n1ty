"""Hidden tests for the max_failures circuit breaker."""
import asyncio
import unittest

from jobrun import Job, JobState, Scheduler

from .common import EPS, Rec, run

S, F, T, C, K = (JobState.SUCCEEDED, JobState.FAILED, JobState.TIMED_OUT, JobState.CANCELLED,
                 JobState.SKIPPED)


def states(summ):
    return {n: r.state for n, r in summ.results.items()}


class Feature(unittest.TestCase):
    def test_f1_open_cancels_jobs_not_started(self):
        rec = Rec()

        async def main():
            s = Scheduler(max_concurrency=3, max_failures=2)
            s.add(Job("f1", rec.fn("f1", [(1, "raise")])))
            s.add(Job("f2", rec.fn("f2", [(1, "raise")])))
            s.add(Job("w", rec.fn("w", [(5, "ok")])))
            s.add(Job("g1", rec.fn("g1", [(1, "ok")]), deps=("w",)))
            s.add(Job("g2", rec.fn("g2", [(1, "ok")]), deps=("w",)))
            s.add(Job("g3", rec.fn("g3", [(1, "ok")])))      # waits for a slot, never starts
            summ = await s.run()
            return s, summ

        s, summ = run(main())
        self.assertEqual(states(summ), {"f1": F, "f2": F, "w": S, "g1": C, "g2": C, "g3": C})
        self.assertTrue(summ.circuit_open)
        for n in ("g1", "g2", "g3"):
            self.assertNotIn(n, rec.calls)
            self.assertAlmostEqual(summ.results[n].finished_at, 1.0)
            self.assertEqual([e.kind for e in s.events.terminal(n)], ["cancelled"])
        opens = s.events.of_kind("circuit_open")
        self.assertEqual(len(opens), 1)
        self.assertAlmostEqual(opens[0].time, 1.0)
        self.assertAlmostEqual(summ.results["w"].finished_at, 5.0)
        self.assertEqual((summ.succeeded, summ.failed, summ.cancelled, summ.total), (1, 2, 3, 6))

    def test_f2_running_attempts_finish_but_do_not_retry(self):
        rec = Rec()

        async def main():
            s = Scheduler(max_concurrency=4, max_failures=1)
            s.add(Job("a", rec.fn("a", [(1, "raise")])))
            s.add(Job("b", rec.fn("b", [(2, "raise"), (0, "ok")]), retries=3, backoff=0.1))
            s.add(Job("c", rec.fn("c", [(3, "ok")])))
            s.add(Job("t", rec.fn("t", [(9, "ok")]), timeout=2.5, retries=2))
            return await s.run()

        summ = run(main())
        self.assertEqual(states(summ), {"a": F, "b": F, "c": S, "t": T})
        self.assertEqual([summ.results[n].attempts for n in "abct"], [1, 1, 1, 1])
        self.assertAlmostEqual(summ.results["b"].finished_at, 2.0)
        self.assertTrue(summ.circuit_open)

    def test_f3_jobs_waiting_to_retry_end_with_last_outcome(self):
        rec = Rec()

        async def main():
            s = Scheduler(max_concurrency=4, max_failures=1)
            s.add(Job("a", rec.fn("a", [(3, "raise")])))
            s.add(Job("b", rec.fn("b", [(5, "ok")]), timeout=1, retries=2, backoff=5))
            s.add(Job("e", rec.fn("e", [(0.5, "raise")]), retries=2, backoff=4))
            s.add(Job("d", rec.fn("d", [(1, "ok")]), deps=("b",)))
            s.add(Job("d2", rec.fn("d2", [(1, "ok")]), deps=("e",)))
            return s, await s.run()

        s, summ = run(main())
        self.assertEqual(states(summ), {"a": F, "b": T, "e": F, "d": C, "d2": C})
        for n in ("b", "e"):
            self.assertEqual(summ.results[n].attempts, 1)
            self.assertAlmostEqual(summ.results[n].finished_at, 3.0)
            self.assertEqual(len(rec.calls[n]), 1)
        self.assertEqual((summ.failed, summ.timed_out, summ.cancelled), (2, 1, 2))
        self.assertAlmostEqual(summ.finished_at, 3.0)

    def test_f4_trigger_dependents_skipped_and_skips_do_not_count(self):
        rec = Rec()

        async def main1():
            s = Scheduler(max_concurrency=4, max_failures=1)
            s.add(Job("a", rec.fn("a", [(1, "raise")])))
            s.add(Job("x", rec.fn("x", [(1, "ok")]), deps=("a",)))
            s.add(Job("x2", rec.fn("x2", [(1, "ok")]), deps=("x",)))
            s.add(Job("w", rec.fn("w", [(4, "ok")])))
            s.add(Job("y", rec.fn("y", [(1, "ok")]), deps=("w",)))
            return await s.run()

        summ = run(main1())
        self.assertEqual(states(summ), {"a": F, "x": K, "x2": K, "w": S, "y": C})
        self.assertTrue(summ.circuit_open)

        async def main2():
            s = Scheduler(max_concurrency=4, max_failures=2)
            s.add(Job("a", rec.fn("a2", [(1, "raise")])))
            for n in ("x", "x2", "x3"):
                s.add(Job(n, rec.fn(n + "_", [(1, "ok")]), deps=("a",)))
            s.add(Job("w", rec.fn("w2", [(4, "ok")])))
            s.add(Job("y", rec.fn("y2", [(1, "ok")]), deps=("w",)))
            return s, await s.run()

        s, summ = run(main2())
        self.assertEqual(states(summ), {"a": F, "x": K, "x2": K, "x3": K, "w": S, "y": S})
        self.assertFalse(summ.circuit_open)
        self.assertEqual(s.events.of_kind("circuit_open"), [])

    def test_f5_timeouts_count_and_validation(self):
        rec = Rec()
        with self.assertRaises(ValueError):
            Scheduler(max_failures=0)

        async def main():
            s = Scheduler(max_concurrency=1, max_failures=1)
            s.add(Job("t", rec.fn("t", [(5, "ok")]), timeout=1))
            s.add(Job("n", rec.fn("n", [(1, "ok")])))
            return await s.run()

        summ = run(main())
        self.assertEqual(states(summ), {"t": T, "n": C})
        self.assertTrue(summ.circuit_open)

        async def main_off():
            s = Scheduler(max_concurrency=2)
            for i in range(5):
                s.add(Job(f"f{i}", rec.fn(f"off{i}", [(1, "raise")])))
            s.add(Job("ok", rec.fn("okk", [(1, "ok")])))
            return await s.run()

        summ = run(main_off())
        self.assertEqual(summ.failed, 5)
        self.assertEqual(summ.succeeded, 1)
        self.assertFalse(summ.circuit_open)


if __name__ == "__main__":
    unittest.main()
