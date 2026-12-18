import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

from inventory import storage
from inventory.errors import InventoryError
from inventory.models import Item
from inventory.service import Inventory
from inventory.cli import main

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD = {"version": 1, "items": [
    {"sku": "SKU-1", "name": "Bolt M6", "qty": 120, "price_cents": 15},
    {"sku": "SKU-2", "name": "Nut M6", "qty": 8, "price_cents": 5},
    {"sku": "SKU-3", "name": "Washer", "qty": 300, "price_cents": 2},
    {"sku": "SKU-4", "name": "Drill bit 5mm", "qty": 4, "price_cents": 450}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "db.json")
        json.dump(OLD, open(self.db, "w"))

    def tearDown(self):
        shutil.rmtree(self.dir)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                rc = main(["--db", self.db, *args])
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue(), err.getvalue()


class HiddenModel(Base):
    def test_default_location(self):
        self.assertEqual(Item("SKU-1", "x", 1, 1).location, "UNASSIGNED")

    def test_old_file_loads(self):
        inv = storage.load(self.db)
        self.assertEqual([i.location for i in inv.all()], ["UNASSIGNED"] * 4)

    def test_save_writes_location(self):
        inv = storage.load(self.db)
        inv.move("SKU-2", "B-07")
        storage.save(inv, self.db)
        data = json.load(open(self.db))
        self.assertTrue(all("location" in d for d in data["items"]))
        self.assertEqual(storage.load(self.db).get("SKU-2").location, "B-07")

    def test_validation(self):
        inv = Inventory()
        for good in ("A-03", "Z-99", "UNASSIGNED"):
            inv.add(f"SKU-{len(inv.all()) + 1}", "x", 1, 1, location=good)
        for bad in ("a-03", "A3", "AB-03", "A-3", "A-003", "", "unassigned"):
            with self.assertRaises(InventoryError, msg=bad):
                inv.add("SKU-50", "x", 1, 1, location=bad)
            with self.assertRaises(InventoryError, msg=bad):
                inv.move("SKU-1", bad)

    def test_bad_location_in_file(self):
        d = json.loads(json.dumps(OLD)); d["items"][0]["location"] = "nowhere"
        json.dump(d, open(self.db, "w"))
        with self.assertRaises(InventoryError):
            storage.load(self.db)

    def test_items_at_order(self):
        inv = storage.load(self.db)
        inv.move("SKU-3", "A-01"); inv.move("SKU-1", "A-01")
        self.assertEqual([i.sku for i in inv.items_at("A-01")], ["SKU-1", "SKU-3"])
        self.assertEqual(inv.move("SKU-4", "C-02").location, "C-02")


class HiddenCli(Base):
    def test_add_with_location_and_list(self):
        self.assertEqual(self.cli("add", "SKU-9", "Hex key", "40", "1.25", "--location", "C-12")[0], 0)
        rc, out, _ = self.cli("list")
        lines = out.splitlines()
        self.assertEqual(lines[0].split()[-1], "Location")
        row = [l for l in lines if l.startswith("SKU-9")][0]
        self.assertEqual(row.split()[-1], "C-12")
        self.assertEqual([l for l in lines if l.startswith("SKU-1 ")][0].split()[-1], "UNASSIGNED")

    def test_move_and_filter(self):
        rc, out, _ = self.cli("move", "SKU-2", "A-03")
        self.assertEqual((rc, out.strip()), (0, "SKU-2 moved to A-03"))
        rc, out, _ = self.cli("list", "--location", "A-03")
        skus = [l.split()[0] for l in out.splitlines() if l.startswith("SKU-")]
        self.assertEqual(skus, ["SKU-2"])

    def test_bad_location_cli(self):
        rc, out, err = self.cli("move", "SKU-2", "here")
        self.assertEqual(rc, 1)
        self.assertIn("error", err)
        rc, _, err = self.cli("add", "SKU-9", "x", "1", "1", "--location", "zz")
        self.assertEqual(rc, 1)
        self.assertNotIn("Traceback", err)

    def test_value_by_location(self):
        self.cli("move", "SKU-1", "B-01")
        self.cli("move", "SKU-4", "A-02")
        rc, out, _ = self.cli("report", "value", "--by-location")
        self.assertEqual(rc, 0)
        self.assertEqual([l.split() for l in out.strip().splitlines()],
                         [["A-02", "18.00"], ["B-01", "18.00"], ["UNASSIGNED", "6.40"], ["TOTAL", "42.40"]])

    def test_existing_behaviour(self):
        self.assertEqual(self.cli("report", "value")[1].split(), ["TOTAL", "42.40"])
        rc, out, _ = self.cli("report", "low", "--threshold", "10")
        self.assertEqual([l.split()[0] for l in out.splitlines() if l.startswith("SKU-")], ["SKU-2", "SKU-4"])
        self.assertEqual(self.cli("adjust", "SKU-2", "5")[1].strip(), "SKU-2 now 13")


if __name__ == "__main__":
    unittest.main()
