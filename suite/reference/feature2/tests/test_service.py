import unittest
from datetime import date

from tracker.errors import TrackerError
from tracker.service import Tracker


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.t = Tracker()
        self.t.add("First", priority=1, tags=["bug"], created=date(2026, 1, 1))
        self.t.add("Second", assignee="bob", created=date(2026, 1, 2), due=date(2026, 2, 1))

    def test_ids_increase(self):
        self.assertEqual([i.id for i in self.t.all()], [1, 2])
        self.assertEqual(self.t.add("Third", created=date(2026, 1, 3)).id, 3)

    def test_defaults(self):
        i = self.t.get(2)
        self.assertEqual((i.status, i.priority, i.tags, i.due), ("open", 3, [], date(2026, 2, 1)))

    def test_validation(self):
        with self.assertRaises(TrackerError):
            self.t.add("  ")
        with self.assertRaises(TrackerError):
            self.t.add("x", priority=6)
        with self.assertRaises(TrackerError):
            self.t.add("x", tags=["Bad Tag"])
        with self.assertRaises(TrackerError):
            self.t.set_status(1, "closed")

    def test_tag_untag(self):
        self.t.tag(2, "ui")
        self.t.tag(2, "ui")
        self.assertEqual(self.t.get(2).tags, ["ui"])
        self.t.untag(2, "ui")
        self.assertEqual(self.t.get(2).tags, [])
        with self.assertRaises(TrackerError):
            self.t.untag(2, "ui")

    def test_filter(self):
        self.t.set_status(1, "done")
        self.assertEqual([i.id for i in self.t.filter(status="open")], [2])
        self.assertEqual([i.id for i in self.t.filter(tag="bug")], [1])

    def test_missing_issue(self):
        with self.assertRaises(TrackerError):
            self.t.get(99)
