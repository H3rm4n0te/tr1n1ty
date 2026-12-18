import unittest

from inventory.errors import InventoryError
from inventory.service import Inventory


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.inv = Inventory()
        self.inv.add("SKU-1", "Bolt", 10, 15)

    def test_add_and_get(self):
        self.assertEqual(self.inv.get("SKU-1").qty, 10)

    def test_duplicate(self):
        with self.assertRaises(InventoryError):
            self.inv.add("SKU-1", "Bolt", 1, 1)

    def test_adjust_negative_stock(self):
        with self.assertRaises(InventoryError):
            self.inv.adjust("SKU-1", -11)

    def test_value(self):
        self.assertEqual(self.inv.total_value_cents(), 150)
