import csv
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CliTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def cli(self, *args, now="2026-03-01 09:00"):
        cmd = [sys.executable, "-m", "hallbook.cli", "--data", self.dir, "--now", now, *args]
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)

    def setup_data(self):
        self.assertEqual(self.cli("room", "add", "HALL-A", "Main hall", "--capacity", "200", "--rate", "80.00",
                                  "--cleanup", "30").returncode, 0)
        self.assertEqual(self.cli("customer", "add", "Ada Lovelace", "ada@example.com").stdout.strip(),
                         "Added customer C0001")

    def test_book_and_list(self):
        self.setup_data()
        r = self.cli("book", "HALL-A", "C0001", "2026-03-03 10:00", "2026-03-03 12:00", "--attendees", "40")
        self.assertEqual(r.stdout.strip(), "Booked B0001: HALL-A 2026-03-03 10:00 to 2026-03-03 12:00, price 160.00")
        r = self.cli("list")
        self.assertEqual(r.stdout.splitlines()[-1], "Page 1 of 1 (1 bookings)")

    def test_exit_codes(self):
        self.setup_data()
        self.cli("book", "HALL-A", "C0001", "2026-03-03 10:00", "2026-03-03 12:00")
        self.assertEqual(self.cli("book", "HALL-A", "C0001", "2026-03-03 11:00", "2026-03-03 12:00").returncode, 4)
        self.assertEqual(self.cli("book", "HALL-A", "C0009", "2026-03-03 14:00", "2026-03-03 15:00").returncode, 3)
        self.assertEqual(self.cli("book", "HALL-A", "C0001", "2026-03-03 14:05", "2026-03-03 15:00").returncode, 2)
        self.assertEqual(self.cli("list", "--page", "2").returncode, 2)

    def test_quote(self):
        self.setup_data()
        r = self.cli("quote", "HALL-A", "C0001", "2026-03-07 10:00", "2026-03-07 12:00")
        self.assertEqual(r.stdout.splitlines()[-1].split(), ["Total", "184.00"])

    def test_cancel_and_revenue_report(self):
        self.setup_data()
        self.cli("book", "HALL-A", "C0001", "2026-03-05 10:00", "2026-03-05 12:00")
        r = self.cli("cancel", "B0001", now="2026-03-03 12:00")
        self.assertEqual(r.stdout.strip(), "Cancelled B0001, refund 80.00 (50.00%)")
        r = self.cli("report", "revenue", "--from", "2026-03-05", "--to", "2026-03-05")
        self.assertEqual(r.stdout.splitlines()[1].split(), ["2026-03-05", "0", "1", "80.00"])

    def test_batch_and_export(self):
        batch = os.path.join(self.dir, "cmds.txt")
        with open(batch, "w") as fh:
            fh.write("# setup\n"
                     "room add STUDIO Studio --capacity 20 --rate 25.00\n"
                     "customer add Bob bob@example.com --tier gold\n\n"
                     "book STUDIO C0001 '2026-03-03 10:00' '2026-03-03 12:00'\n")
        r = self.cli("batch", batch)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("price 45.00", r.stdout)
        out = os.path.join(self.dir, "b.csv")
        self.assertEqual(self.cli("export", out).returncode, 0)
        with open(out) as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual((rows[0]["start_local"], rows[0]["minutes"], rows[0]["price"]),
                         ("2026-03-03 10:00", "120", "45.00"))

    def test_batch_reports_failing_line(self):
        batch = os.path.join(self.dir, "cmds.txt")
        with open(batch, "w") as fh:
            fh.write("room add STUDIO Studio --capacity 20 --rate 25.00\nbook STUDIO C0042 '2026-03-03 10:00' "
                     "'2026-03-03 12:00'\n")
        r = self.cli("batch", batch)
        self.assertEqual(r.returncode, 3)
        self.assertIn("line 2", r.stderr)


if __name__ == "__main__":
    unittest.main()
