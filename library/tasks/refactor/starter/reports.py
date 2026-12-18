"""Shop reports. Usage:
    python3 reports.py sales data/sales.csv [--csv]
    python3 reports.py returns data/returns.csv [--csv]
    python3 reports.py top data/sales.csv [N]
"""
import csv
import sys
from datetime import datetime


def sales_report(path, fmt="text"):
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            d = None
            for pat in ("%Y-%m-%d", "%d/%m/%Y"):
                try:
                    d = datetime.strptime(r["date"].strip(), pat).date()
                    break
                except ValueError:
                    pass
            if d is None:
                print(f"warning: skipping bad date {r['date']!r}", file=sys.stderr)
                continue
            a = r["amount"].strip().replace("$", "").replace(",", "")
            try:
                amt = float(a)
            except ValueError:
                print(f"warning: skipping bad amount {r['amount']!r}", file=sys.stderr)
                continue
            rows.append((d, r["product"].strip(), int(r["qty"]), amt))
    months = {}
    for d, p, q, amt in rows:
        k = d.strftime("%Y-%m")
        if k not in months:
            months[k] = [0, 0.0]
        months[k][0] += q
        months[k][1] += amt
    out = []
    if fmt == "csv":
        out.append("month,units,revenue")
        for k in sorted(months):
            out.append(f"{k},{months[k][0]},{round(months[k][1], 2):.2f}")
    else:
        w1 = max([len("Month")] + [len(k) for k in months])
        w2 = max([len("Units")] + [len(str(v[0])) for v in months.values()])
        w3 = max([len("Revenue")] + [len(f"{round(v[1], 2):.2f}") for v in months.values()])
        out.append(f"{'Month':<{w1}}  {'Units':>{w2}}  {'Revenue':>{w3}}")
        out.append(f"{'-' * w1}  {'-' * w2}  {'-' * w3}")
        for k in sorted(months):
            out.append(f"{k:<{w1}}  {months[k][0]:>{w2}}  {round(months[k][1], 2):>{w3}.2f}")
        tot = sum(v[1] for v in months.values())
        out.append(f"{'TOTAL':<{w1}}  {sum(v[0] for v in months.values()):>{w2}}  {round(tot, 2):>{w3}.2f}")
    return "\n".join(out)


def returns_report(path, fmt="text"):
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            d = None
            for pat in ("%Y-%m-%d", "%d/%m/%Y"):
                try:
                    d = datetime.strptime(r["date"].strip(), pat).date()
                    break
                except ValueError:
                    pass
            if d is None:
                print(f"warning: skipping bad date {r['date']!r}", file=sys.stderr)
                continue
            a = r["refund"].strip().replace("$", "").replace(",", "")
            try:
                amt = float(a)
            except ValueError:
                print(f"warning: skipping bad amount {r['refund']!r}", file=sys.stderr)
                continue
            rows.append((d, r["product"].strip(), r["reason"].strip().lower(), amt))
    reasons = {}
    for d, p, reason, amt in rows:
        if reason not in reasons:
            reasons[reason] = [0, 0.0]
        reasons[reason][0] += 1
        reasons[reason][1] += amt
    order = sorted(reasons, key=lambda k: (-reasons[k][0], k))
    out = []
    if fmt == "csv":
        out.append("reason,count,refunded")
        for k in order:
            out.append(f"{k},{reasons[k][0]},{round(reasons[k][1], 2):.2f}")
    else:
        w1 = max([len("Reason")] + [len(k) for k in reasons])
        w2 = max([len("Count")] + [len(str(v[0])) for v in reasons.values()])
        w3 = max([len("Refunded")] + [len(f"{round(v[1], 2):.2f}") for v in reasons.values()])
        out.append(f"{'Reason':<{w1}}  {'Count':>{w2}}  {'Refunded':>{w3}}")
        out.append(f"{'-' * w1}  {'-' * w2}  {'-' * w3}")
        for k in order:
            out.append(f"{k:<{w1}}  {reasons[k][0]:>{w2}}  {round(reasons[k][1], 2):>{w3}.2f}")
        tot = sum(v[1] for v in reasons.values())
        out.append(f"{'TOTAL':<{w1}}  {sum(v[0] for v in reasons.values()):>{w2}}  {round(tot, 2):>{w3}.2f}")
    return "\n".join(out)


def top_products(path, n=3):
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            d = None
            for pat in ("%Y-%m-%d", "%d/%m/%Y"):
                try:
                    d = datetime.strptime(r["date"].strip(), pat).date()
                    break
                except ValueError:
                    pass
            if d is None:
                print(f"warning: skipping bad date {r['date']!r}", file=sys.stderr)
                continue
            a = r["amount"].strip().replace("$", "").replace(",", "")
            try:
                amt = float(a)
            except ValueError:
                print(f"warning: skipping bad amount {r['amount']!r}", file=sys.stderr)
                continue
            rows.append((d, r["product"].strip(), int(r["qty"]), amt))
    prods = {}
    for d, p, q, amt in rows:
        if p not in prods:
            prods[p] = 0.0
        prods[p] += amt
    order = sorted(prods, key=lambda k: (-round(prods[k], 2), k))[:n]
    out = []
    for i, k in enumerate(order, 1):
        out.append(f"{i}. {k} ({round(prods[k], 2):.2f})")
    return "\n".join(out)


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 2 or args[0] not in ("sales", "returns", "top"):
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    if args[0] == "sales":
        print(sales_report(args[1], "csv" if "--csv" in args else "text"))
    elif args[0] == "returns":
        print(returns_report(args[1], "csv" if "--csv" in args else "text"))
    else:
        print(top_products(args[1], int(args[2]) if len(args) > 2 else 3))
