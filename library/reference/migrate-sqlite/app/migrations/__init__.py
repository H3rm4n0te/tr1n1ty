"""Schema migration framework.

STEPS maps a version to the function that upgrades it to version + 1. Each step runs in its own
transaction on a connection in autocommit mode (explicit BEGIN/COMMIT, so DDL is transactional too).
"""
import sqlite3

from .. import db
from ..errors import AppError
from ..schema import LATEST
from . import v1_to_v2, v2_to_v3

STEPS = {1: v1_to_v2.upgrade, 2: v2_to_v3.upgrade}


def plan(current, target):
    if target < 1 or target > LATEST:
        raise AppError(f"unknown target version {target}", code=2)
    if current > LATEST:
        raise AppError(f"database version {current} is newer than this app supports ({LATEST})", code=4)
    if target < current:
        raise AppError(f"downgrade from {current} to {target} is not supported", code=5)
    return list(range(current, target))


def run_step(path, version):
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN IMMEDIATE")
        try:
            if db.get_version(conn) != version:
                raise AppError("database version changed during migration")
            STEPS[version](conn)
            bad = conn.execute("PRAGMA foreign_key_check").fetchall()
            if bad:
                raise AppError(f"foreign key check failed ({len(bad)} rows)")
            conn.execute("UPDATE schema_version SET version = ?", (version + 1,))
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()


def migrate(path, target=LATEST, dry_run=False, out=print):
    conn, current = db.open_any(path)
    conn.close()
    steps = plan(current, target)
    if dry_run:
        for v in steps:
            out(f"would apply migration {v} -> {v + 1}")
        out("dry run: no changes made")
        return current
    for v in steps:
        try:
            run_step(path, v)
        except AppError as e:
            raise AppError(f"migration {v} -> {v + 1} failed: {e.message}", code=3)
        except sqlite3.Error as e:
            raise AppError(f"migration {v} -> {v + 1} failed: {e}", code=3)
        out(f"applied migration {v} -> {v + 1}")
        current = v + 1
    out(f"database is at version {current}")
    return current
