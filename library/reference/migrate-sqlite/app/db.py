"""Connection handling and schema version detection."""
import os
import sqlite3

from .errors import AppError
from .schema import LATEST, SCHEMA_V3, statements


def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def table_names(conn):
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
    return {r[0] for r in rows}


def get_version(conn):
    """Schema version, or 0 for a database without tables."""
    names = table_names(conn)
    if "schema_version" in names:
        row = conn.execute("SELECT version FROM schema_version").fetchone()
        if row is None:
            raise AppError("schema_version table is empty")
        return int(row[0])
    if "products" in names:
        return 1
    if names:
        raise AppError("unrecognized database")
    return 0


def not_initialized(path):
    return AppError(f"database not initialized (run init): {path}")


def open_any(path):
    """Open an existing initialized database of any version; returns (conn, version)."""
    if not os.path.exists(path):
        raise not_initialized(path)
    conn = connect(path)
    try:
        version = get_version(conn)
    except Exception:
        conn.close()
        raise
    if version == 0:
        conn.close()
        raise not_initialized(path)
    return conn, version


def init_db(path):
    """Create a new database at the latest version. Refuses to touch a database that already has tables."""
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        if table_names(conn):
            raise AppError(f"database already initialized: {path}")
        conn.execute("BEGIN")
        for stmt in statements(SCHEMA_V3):
            conn.execute(stmt)
        conn.execute("INSERT INTO schema_version (version) VALUES (?)", (LATEST,))
        conn.execute("COMMIT")
    finally:
        conn.close()


def open_db(path):
    """Open an existing database for the app commands; it must be at the latest version."""
    conn, version = open_any(path)
    if version != LATEST:
        conn.close()
        raise AppError(f"database is at version {version}; this app needs version {LATEST} (run migrate)", code=6)
    return conn
