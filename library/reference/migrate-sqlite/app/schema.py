"""Database schemas. SCHEMA_V1/V2 are kept for the migrations and tests; new databases use SCHEMA_V3."""

LATEST = 3

SCHEMA_V1 = """
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    price REAL NOT NULL,
    stock INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_name TEXT,
    customer_email TEXT,
    customer_phone TEXT,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'
);

CREATE TABLE order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    qty INTEGER NOT NULL,
    unit_price REAL
);
"""

SCHEMA_VERSION_TABLE = "CREATE TABLE schema_version (version INTEGER NOT NULL);"

PRODUCTS_V2 = """
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    stock INTEGER NOT NULL DEFAULT 0
);
"""

CUSTOMERS = """
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE,
    phone TEXT UNIQUE
);
"""

ORDERS_V2 = """
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(id),
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'
);
"""

ORDER_ITEMS_V2 = """
CREATE TABLE order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL
);
"""

PRODUCTS_V3 = """
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    qty_on_hand INTEGER NOT NULL DEFAULT 0 CHECK (qty_on_hand >= 0),
    deleted_at TEXT
);
"""

AUDIT_LOG = """
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
"""

INDEXES_V3 = """
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_order_items_order ON order_items(order_id);
CREATE INDEX idx_audit_entity ON audit_log(entity, entity_id);
"""

SCHEMA_V2 = SCHEMA_VERSION_TABLE + PRODUCTS_V2 + CUSTOMERS + ORDERS_V2 + ORDER_ITEMS_V2
SCHEMA_V3 = SCHEMA_VERSION_TABLE + PRODUCTS_V3 + CUSTOMERS + ORDERS_V2 + ORDER_ITEMS_V2 + AUDIT_LOG + INDEXES_V3

TABLES = ("products", "customers", "orders", "order_items", "audit_log")


def statements(script):
    return [s.strip() for s in script.split(";") if s.strip()]
