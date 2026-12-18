"""Hidden seeded stress test: random DAGs, invariants checked on every run.

Mode A: failures, retries, timeouts (with cleanup), no rate limits, no cancellations.
Mode B: like A plus rate-limited tags.
Mode C: like B plus cancel() calls at random times (and before run()).
"""
import asyncio
import random
import unittest

from jobrun import Job, JobState, RateLimit, Scheduler
from jobrun.clock import Deadlock, VirtualTimeExceeded, pending_tasks

from .common import EPS, Rec, now, run

SEEDS = 200
TERMINAL = {"succeeded", "failed", "timed_out", "cancelled", "skipped"}


def build(seed, mode):
    rng = random.Random(f"{mode}-{seed}")
    n = rng.randint(6, 28)
    conc = rng.randint(1, 5)
    limits = {}
    if mode == "B" or (mode == "C" and rng.random() < 0.6):
        for tag in ("a", "b"):
            if rng.random() < 0.85:
                limits[tag] = RateLimit(rate=rng.choice([0.5, 1, 2, 4]), burst=rng.randint(1, 3))
    specs = []
    for i in range(n):
        k = min(i, rng.choice([0, 0, 1, 1, 1, 2, 2, 3]))
        deps = tuple(f"j{d:02d}" for d in sorted(rng.sample(range(i), k)))
        tags = tuple(t for t in ("a", "b", "c") if limits and rng.random() < 0.45)
        retries = rng.choice([0, 0, 1, 1, 2, 3])
        plan = [(rng.choice([0, 0.25, 0.5, 1, 1.5, 2, 3]), "raise" if rng.random() < 0.3 else "ok")
                for _ in range(retries + 1)]
        specs.append(dict(name=f"j{i:02d}", deps=deps, tags=tags, retries=retries,
                          backoff=rng.choice([0, 0.25, 0.5, 1.0]),
                          max_backoff=rng.choice([None, None, 1.0]),
                          timeout=rng.choice([None, None, 0.875, 1.375, 2.125]),
                          plan=plan, cleanup=rng.choice([0, 0, 0.25, 0.75])))
    order = list(range(n))
    if rng.random() < 0.5:
        rng.shuffle(order)
    cancels, early = [], []
    if mode == "C":
        for _ in range(rng.randint(1, 5)):
            cancels.append((rng.randint(0, 40) * 0.25, f"j{rng.randrange(n):02d}"))
        if rng.random() < 0.3:
            early.append(f"j{rng.randrange(n):02d}")
    return conc, limits, [specs[i] for i in order], sorted(cancels), early


def check(seed, mode):
    conc, limits, specs, cancels, early = build(seed, mode)
    rec = Rec()
    by_name = {sp["name"]: sp for sp in specs}
    cancel_log = []   # (name, seq, returned)
    post = {}

    async def chaos(s):
        for t, name in cancels:
            await asyncio.sleep(max(0.0, t - now()))
            r = s.cancel(name)
            cancel_log.append((name, rec.tick(), r))

    async def main():
        s = Scheduler(max_concurrency=conc, rate_limits=limits)
        for sp in specs:
            s.add(Job(sp["name"], rec.fn(sp["name"], sp["plan"], sp["cleanup"]), deps=sp["deps"],
                      tags=sp["tags"], retries=sp["retries"], backoff=sp["backoff"],
                      max_backoff=sp["max_backoff"], timeout=sp["timeout"]))
        for name in early:
            cancel_log.append((name, rec.tick(), s.cancel(name)))
        ch = asyncio.ensure_future(chaos(s))
        summ = await s.run()
        ch.cancel()
        try:
            await ch
        except asyncio.CancelledError:
            pass
        post["pending"] = [t.get_name() for t in pending_tasks()]
        post["live"] = rec.live
        return s, summ

    try:
        s, summ = run(main(), max_time=100000)
    except (Deadlock, VirtualTimeExceeded) as e:
        return [f"{type(e).__name__}: {e}"]
    except Exception as e:   # noqa: BLE001
        return [f"run() raised {type(e).__name__}: {e}"]

    errs = []
    E = errs.append
    if post["pending"]:
        E(f"tasks still pending after run() returned: {post['pending'][:3]}")
    if post["live"]:
        E(f"{post['live']} job functions still running after run() returned")
    if rec.max_live > conc:
        E(f"{rec.max_live} functions active at once, max_concurrency={conc}")
    if rec.overlap:
        E(f"job function running twice at once: {rec.overlap[:2]}")
    # rate limits
    for tag, lim in limits.items():
        st = sorted(c["start"] for sp in specs if tag in sp["tags"] for c in rec.calls.get(sp["name"], []))
        bad = next(((i, j) for i in range(len(st)) for j in range(i + 1, len(st))
                    if j - i + 1 > lim.burst + lim.rate * (st[j] - st[i]) + EPS), None)
        if bad:
            E(f"rate limit {tag} {lim} exceeded: {bad[1] - bad[0] + 1} starts in [{st[bad[0]]}, {st[bad[1]]}]")
    # terminal states, events, summary
    res = summ.results
    if sorted(res) != sorted(by_name):
        return errs + ["summary.results does not list every job"]
    term_idx = {}
    for i, ev in enumerate(s.events):
        if ev.kind in TERMINAL and ev.job is not None:
            if ev.job in term_idx:
                E(f"{ev.job}: more than one terminal event")
            term_idx[ev.job] = (i, ev.kind)
    counts = {k: 0 for k in TERMINAL}
    for name, r in res.items():
        if not r.state.is_terminal:
            E(f"{name}: not terminal ({r.state.value})")
            continue
        counts[r.state.value] += 1
        if term_idx.get(name, (0, None))[1] != r.state.value:
            E(f"{name}: terminal event {term_idx.get(name)} does not match state {r.state.value}")
    if any(getattr(summ, k) != v for k, v in counts.items()) or summ.total != len(specs):
        E(f"summary counts {summ.counts()} total {summ.total} != states {counts}")
    total_attempts = sum(r.attempts for r in res.values())
    if summ.attempts != total_attempts:
        E(f"summary.attempts {summ.attempts} != sum of job attempts {total_attempts}")
    cancelled_ok = {}
    for name, seq, r in cancel_log:
        if r and name not in cancelled_ok:
            cancelled_ok[name] = seq
    for name, sp in by_name.items():
        r, calls = res[name], rec.calls.get(name, [])
        if not r.state.is_terminal:
            continue
        st = r.state
        # an attempt cancelled at the very instant it starts may end before the function body ran
        if not (r.attempts == len(calls) or (name in cancelled_ok and r.attempts == len(calls) + 1)):
            E(f"{name}: attempts {r.attempts} but fn called {len(calls)} times")
        if [c["attempt"] for c in calls] != list(range(1, len(calls) + 1)):
            E(f"{name}: ctx.attempt sequence {[c['attempt'] for c in calls]}")
        if len(calls) > sp["retries"] + 1:
            E(f"{name}: {len(calls)} calls with retries={sp['retries']}")
        for d in sp["deps"]:
            dcalls = rec.calls.get(d, [])
            if calls and (res[d].state is not JobState.SUCCEEDED or not dcalls
                          or dcalls[-1]["end_seq"] > calls[0]["start_seq"]):
                E(f"{name} started before dependency {d} succeeded")
        for k in range(len(calls) - 1):
            delay = sp["backoff"] * 2 ** k
            if sp["max_backoff"] is not None:
                delay = min(delay, sp["max_backoff"])
            if calls[k + 1]["start"] < calls[k]["end"] + delay - EPS:
                E(f"{name}: attempt {k + 2} started {calls[k + 1]['start']} < end {calls[k]['end']} + backoff {delay}")
        if name in cancelled_ok:
            if st is not JobState.CANCELLED:
                E(f"{name}: cancel() returned True but state is {st.value}")
            if any(c["start_seq"] > cancelled_ok[name] for c in calls):
                E(f"{name}: function started after cancel() returned True")
            continue
        if not calls:
            if st not in (JobState.CANCELLED, JobState.SKIPPED):
                E(f"{name}: never ran but state {st.value}")
                continue
            bad = [(term_idx[d][0], res[d].state) for d in sp["deps"]
                   if d in term_idx and res[d].state is not JobState.SUCCEEDED]
            if not bad:
                E(f"{name}: {st.value} without an unsuccessful dependency")
                continue
            idx, first = min(bad, key=lambda x: x[0])
            want = JobState.CANCELLED if first is JobState.CANCELLED else JobState.SKIPPED
            if st is not want or term_idx[name][0] < idx:
                E(f"{name}: {st.value}, but first unsuccessful dependency ended {first.value}")
            continue
        last = calls[-1]
        if st is JobState.SUCCEEDED:
            if last["outcome"] != "ok":
                E(f"{name}: succeeded but last call {last['outcome']}")
        elif st is JobState.FAILED:
            if last["outcome"] != "raise" or len(calls) != sp["retries"] + 1:
                E(f"{name}: failed but last call {last['outcome']}, {len(calls)} calls")
        elif st is JobState.TIMED_OUT:
            if (last["outcome"] != "cancelled" or sp["timeout"] is None
                    or last["cancel_at"] - last["start"] < sp["timeout"] - EPS
                    or len(calls) != sp["retries"] + 1):
                E(f"{name}: timed_out but last call {last['outcome']}")
        else:
            E(f"{name}: ran, was not cancelled by the test, but ended {st.value}")
        for c in calls[:-1]:
            if c["outcome"] == "ok":
                E(f"{name}: retried after a successful attempt")
            if c["outcome"] == "cancelled" and (sp["timeout"] is None
                                                or c["cancel_at"] - c["start"] < sp["timeout"] - EPS):
                E(f"{name}: attempt cancelled before its timeout")
    return errs


class Stress(unittest.TestCase):
    def _mode(self, mode):
        failures = []
        for seed in range(SEEDS):
            errs = check(seed, mode)
            if errs:
                failures.append(f"seed {seed}: " + "; ".join(errs[:3]))
        self.assertEqual(failures, [], f"{len(failures)}/{SEEDS} seeds failed:\n" + "\n".join(failures[:8]))

    def test_stress_a_failures_retries_timeouts(self):
        self._mode("A")

    def test_stress_b_rate_limits(self):
        self._mode("B")

    def test_stress_c_cancellation(self):
        self._mode("C")


if __name__ == "__main__":
    unittest.main()
