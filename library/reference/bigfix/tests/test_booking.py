import shutil
import tempfile
import unittest
from datetime import date

from hallbook.app import App
from hallbook.errors import NotFoundError, PolicyError
from hallbook.timeutil import parse_local as L


class BookingTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.app = App(self.dir, now=L("2026-03-01 09:00"))
        self.app.room_service.add("HALL-A", "Main hall", 200, "80.00", cleanup_minutes=30)
        self.cust = self.app.customer_service.add("Ada", "ada@example.com").id

    def test_create_stores_booking(self):
        b = self.app.booking_service.create("HALL-A", self.cust, L("2026-03-03 10:00"), L("2026-03-03 12:00"),
                                            attendees=50, notes=" Wedding ")
        self.assertEqual(b.id, "B0001")
        stored = App(self.dir).bookings.get("B0001")
        self.assertEqual((stored.price_cents, stored.attendees, stored.notes, stored.status),
                         (16000, 50, "Wedding", "confirmed"))
        self.assertEqual(stored.created_at, L("2026-03-01 09:00"))

    def test_capacity(self):
        with self.assertRaises(PolicyError):
            self.app.booking_service.create("HALL-A", self.cust, L("2026-03-03 10:00"), L("2026-03-03 12:00"),
                                            attendees=201)

    def test_past_rejected(self):
        with self.assertRaises(PolicyError):
            self.app.booking_service.create("HALL-A", self.cust, L("2026-03-01 09:00"), L("2026-03-01 10:00"))

    def test_unknown_room_and_customer(self):
        with self.assertRaises(NotFoundError):
            self.app.booking_service.create("NOPE", self.cust, L("2026-03-03 10:00"), L("2026-03-03 12:00"))
        with self.assertRaises(NotFoundError):
            self.app.booking_service.create("HALL-A", "C0099", L("2026-03-03 10:00"), L("2026-03-03 12:00"))

    def test_inactive_room(self):
        self.app.room_service.deactivate("HALL-A")
        with self.assertRaises(PolicyError):
            self.app.booking_service.create("HALL-A", self.cust, L("2026-03-03 10:00"), L("2026-03-03 12:00"))

    def test_promo_use_counted_once(self):
        self.app.promo_service.add("ONCE", "20", date(2026, 3, 1), date(2026, 3, 31), max_uses=1)
        b = self.app.booking_service.create("HALL-A", self.cust, L("2026-03-03 10:00"), L("2026-03-03 12:00"),
                                            promo_code="once")
        self.assertEqual(b.price_cents, 12800)
        self.app.booking_service.reschedule(b.id, L("2026-03-04 10:00"), L("2026-03-04 11:00"))
        self.assertEqual(self.app.bookings.get(b.id).price_cents, 6400)
        self.assertEqual(self.app.promos.get("ONCE").uses, 1)
        with self.assertRaises(PolicyError):
            self.app.booking_service.create("HALL-A", self.cust, L("2026-03-05 10:00"), L("2026-03-05 12:00"),
                                            promo_code="ONCE")

    def test_audit_log(self):
        self.app.booking_service.create("HALL-A", self.cust, L("2026-03-03 10:00"), L("2026-03-03 12:00"))
        entries = self.app.audit.entries(action="booking.create")
        self.assertEqual([(e["id"], e["price"]) for e in entries], [("B0001", 16000)])

    def test_duplicate_customer_email(self):
        from hallbook.errors import ConflictError
        with self.assertRaises(ConflictError):
            self.app.customer_service.add("Other", "ADA@example.com")


if __name__ == "__main__":
    unittest.main()
