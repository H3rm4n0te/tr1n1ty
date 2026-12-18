"""Data access. All SQL used by the app lives in this module."""
from .errors import NotFound
from .models import Order, OrderItem, Product

ITEM_SELECT = """
    SELECT oi.id, oi.order_id, oi.product_id, p.sku, p.name, oi.qty, oi.unit_price
    FROM order_items oi JOIN products p ON p.id = oi.product_id
"""


class ProductRepo:
    def __init__(self, conn):
        self.conn = conn

    def get_by_sku(self, sku):
        row = self.conn.execute("SELECT * FROM products WHERE sku = ?", (sku,)).fetchone()
        if row is None:
            raise NotFound(f"unknown product: {sku}")
        return Product.from_row(row)

    def get(self, product_id):
        row = self.conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if row is None:
            raise NotFound(f"unknown product id: {product_id}")
        return Product.from_row(row)

    def exists(self, sku):
        return self.conn.execute("SELECT 1 FROM products WHERE sku = ?", (sku,)).fetchone() is not None

    def list(self):
        return [Product.from_row(r) for r in self.conn.execute("SELECT * FROM products ORDER BY sku")]

    def add(self, sku, name, price, stock):
        cur = self.conn.execute("INSERT INTO products (sku, name, price, stock) VALUES (?, ?, ?, ?)",
                                (sku, name, price, stock))
        return cur.lastrowid

    def set_price(self, product_id, price):
        self.conn.execute("UPDATE products SET price = ? WHERE id = ?", (price, product_id))

    def set_stock(self, product_id, stock):
        self.conn.execute("UPDATE products SET stock = ? WHERE id = ?", (stock, product_id))

    def delete(self, product_id):
        self.conn.execute("DELETE FROM products WHERE id = ?", (product_id,))

    def has_orders(self, product_id):
        return self.conn.execute("SELECT 1 FROM order_items WHERE product_id = ? LIMIT 1",
                                 (product_id,)).fetchone() is not None

    def low_stock(self, threshold):
        rows = self.conn.execute("SELECT * FROM products WHERE stock < ? ORDER BY stock, sku", (threshold,))
        return [Product.from_row(r) for r in rows]


class OrderRepo:
    def __init__(self, conn):
        self.conn = conn

    def create(self, customer_name, customer_email, customer_phone, created_at):
        cur = self.conn.execute(
            "INSERT INTO orders (customer_name, customer_email, customer_phone, created_at, status) "
            "VALUES (?, ?, ?, ?, 'open')",
            (customer_name, customer_email, customer_phone, created_at))
        return cur.lastrowid

    def add_item(self, order_id, product_id, qty, unit_price):
        self.conn.execute("INSERT INTO order_items (order_id, product_id, qty, unit_price) VALUES (?, ?, ?, ?)",
                          (order_id, product_id, qty, unit_price))

    def get(self, order_id):
        row = self.conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if row is None:
            raise NotFound(f"unknown order: {order_id}")
        order = Order.from_row(row)
        order.items = self.items(order_id)
        return order

    def items(self, order_id):
        rows = self.conn.execute(ITEM_SELECT + " WHERE oi.order_id = ? ORDER BY oi.id", (order_id,))
        return [OrderItem.from_row(r) for r in rows]

    def set_status(self, order_id, status):
        self.conn.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))

    def list(self, status=None):
        if status:
            rows = self.conn.execute("SELECT * FROM orders WHERE status = ? ORDER BY id", (status,))
        else:
            rows = self.conn.execute("SELECT * FROM orders ORDER BY id")
        orders = [Order.from_row(r) for r in rows]
        for o in orders:
            o.items = self.items(o.id)
        return orders

    def sales_rows(self, since=None, until=None):
        """(sku, name, qty, unit_price) for every item of a non-cancelled order in the date range."""
        sql = ("SELECT p.sku, p.name, oi.qty, oi.unit_price FROM order_items oi "
               "JOIN orders o ON o.id = oi.order_id JOIN products p ON p.id = oi.product_id "
               "WHERE o.status != 'cancelled'")
        args = []
        if since:
            sql += " AND date(o.created_at) >= ?"
            args.append(since)
        if until:
            sql += " AND date(o.created_at) <= ?"
            args.append(until)
        return self.conn.execute(sql + " ORDER BY oi.id", args).fetchall()

    def customer_rows(self):
        """Raw customer fields and totals for every non-cancelled order."""
        sql = ("SELECT o.id, o.customer_name, o.customer_email, o.customer_phone, "
               "COALESCE(SUM(oi.qty * oi.unit_price), 0) AS total "
               "FROM orders o LEFT JOIN order_items oi ON oi.order_id = o.id "
               "WHERE o.status != 'cancelled' GROUP BY o.id ORDER BY o.id")
        return self.conn.execute(sql).fetchall()
