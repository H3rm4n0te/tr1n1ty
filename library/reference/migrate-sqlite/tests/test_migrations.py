import os
import shutil
import sqlite3
import tempfile
import unittest

from app import db, migrations
from app.errors import AppError
from app.schema import SCHEMA_V1


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="stockroom-mig-")
        self.path = os.path.join(self.tmp, "v1.db")
        os.environ["APP_NOW"] = "2026-01-15 09:30:00"
        c = sqlite3.connect(self.path)
        c.executescript(SCHEMA_V1)
        c.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?)",
                      [(1, "W-1", "Widget", 19.999, 3), (2, "G-1", "Gadget", 2.675, 1)])
        c.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", [
            (1, " Ann ", "ANN@example.test", None, "2026-01-01 10:00:00", "paid"),
            (2, "", None, "+1 (555) 123-4567", "2026-01-02 10:00:00", "open"),
            (3, "Ann", "ann@example.test", "555 123 4567", "2026-01-03 10:00:00", "open"),
            (4, "Nobody", "", "", "2026-01-04 10:00:00", "open")])
        c.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", [
            (1, 1, 1, 1, 19.999), (2, 2, 2, 1, None), (3, 9, 1, 1, 1.0), (4, 3, 7, 1, 1.0)])
        c.commit()
        c.close()
        self.lines = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def version(self):
        conn, v = db.open_any(self.path)
        conn.close()
        return v

    def rows(self, sql):
        c = sqlite3.connect(self.path)
        try:
            return [tuple(r) for r in c.execute(sql)]
        finally:
            c.close()

    def test_full_migration(self):
        migrations.migrate(self.path, 3, out=self.lines.append)
        self.assertEqual(self.lines, ["applied migration 1 -> 2", "applied migration 2 -> 3",
                                      "database is at version 3"])
        self.assertEqual(self.rows("SELECT id, price_cents, qty_on_hand, deleted_at FROM products ORDER BY id"),
                         [(1, 2000, 3, None), (2, 268, 1, None)])
        self.assertEqual(self.rows("SELECT * FROM customers"), [(1, "Ann", "ann@example.test", None),
                                                                (2, "", None, "5551234567")])
        self.assertEqual(self.rows("SELECT id, customer_id FROM orders ORDER BY id"),
                         [(1, 1), (2, 2), (3, 1), (4, None)])
        self.assertEqual(self.rows("SELECT id, unit_price_cents FROM order_items ORDER BY id"),
                         [(1, 2000), (2, 268)])
        self.assertEqual(self.rows("SELECT entity, entity_id, action, detail FROM audit_log"),
                         [("schema", 3, "migrate", "2 -> 3")])

    def test_rerun_is_noop(self):
        migrations.migrate(self.path, 3, out=self.lines.append)
        before = open(self.path, "rb").read()
        migrations.migrate(self.path, 3, out=self.lines.append)
        self.assertEqual(self.lines[-1], "database is at version 3")
        self.assertEqual(open(self.path, "rb").read(), before)

    def test_dry_run_and_to(self):
        before = open(self.path, "rb").read()
        migrations.migrate(self.path, 3, dry_run=True, out=self.lines.append)
        self.assertEqual(open(self.path, "rb").read(), before)
        migrations.migrate(self.path, 2, out=self.lines.append)
        self.assertEqual(self.version(), 2)
        with self.assertRaises(AppError) as cm:
            migrations.migrate(self.path, 1)
        self.assertEqual(cm.exception.code, 5)

    def test_failed_step_rolls_back(self):
        c = sqlite3.connect(self.path)
        c.execute("UPDATE products SET stock = -1 WHERE id = 2")
        c.commit()
        c.close()
        with self.assertRaises(AppError) as cm:
            migrations.migrate(self.path, 3, out=self.lines.append)
        self.assertEqual(cm.exception.code, 3)
        self.assertEqual(self.version(), 2)
        self.assertEqual(self.lines, ["applied migration 1 -> 2"])
        tables = {r[0] for r in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertNotIn("audit_log", tables)
        self.assertEqual(self.rows("SELECT id, stock FROM products ORDER BY id"), [(1, 3), (2, -1)])

    def test_init_schema_matches_migrated(self):
        migrations.migrate(self.path, 3, out=self.lines.append)
        fresh = os.path.join(self.tmp, "fresh.db")
        db.init_db(fresh)

        def sig(p):
            c = sqlite3.connect(p)
            try:
                out = {}
                for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
                    out[t] = sorted(tuple(r)[1:] for r in c.execute(f'PRAGMA table_info("{t}")'))
                out["idx"] = sorted(r[0] for r in c.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL"))
                return out
            finally:
                c.close()
        self.assertEqual(sig(fresh), sig(self.path))
