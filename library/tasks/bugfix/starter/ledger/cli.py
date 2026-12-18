"""python3 -m ledger.cli invoice.json"""
import json
import sys

from .invoice import Invoice


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python3 -m ledger.cli invoice.json", file=sys.stderr)
        return 2
    with open(argv[0]) as f:
        data = json.load(f)
    inv = Invoice(region=data.get("region", "none"))
    for l in data["lines"]:
        inv.add(l["description"], l["quantity"], l["unit_price"], l.get("discount_pct", 0))
    for k, v in inv.summary().items():
        print(f"{k:<9}{v:>12}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
