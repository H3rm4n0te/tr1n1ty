import json
import unittest

from tests.helpers import CliCase


class CliTests(CliCase):
    def test_list(self):
        rc, out, _ = self.cli("list")
        lines = out.splitlines()
        self.assertEqual(rc, 0)
        self.assertEqual(lines[0], "  ID  Status       Pri  Due         Assignee  Tags            Title")
        self.assertEqual(lines[1], "   1  open           1  2026-11-15  alice     bug,ui          Login page crashes on submit")
        self.assertEqual(len(lines), 10)

    def test_list_filters(self):
        rc, out, _ = self.cli("list", "--status", "done")
        self.assertEqual([l.split()[0] for l in out.splitlines()[1:]], ["3", "8"])
        rc, out, _ = self.cli("list", "--tag", "nothing")
        self.assertEqual(out, "no issues\n")

    def test_add_and_show(self):
        rc, out, _ = self.cli("add", "New thing", "--priority", "2", "--tag", "ui", "--created", "2026-12-01")
        self.assertEqual((rc, out), (0, "added #10\n"))
        rc, out, _ = self.cli("show", "10")
        self.assertIn("priority: 2", out)
        self.assertEqual(json.load(open(self.db))["next_id"], 11)

    def test_status_and_report(self):
        self.assertEqual(self.cli("status", "1", "done")[1], "#1 is now done\n")
        rc, out, _ = self.cli("report", "summary")
        self.assertEqual(out.splitlines(), ["open: 4", "in_progress: 2", "done: 3", "total: 9"])

    def test_overdue(self):
        rc, out, _ = self.cli("report", "overdue", "--today", "2026-11-25")
        self.assertEqual([l.split()[0] for l in out.splitlines()[1:]], ["1", "9"])

    def test_errors_exit_1(self):
        rc, out, err = self.cli("status", "42", "done")
        self.assertEqual((rc, out, err), (1, "", "error: no issue #42\n"))
        rc, out, err = self.cli("add", "x", "--due", "tomorrow")
        self.assertEqual(rc, 1)
        self.assertTrue(err.startswith("error: invalid date"))


if __name__ == "__main__":
    unittest.main()
