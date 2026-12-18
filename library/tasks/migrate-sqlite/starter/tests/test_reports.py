from app import reports
from app.services import InventoryService, OrderService

from .helpers import DbTestCase


class ReportTests(DbTestCase):
    def setUp(self):
        super().setUp()
        inv = InventoryService(self.conn)
        inv.add_product("W-1", "Widget", 9.99, 50)
        inv.add_product("G-1", "Gadget", 24.5, 50)
        inv.add_product("S-1", "Spring", 0.1, 3)
        svc = OrderService(self.conn)
        a = svc.create_order([("W-1", 3)], name="Ann Lee", email="ann@example.test")
        svc.create_order([("G-1", 1), ("S-1", 1)], name="Bo", email="BO@example.test")
        svc.create_order([("S-1", 1)], name="Bo", email=" bo@example.test ")
        c = svc.create_order([("G-1", 2)], name="Cy")
        svc.change_status(a.id, "paid")
        svc.change_status(c.id, "cancelled")

    def test_sales(self):
        lines = reports.sales(self.conn)
        self.assertEqual(lines[1].split(), ["W-1", "Widget", "3", "29.97"])
        self.assertEqual(lines[2].split(), ["G-1", "Gadget", "1", "24.50"])
        self.assertEqual(lines[3].split(), ["S-1", "Spring", "2", "0.20"])
        self.assertEqual(lines[-1].split(), ["TOTAL", "6", "54.67"])

    def test_sales_date_filter(self):
        lines = reports.sales(self.conn, since="2026-02-01")
        self.assertEqual(lines[-1].split(), ["TOTAL", "0", "0.00"])

    def test_customers_grouped_by_email(self):
        self.assertEqual(reports.customers(self.conn), [
            "Ann Lee <ann@example.test>: 1 orders, 29.97",
            "Bo <BO@example.test>: 2 orders, 24.70",
        ])

    def test_customers_top(self):
        self.assertEqual(len(reports.customers(self.conn, top=1)), 1)

    def test_low_stock(self):
        self.assertEqual(reports.low_stock(self.conn, 5), ["S-1          Spring: 1"])
