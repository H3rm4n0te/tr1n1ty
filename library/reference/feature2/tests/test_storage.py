import json
import os
import shutil
import tempfile
import unittest
from datetime import date

from tracker import storage
from tracker.errors import TrackerError
from tests.helpers import SAMPLE


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "db.json")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_missing_file_is_empty(self):
        self.assertEqual(storage.load(self.db).all(), [])

    def test_round_trip(self):
        t = storage.load(SAMPLE)
        storage.save(t, self.db)
        t2 = storage.load(self.db)
        self.assertEqual(len(t2.all()), 9)
        self.assertEqual(t2.get(3).due, None)
        self.assertEqual(t2.get(1).due, date(2026, 11, 15))
        self.assertEqual(t2.next_id, 10)

    def test_bad_version(self):
        json.dump({"version": 7, "issues": []}, open(self.db, "w"))
        with self.assertRaises(TrackerError):
            storage.load(self.db)

    def test_bad_record(self):
        json.dump({"version": 1, "issues": [{"id": 1, "title": "x", "created": "2026-13-01"}]}, open(self.db, "w"))
        with self.assertRaises(TrackerError):
            storage.load(self.db)
