from app.errors import NotFound, StockError, ValidationError
from app.services import InventoryService, OrderService

from .helpers import DbTestCase


class ProductTests(DbTestCase):
    def setUp(self):
        super().setUp()
        self.inv = InventoryService(self.conn)

    def test_add_and_list(self):
        self.inv.add_product("B-1", "Bolt", 25, 100)
        self.inv.add_product("A-1", "Anchor", 1200, 4)
        products = self.inv.list_products()
        self.assertEqual([p.sku for p in products], ["A-1", "B-1"])
        self.assertEqual(products[1].stock, 100)

    def test_duplicate_sku(self):
        self.inv.add_product("B-1", "Bolt", 25, 1)
        with self.assertRaises(ValidationError):
            self.inv.add_product("B-1", "Other bolt", 30, 1)

    def test_change_price(self):
        self.inv.add_product("B-1", "Bolt", 25, 1)
        old, new = self.inv.change_price("B-1", 30)
        self.assertEqual((old, new), (25, 30))
        self.assertEqual(self.inv.list_products()[0].price, 30)

    def test_adjust_stock(self):
        self.inv.add_product("B-1", "Bolt", 25, 5)
        self.assertEqual(self.inv.adjust_stock("B-1", -2), (5, 3))
        with self.assertRaises(StockError):
            self.inv.adjust_stock("B-1", -4)
        self.assertEqual(self.inv.list_products()[0].stock, 3)

    def test_delete_unused_product(self):
        self.inv.add_product("B-1", "Bolt", 25, 5)
        self.inv.delete_product("B-1")
        self.assertEqual(self.inv.list_products(), [])

    def test_delete_product_with_orders_is_soft(self):
        self.inv.add_product("B-1", "Bolt", 25, 5)
        OrderService(self.conn).create_order([("B-1", 1)])
        self.inv.delete_product("B-1")
        self.assertEqual(self.inv.list_products(), [])
        with self.assertRaises(NotFound):
            OrderService(self.conn).create_order([("B-1", 1)])
        with self.assertRaises(ValidationError):
            self.inv.add_product("B-1", "Bolt again", 25, 5)
        row = self.conn.execute("SELECT deleted_at FROM products WHERE sku = 'B-1'").fetchone()
        self.assertEqual(row[0], "2026-01-15 09:30:00")

    def test_low_stock(self):
        self.inv.add_product("B-1", "Bolt", 25, 5)
        self.inv.add_product("N-1", "Nut", 10, 2)
        self.inv.add_product("W-1", "Washer", 5, 0)
        self.assertEqual([p.sku for p in self.inv.low_stock(5)], ["W-1", "N-1"])
