import shutil
import tempfile
import unittest
from datetime import date

from hallbook.app import App
from hallbook.errors import ConflictError
from hallbook.timeutil import format_local_time, parse_local as L


class AvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.app = App(self.dir, now=L("2026-03-01 09:00"))
        self.app.room_service.add("HALL-A", "Main hall", 200, "80.00", cleanup_minutes=30)
        self.app.room_service.add("STUDIO", "Studio", 20, "25.00")
        self.cust = self.app.customer_service.add("Ada", "ada@example.com").id

    def book(self, room, start, end):
        return self.app.booking_service.create(room, self.cust, L(start), L(end))

    def test_overlap_rejected(self):
        self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")
        with self.assertRaises(ConflictError):
            self.book("HALL-A", "2026-03-03 11:00", "2026-03-03 13:00")

    def test_cleanup_buffer(self):
        self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")
        with self.assertRaises(ConflictError):
            self.book("HALL-A", "2026-03-03 12:15", "2026-03-03 13:00")
        self.book("HALL-A", "2026-03-03 12:30", "2026-03-03 13:00")

    def test_new_booking_needs_its_own_cleanup(self):
        self.book("HALL-A", "2026-03-03 12:00", "2026-03-03 14:00")
        with self.assertRaises(ConflictError):
            self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 11:45")
        self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 11:30")

    def test_back_to_back_without_cleanup(self):
        self.book("STUDIO", "2026-03-03 10:00", "2026-03-03 12:00")
        self.book("STUDIO", "2026-03-03 12:00", "2026-03-03 13:00")
        self.book("STUDIO", "2026-03-03 09:00", "2026-03-03 10:00")

    def test_rooms_are_independent(self):
        self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")
        self.book("STUDIO", "2026-03-03 10:00", "2026-03-03 12:00")

    def test_index_survives_restart(self):
        self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")
        app2 = App(self.dir, now=L("2026-03-01 09:00"))
        self.assertEqual(app2.availability.conflicts("HALL-A", L("2026-03-03 11:00"), L("2026-03-03 11:30")),
                         ["B0001"])

    def test_free_slots(self):
        self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")
        self.book("HALL-A", "2026-03-03 14:00", "2026-03-03 16:00")
        slots = [(format_local_time(s), format_local_time(e))
                 for s, e in self.app.availability.free_slots("HALL-A", date(2026, 3, 3))]
        self.assertEqual(slots, [("00:00", "10:00"), ("12:30", "14:00"), ("16:30", "00:00")])

    def test_reschedule_frees_old_slot(self):
        b = self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")
        self.app.booking_service.reschedule(b.id, L("2026-03-03 14:00"), L("2026-03-03 16:00"))
        self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")
        with self.assertRaises(ConflictError):
            self.book("HALL-A", "2026-03-03 15:00", "2026-03-03 17:00")

    def test_reschedule_ignores_itself(self):
        b = self.book("HALL-A", "2026-03-03 10:00", "2026-03-03 12:00")
        moved = self.app.booking_service.reschedule(b.id, L("2026-03-03 11:00"), L("2026-03-03 13:00"))
        self.assertEqual(moved.start, L("2026-03-03 11:00"))


if __name__ == "__main__":
    unittest.main()
