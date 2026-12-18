"""Shop reports. Usage:
    python3 reports.py sales data/sales.csv [--csv]
    python3 reports.py returns data/returns.csv [--csv]
    python3 reports.py top data/sales.csv [N]
"""
import sys

from shopreport import returns_report, sales_report, top_products


def main(args):
    if len(args) < 2 or args[0] not in ("sales", "returns", "top"):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    fmt = "csv" if "--csv" in args else "text"
    if args[0] == "sales":
        print(sales_report(args[1], fmt))
    elif args[0] == "returns":
        print(returns_report(args[1], fmt))
    else:
        print(top_products(args[1], int(args[2]) if len(args) > 2 else 3))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
