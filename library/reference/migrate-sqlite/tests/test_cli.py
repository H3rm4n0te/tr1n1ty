from .helpers import DbTestCase


class CliTests(DbTestCase):
    def test_product_commands(self):
        self.assertEqual(self.cli("product", "add", "w-1", "Widget", "9.99", "--stock", "4"),
                         (0, "added product W-1 (id 1)\n", ""))
        code, out, _ = self.cli("product", "list")
        self.assertEqual(out.splitlines()[1].split(), ["W-1", "Widget", "9.99", "4"])
        self.assertEqual(self.cli("product", "price", "W-1", "10")[1], "price of W-1: 9.99 -> 10.00\n")

    def test_bad_price(self):
        code, out, err = self.cli("product", "add", "W-1", "Widget", "cheap")
        self.assertEqual(code, 1)
        self.assertEqual(err, "error: invalid price: cheap\n")

    def test_order_commands(self):
        self.cli("product", "add", "W-1", "Widget", "9.99", "--stock", "4")
        code, out, _ = self.cli("order", "create", "--name", "Ann", "W-1:2")
        self.assertEqual(out, "created order 1: 1 items, total 19.98\n")
        code, out, _ = self.cli("order", "show", "1")
        self.assertEqual(out.splitlines()[0], "order 1 (open) 2026-01-15 09:30:00")
        self.assertEqual(out.splitlines()[1], "customer: -")
        self.assertEqual(out.splitlines()[-1], "total: 19.98")
        self.assertEqual(self.cli("order", "status", "1", "paid")[1], "order 1: open -> paid\n")

    def test_stock_error_exit_code(self):
        self.cli("product", "add", "W-1", "Widget", "9.99", "--stock", "1")
        code, out, err = self.cli("stock", "adjust", "W-1", "-2")
        self.assertEqual((code, err), (1, "error: stock of W-1 would become -1\n"))

    def test_audit_command(self):
        self.cli("product", "add", "W-1", "Widget", "9.99", "--stock", "4")
        self.cli("product", "delete", "W-1")
        code, out, _ = self.cli("audit")
        self.assertEqual(out, "1 2026-01-15 09:30:00 product 1 create sku=W-1 price=9.99 qty=4\n"
                              "2 2026-01-15 09:30:00 product 1 delete\n")

    def test_db_version(self):
        self.assertEqual(self.cli("db-version"), (0, "3\n", ""))

    def test_init_twice(self):
        code, out, err = self.cli("init")
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("error: database already initialized"))
