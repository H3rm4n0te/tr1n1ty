"""1 -> 2: money as integer cents, customers table split out of orders, orphan items removed."""
from ..customers import resolve
from ..money import cents_from_float
from ..schema import CUSTOMERS, ORDER_ITEMS_V2, ORDERS_V2, PRODUCTS_V2, SCHEMA_VERSION_TABLE


def upgrade(conn):
    for t in ("products", "orders", "order_items"):
        conn.execute(f"ALTER TABLE {t} RENAME TO old_{t}")
    for ddl in (SCHEMA_VERSION_TABLE, PRODUCTS_V2, CUSTOMERS, ORDERS_V2, ORDER_ITEMS_V2):
        conn.execute(ddl)
    conn.execute("INSERT INTO schema_version (version) VALUES (1)")

    prices = {}
    for pid, sku, name, price, stock in conn.execute(
            "SELECT id, sku, name, price, stock FROM old_products ORDER BY id").fetchall():
        prices[pid] = cents_from_float(price)
        conn.execute("INSERT INTO products (id, sku, name, price_cents, stock) VALUES (?, ?, ?, ?, ?)",
                     (pid, sku, name, prices[pid], stock))

    for oid, cname, cemail, cphone, created, status in conn.execute(
            "SELECT id, customer_name, customer_email, customer_phone, created_at, status "
            "FROM old_orders ORDER BY id").fetchall():
        cid = resolve(conn, cname, cemail, cphone)
        conn.execute("INSERT INTO orders (id, customer_id, created_at, status) VALUES (?, ?, ?, ?)",
                     (oid, cid, created, status))

    for iid, oid, pid, qty, unit in conn.execute(
            "SELECT id, order_id, product_id, qty, unit_price FROM old_order_items ORDER BY id").fetchall():
        if pid not in prices or conn.execute("SELECT 1 FROM orders WHERE id = ?", (oid,)).fetchone() is None:
            continue
        cents = prices[pid] if unit is None else cents_from_float(unit)
        conn.execute("INSERT INTO order_items (id, order_id, product_id, qty, unit_price_cents) "
                     "VALUES (?, ?, ?, ?, ?)", (iid, oid, pid, qty, cents))

    for t in ("order_items", "orders", "products"):
        conn.execute(f"DROP TABLE old_{t}")
