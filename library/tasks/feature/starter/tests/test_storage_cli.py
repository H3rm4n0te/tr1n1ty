import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout

from inventory import storage
from inventory.cli import main

HERE = os.path.dirname(os.path.abspath(__file__))


class StorageCliTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "db.json")
        shutil.copy(os.path.join(HERE, "..", "data", "sample.json"), self.db)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--db", self.db, *args])
        return rc, buf.getvalue()

    def test_round_trip(self):
        inv = storage.load(self.db)
        storage.save(inv, self.db)
        self.assertEqual(len(storage.load(self.db).all()), 4)

    def test_cli_add_list(self):
        self.assertEqual(self.cli("add", "SKU-9", "Hex key", "40", "1.25")[0], 0)
        rc, out = self.cli("list")
        self.assertIn("Hex key", out)
        self.assertIn("1.25", out)

    def test_value_report(self):
        rc, out = self.cli("report", "value")
        self.assertEqual(out.split(), ["TOTAL", "42.40"])
