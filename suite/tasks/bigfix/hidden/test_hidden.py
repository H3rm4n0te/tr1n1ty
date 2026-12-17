"""Hidden grading tests for the bigfix task (dropped into tests/ at grade time)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta

from hallbook import reports, search
from hallbook.app import App
from hallbook.errors import ConflictError, ValidationError
from hallbook.models import Booking
from hallbook.timeutil import format_local_time, parse_local as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = "2026-03-01 09:00"


def half_up(num, den):
    return (2 * num + den) // (2 * den)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.app = App(self.dir, now=L(NOW))
        self.app.room_service.add("HALL-A", "Main hall", 200, "80.00", cleanup_minutes=30)
        self.app.room_service.add("STUDIO", "Studio", 20, "25.50")
        self.ada = self.app.customer_service.add("Ada", "ada@example.com").id
        self.bob = self.app.customer_service.add("Bob", "bob@example.com", "gold").id
        self.cy = self.app.customer_service.add("Cy", "cy@example.com", "silver").id

    def book(self, room, cust, start, end):
        return self.app.booking_service.create(room, cust, L(start), L(end))

    def cli(self, *args):
        cmd = [sys.executable, "-m", "hallbook.cli", "--data", self.dir, "--now", NOW, *args]
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60)

    def batch(self, lines):
        path = os.path.join(self.dir, "batch.txt")
        with open(path, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        return self.cli("batch", path)


def rows_of(app, first, last):
    return [(r["day"], r["bookings"], r["cancelled"], r["revenue_cents"])
            for r in reports.revenue_by_day(app.bookings.all(), first, last)]


# --- bug 1: revenue report must group by local day -------------------------------------------
class HiddenRevenue(Base):
    def test_rev_evening_booking_local_day(self):
        self.book("HALL-A", self.ada, "2026-03-03 20:00", "2026-03-03 22:00")
        self.assertEqual(rows_of(self.app, date(2026, 3, 3), date(2026, 3, 3)),
                         [(date(2026, 3, 3), 1, 0, 16000)])

    def test_rev_general_boundaries(self):
        self.book("HALL-A", self.ada, "2026-03-10 18:45", "2026-03-10 19:15")   # 40.00, UTC same day
        self.book("STUDIO", self.ada, "2026-03-10 19:00", "2026-03-10 20:00")   # 25.50, UTC next day
        self.book("HALL-A", self.ada, "2026-03-10 23:30", "2026-03-11 00:30")   # 80.00, crosses midnight
        self.book("STUDIO", self.ada, "2026-03-11 00:15", "2026-03-11 01:15")   # 25.50 on the 11th
        b = self.book("STUDIO", self.ada, "2026-03-11 21:00", "2026-03-11 23:00")  # 51.00, cancelled 50 %
        self.app.set_now(L("2026-03-10 12:00"))
        self.app.cancellation_service.cancel(b.id)
        self.app.set_now(L(NOW))
        self.book("STUDIO", self.ada, "2026-03-12 22:00", "2026-03-12 23:00")   # outside range below
        self.assertEqual(rows_of(self.app, date(2026, 3, 10), date(2026, 3, 11)),
                         [(date(2026, 3, 10), 3, 0, 4000 + 2550 + 8000),
                          (date(2026, 3, 11), 1, 1, 2550 + 2550)])
        self.assertEqual(rows_of(self.app, date(2026, 3, 9), date(2026, 3, 10)),
                         [(date(2026, 3, 9), 0, 0, 0), (date(2026, 3, 10), 3, 0, 14550)])
        self.assertEqual(rows_of(self.app, date(2026, 3, 12), date(2026, 3, 12)),
                         [(date(2026, 3, 12), 1, 0, 2550)])

    def test_rev_cli_csv(self):
        self.book("HALL-A", self.ada, "2026-03-05 21:00", "2026-03-05 23:00")
        r = self.cli("report", "revenue", "--from", "2026-03-05", "--to", "2026-03-05", "--csv")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines(), ["day,bookings,cancelled,revenue", "2026-03-05,1,0,160.00"])


# --- bug 2: cancelling must free the slot in the same process ----------------------------------
class HiddenCancelFreesSlot(Base):
    def test_cancel_then_rebook_same_app(self):
        b = self.book("HALL-A", self.ada, "2026-03-12 10:00", "2026-03-12 12:00")
        self.app.cancellation_service.cancel(b.id)
        again = self.book("HALL-A", self.bob, "2026-03-12 10:00", "2026-03-12 12:00")
        self.assertEqual(again.status, "confirmed")

    def test_cancel_frees_slot_general(self):
        keep = self.book("HALL-A", self.ada, "2026-03-12 08:00", "2026-03-12 09:00")
        b = self.book("HALL-A", self.ada, "2026-03-12 10:00", "2026-03-12 12:00")
        self.app.cancellation_service.cancel(b.id)
        idx = self.app.availability
        self.assertEqual(idx.conflicts("HALL-A", L("2026-03-12 11:00"), L("2026-03-12 12:15")), [])
        slots = [(format_local_time(s), format_local_time(e)) for s, e in idx.free_slots("HALL-A", date(2026, 3, 12))]
        self.assertEqual(slots, [("00:00", "08:00"), ("09:30", "00:00")])
        self.book("HALL-A", self.bob, "2026-03-12 09:30", "2026-03-12 12:30")   # overlaps old cleanup too
        with self.assertRaises(ConflictError):                                   # still-confirmed booking blocks
            self.book("HALL-A", self.cy, "2026-03-12 07:30", "2026-03-12 08:30")
        self.assertEqual(self.app.bookings.get(keep.id).status, "confirmed")
        # a multi-day booking cancelled 50 % also frees every day it covered
        long = self.book("STUDIO", self.ada, "2026-03-03 10:00", "2026-03-04 10:00")
        self.app.cancellation_service.cancel(long.id)
        self.book("STUDIO", self.bob, "2026-03-03 23:00", "2026-03-04 01:00")

    def test_cancel_batch_cli(self):
        r = self.batch(['book HALL-A C0001 "2026-03-12 10:00" "2026-03-12 12:00"',
                        "cancel B0001",
                        'book HALL-A C0002 "2026-03-12 10:00" "2026-03-12 12:00"'])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Booked B0002", r.stdout)


# --- bug 3: pagination must show partial last pages ---------------------------------------------
def make(n):
    t = L("2026-04-01 10:00")
    return [Booking(f"B{i + 1:04d}", "STUDIO", "C0001", t + timedelta(hours=i), t + timedelta(hours=i, minutes=30),
                    1, 1000, created_at=L(NOW)) for i in range(n)]


class HiddenPagination(Base):
    def test_page_partial_last(self):
        items = make(25)
        p2 = search.paginate(items, 2, 10)
        p3 = search.paginate(items, 3, 10)
        self.assertEqual((p2.total_pages, p2.has_next), (3, True))
        self.assertEqual([b.id for b in p3.items], [f"B{i:04d}" for i in range(21, 26)])
        self.assertEqual((p3.total_pages, p3.has_next, p3.first_number, p3.last_number), (3, False, 21, 25))

    def test_page_general(self):
        for total in range(0, 36):
            items = make(total)
            for size in (1, 3, 7, 10, 12):
                expected_pages = max(1, -(-total // size))
                seen = []
                for page in range(1, expected_pages + 1):
                    p = search.paginate(items, page, size)
                    self.assertEqual(p.total_pages, expected_pages, (total, size))
                    self.assertEqual(p.has_next, page < expected_pages, (total, size, page))
                    seen += [b.id for b in p.items]
                self.assertEqual(seen, [b.id for b in items], (total, size))
                with self.assertRaises(ValidationError):
                    search.paginate(items, expected_pages + 1, size)

    def test_page_cli(self):
        lines = [f'book STUDIO C0001 "2026-04-{d:02d} 10:00" "2026-04-{d:02d} 11:00"' for d in range(1, 26)]
        self.assertEqual(self.batch(lines).returncode, 0)
        r = self.cli("list", "--page", "3")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout.strip().splitlines()
        self.assertEqual(out[-1], "Page 3 of 3 (25 bookings)")
        self.assertEqual([l.split()[0] for l in out[:-1]], [f"B{i:04d}" for i in range(21, 26)])


# --- bug 4: multi-day bookings must be billed for every minute ---------------------------------
class HiddenMultiDayPrice(Base):
    def quote(self, room, cust, start, end):
        return self.app.booking_service.quote(room, cust, L(start), L(end))

    def test_price_26_hours(self):
        q = self.quote("HALL-A", self.ada, "2026-03-10 10:00", "2026-03-11 12:00")
        self.assertEqual((q.minutes, q.base_cents, q.total_cents), (1560, 208000, 208000))

    def test_price_general_multiday(self):
        q = self.quote("STUDIO", self.bob, "2026-03-10 10:00", "2026-03-12 10:30")   # gold, 2910 min
        base = half_up(2550 * 2910, 60)
        self.assertEqual((q.minutes, q.base_cents, q.total_cents), (2910, base, base - half_up(base * 1000, 10000)))
        q = self.quote("HALL-A", self.cy, "2026-03-14 08:00", "2026-03-16 08:00")    # Saturday, silver, 48 h
        base = 8000 * 48
        sur = half_up(base * 1500, 10000)
        self.assertEqual((q.minutes, q.surcharge_cents, q.total_cents),
                         (2880, sur, base + sur - half_up((base + sur) * 500, 10000)))
        for start, end, minutes in (("2026-03-17 00:00", "2026-03-20 00:00", 4320),
                                    ("2026-03-21 09:00", "2026-03-22 09:00", 1440),
                                    ("2026-03-23 09:00", "2026-03-24 10:15", 1515)):
            q = self.quote("STUDIO", self.ada, start, end)
            self.assertEqual((q.minutes, q.base_cents), (minutes, half_up(2550 * minutes, 60)), start)
        b = self.book("STUDIO", self.ada, "2026-03-25 10:00", "2026-03-26 11:00")
        self.assertEqual(self.app.bookings.get(b.id).price_cents, half_up(2550 * 1500, 60))

    def test_price_reschedule_and_invoice(self):
        from hallbook import invoicing
        b = self.book("HALL-A", self.ada, "2026-03-10 10:00", "2026-03-10 12:00")
        moved = self.app.booking_service.reschedule(b.id, L("2026-03-10 10:00"), L("2026-03-11 10:00"))
        self.assertEqual(moved.price_cents, 8000 * 24)
        inv = invoicing.build_invoice(self.app, self.ada, date(2026, 3, 1), date(2026, 3, 31))
        self.assertEqual((inv.subtotal_cents, inv.tax_cents), (192000, 15840))


# --- unchanged behaviour ---------------------------------------------------------------------
class HiddenNoRegression(Base):
    def test_other_behaviour_unchanged(self):
        # prices of normal bookings
        q = self.app.booking_service.quote("STUDIO", self.ada, L("2026-03-03 10:00"), L("2026-03-03 11:45"))
        self.assertEqual(q.total_cents, 4463)
        q = self.app.booking_service.quote("HALL-A", self.ada, L("2026-03-03 22:00"), L("2026-03-04 02:00"))
        self.assertEqual(q.total_cents, 32000)
        q = self.app.booking_service.quote("HALL-A", self.cy, L("2026-03-07 10:00"), L("2026-03-07 12:00"))
        self.assertEqual(q.total_cents, 17480)
        # conflicts still enforced, cleanup respected
        self.book("HALL-A", self.ada, "2026-03-05 10:00", "2026-03-05 12:00")
        with self.assertRaises(ConflictError):
            self.book("HALL-A", self.bob, "2026-03-05 12:15", "2026-03-05 13:00")
        # refunds and credit
        b = self.book("STUDIO", self.ada, "2026-03-03 10:00", "2026-03-03 12:00")
        self.assertEqual(self.app.cancellation_service.cancel(b.id).refund_cents, 2550)
        self.assertEqual(self.app.customers.get(self.ada).credit_cents, 2550)
        # daytime revenue and day rows
        rows = rows_of(self.app, date(2026, 3, 3), date(2026, 3, 5))
        self.assertEqual(rows, [(date(2026, 3, 3), 0, 1, 2550), (date(2026, 3, 4), 0, 0, 0),
                                (date(2026, 3, 5), 1, 0, 16000)])
        # pagination of exact multiples and short lists
        p = search.paginate(make(20), 2, 10)
        self.assertEqual((p.total_pages, len(p.items), p.has_next), (2, 10, False))
        self.assertEqual(search.paginate(make(4), 1, 10).total_pages, 1)
        self.assertEqual(search.paginate([], 1, 10).total_pages, 1)
        with self.assertRaises(ValidationError):
            search.paginate(make(20), 3, 10)
        with self.assertRaises(ValidationError):
            self.app.booking_service.quote("STUDIO", self.ada, L("2026-03-03 10:00"), L("2026-03-06 10:15"))


if __name__ == "__main__":
    unittest.main()
