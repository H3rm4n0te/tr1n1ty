from .parsing import read_rows
from .render import money, render_csv, render_table


def _summary(groups, order, headers, fmt):
    rows = [[k, groups[k][0], money(groups[k][1])] for k in order]
    if fmt == "csv":
        return render_csv([h.lower() for h in headers], rows)
    total = ["TOTAL", sum(v[0] for v in groups.values()), money(sum(v[1] for v in groups.values()))]
    return render_table(headers, rows + [total])


def _group(rows, key, inc):
    groups = {}
    for row in rows:
        g = groups.setdefault(key(row), [0, 0.0])
        g[0] += inc(row)
        g[1] += row[3]
    return groups


def sales_report(path, fmt="text"):
    rows = read_rows(path, "amount", lambda r: int(r["qty"]))
    months = _group(rows, lambda r: r[0].strftime("%Y-%m"), lambda r: r[2])
    return _summary(months, sorted(months), ["Month", "Units", "Revenue"], fmt)


def returns_report(path, fmt="text"):
    rows = read_rows(path, "refund", lambda r: r["reason"].strip().lower())
    reasons = _group(rows, lambda r: r[2], lambda r: 1)
    order = sorted(reasons, key=lambda k: (-reasons[k][0], k))
    return _summary(reasons, order, ["Reason", "Count", "Refunded"], fmt)


def top_products(path, n=3):
    rows = read_rows(path, "amount", lambda r: int(r["qty"]))
    prods = _group(rows, lambda r: r[1], lambda r: 0)
    order = sorted(prods, key=lambda k: (-round(prods[k][1], 2), k))[:n]
    return "\n".join(f"{i}. {k} ({money(prods[k][1])})" for i, k in enumerate(order, 1))
