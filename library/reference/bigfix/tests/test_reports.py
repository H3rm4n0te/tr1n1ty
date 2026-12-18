import shutil
import tempfile
import unittest
from datetime import date

from hallbook import reports
from hallbook.app import App
from hallbook.timeutil import parse_local as L


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.app = App(self.dir, now=L("2026-03-01 09:00"))
        self.app.room_service.add("HALL-A", "Main hall", 200, "80.00", cleanup_minutes=30)
        self.app.room_service.add("STUDIO", "Studio", 20, "25.00")
        self.ada = self.app.customer_service.add("Ada", "ada@example.com").id
        self.bob = self.app.customer_service.add("Bob", "bob@example.com").id

    def book(self, room, cust, start, end):
        return self.app.booking_service.create(room, cust, L(start), L(end))

    def test_revenue_by_day(self):
        self.book("HALL-A", self.ada, "2026-03-03 09:00", "2026-03-03 11:00")    # 160.00
        self.book("STUDIO", self.bob, "2026-03-03 13:00", "2026-03-03 15:00")    # 50.00
        self.book("HALL-A", self.bob, "2026-03-05 10:00", "2026-03-05 11:00")    # 80.00
        b = self.book("HALL-A", self.ada, "2026-03-04 10:00", "2026-03-04 12:00")  # cancelled, half refund
        self.app.set_now(L("2026-03-02 12:00"))
        self.app.cancellation_service.cancel(b.id)
        rows = reports.revenue_by_day(self.app.bookings.all(), date(2026, 3, 2), date(2026, 3, 5))
        self.assertEqual([(r["day"].day, r["bookings"], r["cancelled"], r["revenue_cents"]) for r in rows],
                         [(2, 0, 0, 0), (3, 2, 0, 21000), (4, 0, 1, 8000), (5, 1, 0, 8000)])

    def test_revenue_render(self):
        self.book("HALL-A", self.ada, "2026-03-03 09:00", "2026-03-03 11:00")
        text = reports.render_revenue(reports.revenue_by_day(self.app.bookings.all(), date(2026, 3, 3),
                                                             date(2026, 3, 3)))
        self.assertEqual(text.splitlines()[1].split(), ["2026-03-03", "1", "0", "160.00"])
        self.assertEqual(text.splitlines()[-1].split(), ["TOTAL", "160.00"])

    def test_utilization(self):
        self.book("HALL-A", self.ada, "2026-03-03 09:00", "2026-03-03 15:00")       # 360 min
        self.book("STUDIO", self.bob, "2026-03-03 23:00", "2026-03-04 01:00")       # 60 min inside 3rd
        rows = reports.utilization(self.app.rooms.all(), self.app.bookings.all(), date(2026, 3, 3), date(2026, 3, 3))
        self.assertEqual([(r["room_id"], r["booked_minutes"], r["utilization_bp"]) for r in rows],
                         [("HALL-A", 360, 2500), ("STUDIO", 60, 417)])

    def test_top_customers(self):
        self.book("HALL-A", self.ada, "2026-03-03 09:00", "2026-03-03 10:00")
        self.book("HALL-A", self.bob, "2026-03-04 09:00", "2026-03-04 10:00")
        carol = self.app.customer_service.add("Carol", "carol@example.com").id
        self.book("STUDIO", carol, "2026-03-04 09:00", "2026-03-04 10:00")
        rows = reports.top_customers(self.app.customers.all(), self.app.bookings.all(), limit=2)
        self.assertEqual([r["customer_id"] for r in rows], [self.ada, self.bob])


if __name__ == "__main__":
    unittest.main()
