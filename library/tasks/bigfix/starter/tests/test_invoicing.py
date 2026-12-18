import shutil
import tempfile
import unittest
from datetime import date

from hallbook import invoicing
from hallbook.app import App
from hallbook.timeutil import parse_local as L


class InvoiceTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.app = App(self.dir, now=L("2026-03-01 09:00"))
        self.app.room_service.add("HALL-A", "Main hall", 200, "80.00", cleanup_minutes=30)
        self.app.room_service.add("STUDIO", "Studio", 20, "25.50")
        self.ada = self.app.customer_service.add("Ada", "ada@example.com").id

    def book(self, room, start, end):
        return self.app.booking_service.create(room, self.ada, L(start), L(end))

    def test_invoice_lines_and_tax(self):
        self.book("STUDIO", "2026-03-04 10:00", "2026-03-04 11:00")    # 25.50
        self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")    # 160.00
        inv = invoicing.build_invoice(self.app, self.ada, date(2026, 3, 1), date(2026, 3, 31))
        self.assertEqual([l.booking_id for l in inv.lines], ["B0002", "B0001"])
        self.assertEqual((inv.subtotal_cents, inv.tax_cents, inv.total_cents), (18550, 1530, 20080))

    def test_cancellation_fee_line(self):
        b = self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")
        self.app.cancellation_service.cancel(b.id)                     # 49 h notice -> 50 %
        b2 = self.book("STUDIO", "2026-03-10 10:00", "2026-03-10 11:00")
        self.app.cancellation_service.cancel(b2.id)                    # full refund -> no line
        inv = invoicing.build_invoice(self.app, self.ada, date(2026, 3, 1), date(2026, 3, 31))
        self.assertEqual([(l.booking_id, l.amount_cents) for l in inv.lines], [("B0001", 8000)])
        self.assertTrue(inv.lines[0].description.startswith("Cancellation fee"))

    def test_range_is_inclusive_local_days(self):
        self.book("STUDIO", "2026-03-03 10:00", "2026-03-03 11:00")
        self.book("STUDIO", "2026-03-04 10:00", "2026-03-04 11:00")
        inv = invoicing.build_invoice(self.app, self.ada, date(2026, 3, 3), date(2026, 3, 3))
        self.assertEqual([l.booking_id for l in inv.lines], ["B0001"])

    def test_render_and_dict(self):
        self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")
        inv = invoicing.build_invoice(self.app, self.ada, date(2026, 3, 1), date(2026, 3, 31))
        self.assertIn("Total", invoicing.render_invoice(inv))
        self.assertEqual(inv.to_dict()["total"], "173.20")


if __name__ == "__main__":
    unittest.main()
