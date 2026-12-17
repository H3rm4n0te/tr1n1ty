import unittest
from datetime import date, datetime, timedelta, timezone

from hallbook import timeutil
from hallbook.errors import ValidationError

UTC = timezone.utc


class Conversions(unittest.TestCase):
    def test_parse_local_is_utc_minus_5(self):
        self.assertEqual(timeutil.parse_local("2026-03-03 10:00"), datetime(2026, 3, 3, 15, 0, tzinfo=UTC))
        self.assertEqual(timeutil.parse_local("2026-03-03T10:00"), datetime(2026, 3, 3, 15, 0, tzinfo=UTC))

    def test_round_trip_storage_format(self):
        dt = datetime(2026, 3, 4, 1, 0, tzinfo=UTC)
        self.assertEqual(timeutil.format_utc(dt), "2026-03-04T01:00:00Z")
        self.assertEqual(timeutil.parse_utc("2026-03-04T01:00:00Z"), dt)

    def test_format_local(self):
        self.assertEqual(timeutil.format_local(datetime(2026, 3, 4, 1, 0, tzinfo=UTC)), "2026-03-03 20:00")

    def test_bad_input(self):
        for bad in ("2026-03-03", "tomorrow", ""):
            with self.assertRaises(ValidationError):
                timeutil.parse_local(bad)
        with self.assertRaises(ValidationError):
            timeutil.parse_utc("2026-03-04T01:00:00")

    def test_naive_rejected(self):
        with self.assertRaises(ValueError):
            timeutil.ensure_utc(datetime(2026, 1, 1))


class Days(unittest.TestCase):
    def test_local_date(self):
        self.assertEqual(timeutil.local_date(datetime(2026, 3, 4, 1, 0, tzinfo=UTC)), date(2026, 3, 3))
        self.assertEqual(timeutil.local_date(datetime(2026, 3, 4, 5, 0, tzinfo=UTC)), date(2026, 3, 4))

    def test_local_day_bounds(self):
        start, end = timeutil.local_day_bounds(date(2026, 3, 3))
        self.assertEqual(start, datetime(2026, 3, 3, 5, 0, tzinfo=UTC))
        self.assertEqual(end - start, timedelta(days=1))

    def test_local_range_inclusive(self):
        start, end = timeutil.local_range(date(2026, 3, 1), date(2026, 3, 3))
        self.assertEqual(start, datetime(2026, 3, 1, 5, 0, tzinfo=UTC))
        self.assertEqual(end, datetime(2026, 3, 4, 5, 0, tzinfo=UTC))
        with self.assertRaises(ValidationError):
            timeutil.local_range(date(2026, 3, 3), date(2026, 3, 1))

    def test_iter_days(self):
        self.assertEqual(list(timeutil.iter_days(date(2026, 2, 27), date(2026, 3, 2))),
                         [date(2026, 2, 27), date(2026, 2, 28), date(2026, 3, 1), date(2026, 3, 2)])
        self.assertEqual(timeutil.day_count(date(2026, 3, 1), date(2026, 3, 1)), 1)

    def test_weekend_is_local(self):
        # Saturday 7 March 2026, 22:00 local = Sunday 03:00 UTC; Friday 6 March 21:00 local = Sat 02:00 UTC
        self.assertTrue(timeutil.is_weekend(timeutil.parse_local("2026-03-07 22:00")))
        self.assertFalse(timeutil.is_weekend(timeutil.parse_local("2026-03-06 21:00")))


class Durations(unittest.TestCase):
    def test_minutes_between(self):
        a = timeutil.parse_local("2026-03-03 10:00")
        self.assertEqual(timeutil.minutes_between(a, a + timedelta(hours=2, minutes=15)), 135)
        self.assertEqual(timeutil.minutes_between(a, a + timedelta(days=2, minutes=30)), 2910)
        with self.assertRaises(ValueError):
            timeutil.minutes_between(a, a + timedelta(seconds=30))

    def test_overlap(self):
        a = timeutil.parse_local("2026-03-03 10:00")
        h = timedelta(hours=1)
        self.assertEqual(timeutil.overlap_minutes(a, a + 2 * h, a + h, a + 3 * h), 60)
        self.assertEqual(timeutil.overlap_minutes(a, a + h, a + h, a + 2 * h), 0)
        self.assertFalse(timeutil.intervals_overlap(a, a + h, a + h, a + 2 * h))
        self.assertTrue(timeutil.intervals_overlap(a, a + 2 * h, a + h, a + 3 * h))

    def test_whole_minutes_until(self):
        a = timeutil.parse_local("2026-03-03 10:00")
        self.assertEqual(timeutil.whole_minutes_until(a, a + timedelta(minutes=5, seconds=59)), 5)


if __name__ == "__main__":
    unittest.main()
