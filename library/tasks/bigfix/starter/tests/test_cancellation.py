import shutil
import tempfile
import unittest

from hallbook.app import App
from hallbook.cancellation import refund_bp
from hallbook.errors import PolicyError
from hallbook.timeutil import parse_local as L


class RefundPolicy(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(refund_bp(72 * 60), 10000)
        self.assertEqual(refund_bp(72 * 60 - 1), 5000)
        self.assertEqual(refund_bp(24 * 60), 5000)
        self.assertEqual(refund_bp(24 * 60 - 1), 0)
        self.assertEqual(refund_bp(0), 0)


class CancelTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.app = App(self.dir, now=L("2026-03-01 09:00"))
        self.app.room_service.add("HALL-A", "Main hall", 200, "80.00", cleanup_minutes=30)
        self.cust = self.app.customer_service.add("Ada", "ada@example.com").id

    def book(self, start, end):
        return self.app.booking_service.create("HALL-A", self.cust, L(start), L(end))

    def test_full_refund_goes_to_credit(self):
        b = self.book("2026-03-05 10:00", "2026-03-05 12:00")
        done = self.app.cancellation_service.cancel(b.id, reason="weather")
        self.assertEqual((done.status, done.refund_cents), ("cancelled", 16000))
        self.assertEqual(done.cancelled_at, L("2026-03-01 09:00"))
        self.assertIn("cancelled: weather", done.notes)
        self.assertEqual(self.app.customers.get(self.cust).credit_cents, 16000)

    def test_half_refund(self):
        b = self.book("2026-03-03 10:00", "2026-03-03 11:30")
        self.assertEqual(self.app.cancellation_service.cancel(b.id).refund_cents, 6000)

    def test_no_refund(self):
        b = self.book("2026-03-02 08:00", "2026-03-02 10:00")
        self.assertEqual(self.app.cancellation_service.cancel(b.id).refund_cents, 0)
        self.assertEqual(self.app.customers.get(self.cust).credit_cents, 0)

    def test_preview(self):
        b = self.book("2026-03-04 09:00", "2026-03-04 10:00")
        self.assertEqual(self.app.cancellation_service.preview(b.id), (72 * 60, 10000, 8000))

    def test_cannot_cancel_twice_or_after_start(self):
        b = self.book("2026-03-05 10:00", "2026-03-05 12:00")
        self.app.cancellation_service.cancel(b.id)
        with self.assertRaises(PolicyError):
            self.app.cancellation_service.cancel(b.id)
        b2 = self.book("2026-03-06 10:00", "2026-03-06 12:00")
        self.app.set_now(L("2026-03-06 10:00"))
        with self.assertRaises(PolicyError):
            self.app.cancellation_service.cancel(b2.id)

    def test_cancellation_persisted(self):
        b = self.book("2026-03-05 10:00", "2026-03-05 12:00")
        self.app.cancellation_service.cancel(b.id)
        stored = App(self.dir).bookings.get(b.id)
        self.assertEqual((stored.status, stored.refund_cents, stored.retained_cents), ("cancelled", 16000, 0))


if __name__ == "__main__":
    unittest.main()
