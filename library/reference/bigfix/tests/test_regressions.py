"""Regression tests for the four reported issues."""
import shutil
import tempfile
import unittest
from datetime import date, timedelta

from hallbook import reports, search
from hallbook.app import App
from hallbook.models import Booking
from hallbook.timeutil import parse_local as L


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.app = App(self.dir, now=L("2026-03-01 09:00"))
        self.app.room_service.add("HALL-A", "Main hall", 200, "80.00", cleanup_minutes=30)
        self.cust = self.app.customer_service.add("Ada", "ada@example.com").id


class RevenueLocalDay(Base):
    """reports.revenue_by_day grouped by the UTC date instead of the local day."""

    def test_evening_booking_counts_on_its_local_day(self):
        self.app.booking_service.create("HALL-A", self.cust, L("2026-03-03 20:00"), L("2026-03-03 22:00"))
        rows = reports.revenue_by_day(self.app.bookings.all(), date(2026, 3, 3), date(2026, 3, 3))
        self.assertEqual([(r["day"], r["bookings"], r["revenue_cents"]) for r in rows],
                         [(date(2026, 3, 3), 1, 16000)])


class CancelFreesSlot(Base):
    """cancellation did not refresh the availability index."""

    def test_rebook_after_cancel_in_same_app(self):
        b = self.app.booking_service.create("HALL-A", self.cust, L("2026-03-12 10:00"), L("2026-03-12 12:00"))
        self.app.cancellation_service.cancel(b.id)
        self.assertEqual(self.app.availability.conflicts("HALL-A", L("2026-03-12 10:00"), L("2026-03-12 12:00")), [])
        self.app.booking_service.create("HALL-A", self.cust, L("2026-03-12 10:00"), L("2026-03-12 12:00"))


class PartialLastPage(unittest.TestCase):
    """search.paginate floored total_pages, so a partial last page was unreachable."""

    def test_25_items_make_3_pages(self):
        t = L("2026-04-01 10:00")
        items = [Booking(f"B{i:04d}", "R", "C0001", t + timedelta(hours=i), t + timedelta(hours=i, minutes=30), 1, 1)
                 for i in range(1, 26)]
        last = search.paginate(items, 3, 10)
        self.assertEqual((last.total_pages, len(last.items), last.items[0].id), (3, 5, "B0021"))
        self.assertTrue(search.paginate(items, 2, 10).has_next)


class MultiDayPrice(Base):
    """pricing used timedelta.seconds, dropping the whole days of multi-day bookings."""

    def test_26_hour_booking(self):
        q = self.app.booking_service.quote("HALL-A", self.cust, L("2026-03-10 10:00"), L("2026-03-11 12:00"))
        self.assertEqual((q.minutes, q.total_cents), (1560, 208000))

    def test_exactly_24_hours(self):
        q = self.app.booking_service.quote("HALL-A", self.cust, L("2026-03-10 10:00"), L("2026-03-11 10:00"))
        self.assertEqual(q.total_cents, 192000)


if __name__ == "__main__":
    unittest.main()
