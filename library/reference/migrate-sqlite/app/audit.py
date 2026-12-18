"""Audit log: one row per successful change, written in the same transaction as the change."""
from . import clock


def record(conn, entity, entity_id, action, detail=""):
    conn.execute("INSERT INTO audit_log (at, entity, entity_id, action, detail) VALUES (?, ?, ?, ?, ?)",
                 (clock.now(), entity, entity_id, action, detail))


def rows(conn, entity=None, entity_id=None):
    sql, args = "SELECT * FROM audit_log WHERE 1 = 1", []
    if entity is not None:
        sql += " AND entity = ?"
        args.append(entity)
    if entity_id is not None:
        sql += " AND entity_id = ?"
        args.append(entity_id)
    return conn.execute(sql + " ORDER BY id", args).fetchall()


def line(row):
    parts = [str(row["id"]), row["at"], row["entity"], str(row["entity_id"]), row["action"]]
    if row["detail"]:
        parts.append(row["detail"])
    return " ".join(parts)
