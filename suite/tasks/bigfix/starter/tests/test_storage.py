import json
import os
import shutil
import tempfile
import unittest

from hallbook import timeutil
from hallbook.errors import NotFoundError, StorageError
from hallbook.models import Booking, Room
from hallbook.repository import BookingRepository, RoomRepository
from hallbook.storage import JsonStore


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.store = JsonStore(self.dir)

    def test_insert_generates_ids(self):
        self.assertEqual(self.store.insert("bookings", {"x": 1}), "B0001")
        self.assertEqual(self.store.insert("bookings", {"x": 2}), "B0002")
        self.assertEqual(self.store.insert("customers", {"x": 3}), "C0001")
        self.assertEqual([r["x"] for r in self.store.all("bookings")], [1, 2])

    def test_put_get_delete(self):
        self.store.put("rooms", "HALL-A", {"id": "HALL-A", "n": 1})
        self.assertEqual(self.store.get("rooms", "HALL-A")["n"], 1)
        self.assertTrue(self.store.delete("rooms", "HALL-A"))
        self.assertIsNone(self.store.get("rooms", "HALL-A"))
        self.assertFalse(self.store.delete("rooms", "HALL-A"))

    def test_file_format(self):
        self.store.put("rooms", "R1", {"id": "R1"})
        with open(os.path.join(self.dir, "rooms.json")) as fh:
            data = json.load(fh)
        self.assertEqual(data, {"next_id": 1, "records": {"R1": {"id": "R1"}}})

    def test_corrupt_file(self):
        with open(os.path.join(self.dir, "rooms.json"), "w") as fh:
            fh.write("{nope")
        with self.assertRaises(StorageError):
            self.store.all("rooms")

    def test_unknown_collection(self):
        with self.assertRaises(StorageError):
            self.store.all("invoices")


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.store = JsonStore(self.dir)

    def test_returns_copies(self):
        repo = RoomRepository(self.store)
        repo.save(Room("HALL-A", "Main", 100, 8000))
        r = repo.get("HALL-A")
        r.hourly_rate_cents = 1
        self.assertEqual(repo.get("HALL-A").hourly_rate_cents, 8000)

    def test_save_updates_cache_and_disk(self):
        repo = RoomRepository(self.store)
        r = Room("HALL-A", "Main", 100, 8000)
        repo.save(r)
        r.hourly_rate_cents = 9000
        repo.save(r)
        self.assertEqual(repo.get("HALL-A").hourly_rate_cents, 9000)
        self.assertEqual(RoomRepository(self.store).get("HALL-A").hourly_rate_cents, 9000)

    def test_not_found(self):
        with self.assertRaises(NotFoundError):
            RoomRepository(self.store).get("NOPE")

    def test_booking_round_trip(self):
        repo = BookingRepository(self.store)
        b = Booking(None, "HALL-A", "C0001", timeutil.parse_local("2026-03-03 10:00"),
                    timeutil.parse_local("2026-03-03 12:00"), 10, 16000, notes="x")
        repo.add(b)
        self.assertEqual(b.id, "B0001")
        again = BookingRepository(self.store).get("B0001")
        self.assertEqual(again, b)
        self.assertEqual(again.duration_minutes, 120)

    def test_starting_in(self):
        repo = BookingRepository(self.store)
        for h in (9, 11, 13):
            repo.add(Booking(None, "R", "C0001", timeutil.parse_local(f"2026-03-03 {h:02d}:00"),
                             timeutil.parse_local(f"2026-03-03 {h:02d}:30"), 1, 100))
        got = repo.starting_in(timeutil.parse_local("2026-03-03 11:00"), timeutil.parse_local("2026-03-03 13:00"))
        self.assertEqual([b.id for b in got], ["B0002"])


if __name__ == "__main__":
    unittest.main()
