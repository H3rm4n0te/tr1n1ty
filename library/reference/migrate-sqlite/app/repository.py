"""Data access. All SQL used by the app lives in this module."""
from .errors import NotFound
from .models import Order, OrderItem, Product

ITEM_SELECT = """
    SELECT oi.id, oi.order_id, oi.product_id, p.sku, p.name, oi.qty, oi.unit_price_cents
    FROM order_items oi JOIN products p ON p.id = oi.product_id
"""

ORDER_SELECT = """
    SELECT o.id, o.customer_id, c.name AS customer_name, c.email AS customer_email,
           c.phone AS customer_phone, o.created_at, o.status
    FROM orders o LEFT JOIN customers c ON c.id = o.customer_id
"""


class ProductRepo:
    def __init__(self, conn):
        self.conn = conn

    def get_by_sku(self, sku):
        row = self.conn.execute("SELECT * FROM products WHERE sku = ? AND deleted_at IS NULL", (sku,)).fetchone()
        if row is None:
            raise NotFound(f"unknown product: {sku}")
        return Product.from_row(row)

    def get(self, product_id):
        row = self.conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if row is None:
            raise NotFound(f"unknown product id: {product_id}")
        return Product.from_row(row)

    def exists(self, sku):
        """True if the SKU is taken, also by a soft-deleted product."""
        return self.conn.execute("SELECT 1 FROM products WHERE sku = ?", (sku,)).fetchone() is not None

    def list(self):
        return [Product.from_row(r) for r in
                self.conn.execute("SELECT * FROM products WHERE deleted_at IS NULL ORDER BY sku")]

    def add(self, sku, name, price, stock):
        cur = self.conn.execute("INSERT INTO products (sku, name, price_cents, qty_on_hand) VALUES (?, ?, ?, ?)",
                                (sku, name, price, stock))
        return cur.lastrowid

    def set_price(self, product_id, price):
        self.conn.execute("UPDATE products SET price_cents = ? WHERE id = ?", (price, product_id))

    def set_stock(self, product_id, stock):
        self.conn.execute("UPDATE products SET qty_on_hand = ? WHERE id = ?", (stock, product_id))

    def soft_delete(self, product_id, when):
        self.conn.execute("UPDATE products SET deleted_at = ? WHERE id = ?", (when, product_id))

    def low_stock(self, threshold):
        rows = self.conn.execute("SELECT * FROM products WHERE qty_on_hand < ? AND deleted_at IS NULL "
                                 "ORDER BY qty_on_hand, sku", (threshold,))
        return [Product.from_row(r) for r in rows]


class OrderRepo:
    def __init__(self, conn):
        self.conn = conn

    def create(self, customer_id, created_at):
        cur = self.conn.execute("INSERT INTO orders (customer_id, created_at, status) VALUES (?, ?, 'open')",
                                (customer_id, created_at))
        return cur.lastrowid

    def add_item(self, order_id, product_id, qty, unit_price):
        self.conn.execute("INSERT INTO order_items (order_id, product_id, qty, unit_price_cents) "
                          "VALUES (?, ?, ?, ?)", (order_id, product_id, qty, unit_price))

    def get(self, order_id):
        row = self.conn.execute(ORDER_SELECT + " WHERE o.id = ?", (order_id,)).fetchone()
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
            rows = self.conn.execute(ORDER_SELECT + " WHERE o.status = ? ORDER BY o.id", (status,))
        else:
            rows = self.conn.execute(ORDER_SELECT + " ORDER BY o.id")
        orders = [Order.from_row(r) for r in rows]
        for o in orders:
            o.items = self.items(o.id)
        return orders

    def sales_rows(self, since=None, until=None):
        """(sku, name, qty, unit_price_cents) for every item of a non-cancelled order in the date range."""
        sql = ("SELECT p.sku, p.name, oi.qty, oi.unit_price_cents FROM order_items oi "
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

    def customer_totals(self):
        """(customer id, name, email, orders, cents) for customers with non-cancelled orders."""
        sql = ("SELECT c.id, c.name, c.email, COUNT(*) AS orders, SUM(t.total) AS spent FROM customers c "
               "JOIN (SELECT o.id, o.customer_id, COALESCE(SUM(oi.qty * oi.unit_price_cents), 0) AS total "
               "      FROM orders o LEFT JOIN order_items oi ON oi.order_id = o.id "
               "      WHERE o.status != 'cancelled' AND o.customer_id IS NOT NULL GROUP BY o.id) t "
               "ON t.customer_id = c.id GROUP BY c.id ORDER BY spent DESC, c.id")
        return self.conn.execute(sql).fetchall()
