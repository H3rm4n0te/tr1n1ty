from app.errors import AppError, NotFound, StockError
from app.services import InventoryService, OrderService

from .helpers import DbTestCase


class OrderTests(DbTestCase):
    def setUp(self):
        super().setUp()
        inv = InventoryService(self.conn)
        inv.add_product("W-1", "Widget", 999, 10)
        inv.add_product("G-1", "Gadget", 2450, 2)
        self.svc = OrderService(self.conn)
        self.inv = inv

    def stock(self, sku):
        return {p.sku: p.stock for p in self.inv.list_products()}[sku]

    def test_create_takes_stock_and_price(self):
        order = self.svc.create_order([("W-1", 2), ("G-1", 1)], name="Ann", email="ann@example.test")
        self.assertEqual(order.status, "open")
        self.assertEqual(order.created_at, "2026-01-15 09:30:00")
        self.assertEqual(order.total, 4448)
        self.assertEqual(self.stock("W-1"), 8)
        self.assertEqual(self.stock("G-1"), 1)

    def test_same_sku_twice_is_merged(self):
        order = self.svc.create_order([("W-1", 1), ("W-1", 2)])
        self.assertEqual(len(order.items), 1)
        self.assertEqual(order.items[0].qty, 3)

    def test_not_enough_stock_changes_nothing(self):
        with self.assertRaises(StockError):
            self.svc.create_order([("W-1", 1), ("G-1", 3)])
        self.assertEqual(self.stock("W-1"), 10)
        self.assertEqual(self.svc.list(), [])

    def test_unknown_product(self):
        with self.assertRaises(NotFound):
            self.svc.create_order([("X-9", 1)])

    def test_price_change_does_not_change_old_orders(self):
        order = self.svc.create_order([("W-1", 1)])
        self.inv.change_price("W-1", 1100)
        self.assertEqual(self.svc.get(order.id).items[0].unit_price, 999)

    def test_status_flow(self):
        order = self.svc.create_order([("W-1", 1)])
        self.assertEqual(self.svc.change_status(order.id, "paid"), ("open", "paid"))
        self.assertEqual(self.svc.change_status(order.id, "shipped"), ("paid", "shipped"))
        with self.assertRaises(AppError):
            self.svc.change_status(order.id, "open")

    def test_cancel_returns_stock(self):
        order = self.svc.create_order([("W-1", 4)])
        self.svc.change_status(order.id, "cancelled")
        self.assertEqual(self.stock("W-1"), 10)
        with self.assertRaises(AppError):
            self.svc.change_status(order.id, "paid")

    def test_list_by_status(self):
        a = self.svc.create_order([("W-1", 1)])
        self.svc.create_order([("W-1", 1)])
        self.svc.change_status(a.id, "paid")
        self.assertEqual([o.id for o in self.svc.list("paid")], [a.id])
        self.assertEqual(len(self.svc.list()), 2)

    def test_orders_share_customer(self):
        a = self.svc.create_order([("W-1", 1)], name=" Ann  Lee ", email="Ann@Example.test")
        b = self.svc.create_order([("W-1", 1)], email="ann@example.test ", phone="(555) 123-4567")
        c = self.svc.create_order([("W-1", 1)], phone="1 555 123 4567")
        d = self.svc.create_order([("W-1", 1)], name="Nobody")
        ids = [self.svc.get(o.id).customer_id for o in (a, b, c, d)]
        self.assertEqual(ids, [1, 1, 1, None])
        row = self.conn.execute("SELECT name, email, phone FROM customers WHERE id = 1").fetchone()
        self.assertEqual(tuple(row), ("Ann Lee", "ann@example.test", "5551234567"))
