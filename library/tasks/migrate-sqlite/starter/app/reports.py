"""Reports printed by `python3 -m app report ...`. Each function returns a list of output lines."""
from . import money
from .formatting import customer_label
from .repository import OrderRepo, ProductRepo


def sales(conn, since=None, until=None):
    """Units sold and revenue per product, non-cancelled orders only, biggest revenue first."""
    per = {}
    for row in OrderRepo(conn).sales_rows(since, until):
        entry = per.setdefault(row["sku"], {"name": row["name"], "units": 0, "revenue": []})
        entry["units"] += row["qty"]
        entry["revenue"].append(money.line_total(row["qty"], row["unit_price"]))
    rows = [(sku, e["name"], e["units"], money.add(e["revenue"])) for sku, e in per.items()]
    rows.sort(key=lambda r: (-r[3], r[0]))
    lines = [f"{'SKU':<12} {'NAME':<24} {'UNITS':>6} {'REVENUE':>10}"]
    for sku, name, units, revenue in rows:
        lines.append(f"{sku:<12} {name[:24]:<24} {units:>6} {money.fmt(revenue):>10}")
    total_units = sum(r[2] for r in rows)
    total = money.add(r[3] for r in rows)
    lines.append(f"{'TOTAL':<37} {total_units:>6} {money.fmt(total):>10}")
    return lines


def _customer_key(row):
    email = (row["customer_email"] or "").strip().lower()
    if email:
        return ("email", email)
    name = (row["customer_name"] or "").strip()
    if name:
        return ("name", name)
    return None


def customers(conn, top=None):
    """Customers by money spent (non-cancelled orders). Orders without customer details are left out."""
    groups = {}
    for row in OrderRepo(conn).customer_rows():
        key = _customer_key(row)
        if key is None:
            continue
        g = groups.setdefault(key, {"label": customer_label(row["customer_name"], row["customer_email"], None),
                                    "orders": 0, "spent": []})
        g["orders"] += 1
        g["spent"].append(row["total"])
    rows = [(g["label"], g["orders"], money.add(g["spent"])) for g in groups.values()]
    rows.sort(key=lambda r: (-r[2], r[0]))
    if top is not None:
        rows = rows[:top]
    return [f"{label}: {n} orders, {money.fmt(spent)}" for label, n, spent in rows]


def low_stock(conn, threshold=5):
    products = ProductRepo(conn).low_stock(threshold)
    if not products:
        return [f"no products with stock below {threshold}"]
    return [f"{p.sku:<12} {p.name}: {p.stock}" for p in products]
