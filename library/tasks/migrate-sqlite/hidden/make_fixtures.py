"""Builds the hidden fixture databases in hidden/fixtures/ (deterministic). Run: python3 make_fixtures.py"""
import os
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "fixtures")

V1 = """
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

V2 = """
CREATE TABLE schema_version (version INTEGER NOT NULL);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    stock INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE,
    phone TEXT UNIQUE
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(id),
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'
);
CREATE TABLE order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL
);
"""

V3 = V2.replace("""    price_cents INTEGER NOT NULL,
    stock INTEGER NOT NULL DEFAULT 0
);""", """    price_cents INTEGER NOT NULL,
    qty_on_hand INTEGER NOT NULL DEFAULT 0 CHECK (qty_on_hand >= 0),
    deleted_at TEXT
);""") + """
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_order_items_order ON order_items(order_id);
CREATE INDEX idx_audit_entity ON audit_log(entity, entity_id);
"""


def make(name, ddl, rows, version=None):
    path = os.path.join(OUT, name)
    if os.path.exists(path):
        os.remove(path)
    c = sqlite3.connect(path)
    c.executescript(ddl)
    for table, data in rows.items():
        for r in data:
            c.execute(f"INSERT INTO {table} VALUES ({','.join('?' * len(r))})", r)
    if version is not None:
        c.execute("INSERT INTO schema_version VALUES (?)", (version,))
    c.commit()
    c.execute("VACUUM")
    c.close()


CLEAN = {
    "products": [
        (1, "W-1", "Widget", 9.99, 40),
        (2, "G-1", "Gadget", 24.5, 3),
        (3, "S-1", "Spring", 0.35, 120),
    ],
    "orders": [
        (1, "Ann Lee", "ann@example.test", "555-123-4567", "2026-01-05 10:00:00", "paid"),
        (2, "Bob Stone", "bob@example.test", None, "2026-01-06 11:30:00", "shipped"),
        (3, "Ann Lee", "ann@example.test", "555-123-4567", "2026-02-01 09:15:00", "open"),
        (4, "Cy", "cy@example.test", None, "2026-02-03 16:45:00", "cancelled"),
    ],
    "order_items": [
        (1, 1, 1, 2, 9.99),
        (2, 1, 3, 10, 0.35),
        (3, 2, 2, 1, 24.5),
        (4, 3, 1, 1, 9.99),
        (5, 4, 2, 2, 24.5),
    ],
}

MESSY = {
    "products": [
        (1, "W-1", "Widget", 19.999, 10),
        (2, "G-1", "Gadget", 0.1 + 0.2, 4),
        (3, "S-1", "Spring", 2.675, 250),
        (4, "B-1", "Bolt", 1.005, 0),
        (5, "N-1", "Nut", 0.125, 2),
        (6, "Z-1", "Zubehör Ünïcode ✓", 10.0, 7),
        (7, "H-1", "Hammer", 99999.995, 1),
        (9, "T-1", "Tape", 0.005, 3),
        (10, "C-1", "Clamp", 1234.5649999, 5),
    ],
    "orders": [
        (1, " Ann  Lee ", "Ann@Example.test", "(555) 123-4567", "2026-01-02 09:00:00", "shipped"),
        (2, "ann lee", " ANN@example.TEST ", None, "2026-01-03 10:00:00", "paid"),
        (3, None, None, "+1 555.123.4567", "2026-01-04 11:00:00", "paid"),
        (4, "Bob", "bob@example.test", None, "2026-01-05 12:00:00", "paid"),
        (5, "", None, "555-987-6543", "2026-01-06 13:00:00", "open"),
        (6, "Bobby", "bob@example.test", "555 987 6543", "2026-01-07 14:00:00", "paid"),
        (7, "Carla  Ruiz", "carla@example.test", "5559876543", "2026-01-08 15:00:00", "shipped"),
        (8, "Dee", "not-an-email", "12345", "2026-01-09 16:00:00", "paid"),
        (9, "Émile Zoë", "ÉMILE@EXAMPLE.TEST", None, "2026-02-01 08:30:00", "paid"),
        (10, "Emile", "émile@example.test", "555 000 1111", "2026-02-02 08:30:00", "open"),
        (11, None, "a@b@example.test", None, "2026-02-03 08:30:00", "paid"),
        (12, "Frank", "frank@example.test", "1-555-000-1111", "2026-02-04 08:30:00", "paid"),
        (13, "Gina  Hart", None, "555 222 3333 ext", "2026-02-05 08:30:00", "paid"),
        (14, "Hal", "hal@example.test", "25552223333", "2026-02-06 08:30:00", "cancelled"),
        (15, "Ivy", "", "  ", "2026-02-07 08:30:00", "open"),
        (16, "x", "IVY@EXAMPLE.TEST", "١٢٣٤٥٦٧٨٩٠",
         "2026-03-01 08:30:00", "paid"),
        (17, "Ann Lee", "ann@example.test", "555-123-4567", "2026-03-02 08:30:00", "cancelled"),
        (18, "Hal", "HAL@example.test", "555 444 5555", "2026-03-03 08:30:00", "paid"),
    ],
    "order_items": [
        (1, 1, 1, 2, 19.999),
        (2, 1, 2, 3, 0.1 + 0.2),
        (3, 2, 3, 4, 2.675),
        (4, 2, 4, 10, None),
        (5, 3, 5, 8, 0.125),
        (6, 4, 6, 1, 10.0),
        (7, 4, 3, 1, 4.35),
        (8, 5, 2, 1, 0.29),
        (9, 6, 7, 1, 99999.995),
        (10, 7, 1, 1, None),
        (11, 99, 1, 1, 19.999),          # orphan: no order 99
        (12, 8, 8, 2, 5.0),              # orphan: no product 8
        (13, 9, 6, 2, 9.5),
        (14, 10, 9, 100, 0.005),
        (15, 11, 3, 1, 0.07),
        (16, 12, 10, 1, 1234.5649999),
        (17, 13, 5, 3, None),
        (18, 14, 1, 1, 19.99),
        (19, 16, 2, 2, 0.3),
        (20, 17, 6, 5, 10.0),
        (21, 18, 4, 7, 1.015),
        (22, 8, 3, 1, 2.675),
        (23, 0, 3, 1, 1.0),              # orphan: no order 0
    ],
}

V2DATA = {
    "products": [
        (1, "W-1", "Widget", 999, 12),
        (2, "G-1", "Gadget", 2450, 0),
        (4, "P-1", "Pliers", 1575, 3),
    ],
    "customers": [
        (1, "Ann Lee", "ann@example.test", "5551234567"),
        (2, "", None, "5559876543"),
        (3, "Bob", "bob@example.test", None),
    ],
    "orders": [
        (1, 1, "2026-01-05 10:00:00", "paid"),
        (2, None, "2026-01-06 11:00:00", "open"),
        (3, 2, "2026-01-07 12:00:00", "shipped"),
        (5, 3, "2026-01-08 13:00:00", "cancelled"),
    ],
    "order_items": [
        (1, 1, 1, 2, 999),
        (2, 1, 4, 1, 1500),
        (3, 2, 2, 1, 2450),
        (4, 3, 1, 3, 950),
        (6, 5, 4, 2, 1575),
    ],
}


def v2_neg():
    d = {k: list(v) for k, v in V2DATA.items()}
    d["products"] = d["products"] + [(5, "X-1", "Broken count", 100, -3)]
    return d


def v1_neg():
    d = {k: list(v) for k, v in MESSY.items()}
    d["products"] = d["products"] + [(11, "X-1", "Broken count", 1.1, -2)]
    return d


V3DATA = {
    "products": [
        (1, "W-1", "Widget", 999, 12, None),
        (2, "G-1", "Gadget", 2450, 0, "2026-02-01 10:00:00"),
    ],
    "customers": [(1, "Ann Lee", "ann@example.test", "5551234567")],
    "orders": [(1, 1, "2026-01-05 10:00:00", "paid"), (2, None, "2026-01-06 10:00:00", "open")],
    "order_items": [(1, 1, 1, 2, 999), (2, 2, 2, 1, 2450)],
    "audit_log": [(1, "2026-01-01 00:00:00", "schema", 3, "migrate", "2 -> 3"),
                  (2, "2026-02-01 10:00:00", "product", 2, "delete", "")],
}


def main():
    os.makedirs(OUT, exist_ok=True)
    make("v1_clean.db", V1, CLEAN)
    make("v1_messy.db", V1, MESSY)
    make("v1_negstock.db", V1, v1_neg())
    make("v2.db", V2, V2DATA, 2)
    make("v2_negstock.db", V2, v2_neg(), 2)
    make("v3.db", V3, V3DATA, 3)
    make("v5.db", V3, V3DATA, 5)
    print("fixtures written to", OUT)


if __name__ == "__main__":
    main()
