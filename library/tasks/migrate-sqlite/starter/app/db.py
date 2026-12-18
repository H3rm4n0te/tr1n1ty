"""Connection handling."""
import os
import sqlite3

from .errors import AppError
from .schema import SCHEMA_V1


def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def table_names(conn):
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
    return {r[0] for r in rows}


def is_initialized(conn):
    return "products" in table_names(conn)


def init_db(path):
    """Create a new database. Refuses to touch a database that already has tables."""
    conn = connect(path)
    try:
        if table_names(conn):
            raise AppError(f"database already initialized: {path}")
        conn.executescript(SCHEMA_V1)
        conn.commit()
    finally:
        conn.close()


def open_db(path):
    """Open an existing, initialized database for the app commands."""
    if not os.path.exists(path):
        raise AppError(f"database not initialized (run init): {path}")
    conn = connect(path)
    if not is_initialized(conn):
        conn.close()
        raise AppError(f"database not initialized (run init): {path}")
    return conn
