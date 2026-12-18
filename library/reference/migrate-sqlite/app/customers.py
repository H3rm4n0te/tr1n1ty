"""Customer normalization and matching (shared by migration 1 -> 2 and `order create`)."""


def norm_name(raw):
    return " ".join((raw or "").split())


def norm_email(raw):
    if raw is None:
        return None
    e = raw.strip().lower()
    if not e or e.count("@") != 1:
        return None
    return e


def norm_phone(raw):
    if raw is None:
        return None
    digits = "".join(ch for ch in raw if ch in "0123456789")
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits if len(digits) == 10 else None


def resolve(conn, raw_name, raw_email, raw_phone):
    """Find or create the customer for an order's raw contact fields; returns the id or None."""
    n, e, p = norm_name(raw_name), norm_email(raw_email), norm_phone(raw_phone)
    if e is None and p is None:
        return None
    row = None
    if e is not None:
        row = conn.execute("SELECT id, name, email, phone FROM customers WHERE email = ?", (e,)).fetchone()
    if row is None and p is not None:
        row = conn.execute("SELECT id, name, email, phone FROM customers WHERE phone = ?", (p,)).fetchone()
    if row is None:
        return conn.execute("INSERT INTO customers (name, email, phone) VALUES (?, ?, ?)", (n, e, p)).lastrowid
    cid, name, email, phone = row[0], row[1], row[2], row[3]
    if email is None and e is not None and \
            conn.execute("SELECT 1 FROM customers WHERE email = ?", (e,)).fetchone() is None:
        conn.execute("UPDATE customers SET email = ? WHERE id = ?", (e, cid))
    if phone is None and p is not None and \
            conn.execute("SELECT 1 FROM customers WHERE phone = ?", (p,)).fetchone() is None:
        conn.execute("UPDATE customers SET phone = ? WHERE id = ?", (p, cid))
    if name == "" and n:
        conn.execute("UPDATE customers SET name = ? WHERE id = ?", (n, cid))
    return cid
