import json
import unittest

from tracker import storage
from tracker.errors import QueryError
from tests.helpers import SAMPLE, CliCase


def ids(text):
    return [i.id for i in storage.load(SAMPLE).find(text)]


class QueryApiTests(unittest.TestCase):
    def test_comparisons(self):
        self.assertEqual(ids("status=open"), [1, 4, 5, 7, 9])
        self.assertEqual(ids("priority<=2"), [1, 4, 6, 8, 9])
        self.assertEqual(ids("title~LOGIN"), [1, 9])
        self.assertEqual(ids('assignee=""'), [3, 7])

    def test_precedence(self):
        self.assertEqual(ids("status=open or status=done and priority=1"), [1, 4, 5, 7, 8, 9])
        self.assertEqual(ids("(status=open or status=done) and priority=1"), [1, 8])
        self.assertEqual(ids("not status=open and priority=2"), [6])

    def test_due_none(self):
        self.assertEqual(ids("due=none"), [3, 5, 8])
        self.assertEqual(ids("due!=2026-12-01"), [1, 4, 7, 9])

    def test_sort_limit(self):
        self.assertEqual(ids("sort:-due limit:3"), [7, 2, 6])
        self.assertEqual(ids("tags has ui sort:priority"), [1, 9, 5])

    def test_errors(self):
        for text, msg in [("title~\"abc", "unterminated string at column 7"),
                          ("status=open )", "unexpected token ')' at column 13"),
                          ("size=1", "unknown field 'size' at column 1"),
                          ("priority=x", "invalid integer 'x' at column 10")]:
            with self.assertRaises(QueryError) as cm:
                ids(text)
            self.assertEqual(str(cm.exception), msg)


class QueryCliTests(CliCase):
    def test_find_and_error_exit(self):
        rc, out, _ = self.cli("find", "id=3")
        self.assertEqual((rc, len(out.splitlines())), (0, 2))
        self.assertEqual(self.cli("find", "id<"), (2, "", "error: unexpected end of query at column 4\n"))

    def test_saved_queries(self):
        self.assertEqual(self.cli("query", "save", "mine", "assignee=bob")[:2], (0, "saved query mine\n"))
        self.cli("add", "x", "--created", "2026-12-01")
        self.assertEqual(json.load(open(self.db))["queries"], {"mine": "assignee=bob"})
        rc, out, _ = self.cli("query", "run", "mine")
        self.assertEqual([l.split()[0] for l in out.splitlines()[1:]], ["2", "6"])
        self.assertEqual(self.cli("query", "run", "nope")[0], 1)


if __name__ == "__main__":
    unittest.main()
