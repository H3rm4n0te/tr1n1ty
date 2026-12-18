from app.errors import AppError, StockError, ValidationError
from app.services import InventoryService, OrderService

from .helpers import DbTestCase


class ProductTests(DbTestCase):
    def setUp(self):
        super().setUp()
        self.inv = InventoryService(self.conn)

    def test_add_and_list(self):
        self.inv.add_product("B-1", "Bolt", 0.25, 100)
        self.inv.add_product("A-1", "Anchor", 12.0, 4)
        products = self.inv.list_products()
        self.assertEqual([p.sku for p in products], ["A-1", "B-1"])
        self.assertEqual(products[1].stock, 100)

    def test_duplicate_sku(self):
        self.inv.add_product("B-1", "Bolt", 0.25, 1)
        with self.assertRaises(ValidationError):
            self.inv.add_product("B-1", "Other bolt", 0.3, 1)

    def test_change_price(self):
        self.inv.add_product("B-1", "Bolt", 0.25, 1)
        old, new = self.inv.change_price("B-1", 0.3)
        self.assertEqual((old, new), (0.25, 0.3))
        self.assertEqual(self.inv.list_products()[0].price, 0.3)

    def test_adjust_stock(self):
        self.inv.add_product("B-1", "Bolt", 0.25, 5)
        self.assertEqual(self.inv.adjust_stock("B-1", -2), (5, 3))
        with self.assertRaises(StockError):
            self.inv.adjust_stock("B-1", -4)
        self.assertEqual(self.inv.list_products()[0].stock, 3)

    def test_delete_unused_product(self):
        self.inv.add_product("B-1", "Bolt", 0.25, 5)
        self.inv.delete_product("B-1")
        self.assertEqual(self.inv.list_products(), [])

    def test_delete_product_with_orders_refused(self):
        self.inv.add_product("B-1", "Bolt", 0.25, 5)
        OrderService(self.conn).create_order([("B-1", 1)])
        with self.assertRaises(AppError):
            self.inv.delete_product("B-1")

    def test_low_stock(self):
        self.inv.add_product("B-1", "Bolt", 0.25, 5)
        self.inv.add_product("N-1", "Nut", 0.1, 2)
        self.inv.add_product("W-1", "Washer", 0.05, 0)
        self.assertEqual([p.sku for p in self.inv.low_stock(5)], ["W-1", "N-1"])
