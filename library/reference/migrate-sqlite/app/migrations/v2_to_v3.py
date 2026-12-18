"""2 -> 3: products.stock -> qty_on_hand with CHECK >= 0, soft delete column, audit log, indexes."""
from .. import clock
from ..schema import AUDIT_LOG, INDEXES_V3, PRODUCTS_V3, statements


def upgrade(conn):
    conn.execute(PRODUCTS_V3.replace("CREATE TABLE products", "CREATE TABLE products_new"))
    conn.execute("INSERT INTO products_new (id, sku, name, price_cents, qty_on_hand, deleted_at) "
                 "SELECT id, sku, name, price_cents, stock, NULL FROM products")
    conn.execute("DROP TABLE products")
    conn.execute("ALTER TABLE products_new RENAME TO products")
    conn.execute(AUDIT_LOG)
    for stmt in statements(INDEXES_V3):
        conn.execute(stmt)
    conn.execute("INSERT INTO audit_log (at, entity, entity_id, action, detail) "
                 "VALUES (?, 'schema', 3, 'migrate', '2 -> 3')", (clock.now(),))
