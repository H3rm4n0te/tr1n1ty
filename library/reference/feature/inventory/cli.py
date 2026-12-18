import argparse
import sys

from . import storage
from .errors import InventoryError
from .formatting import money, parse_money, table
from .report import low_stock_report, value_report


def build_parser():
    p = argparse.ArgumentParser(prog="inventory")
    p.add_argument("--db", default="inventory.json", help="JSON data file")
    sub = p.add_subparsers(dest="cmd", required=True)
    l = sub.add_parser("list", help="list all items")
    l.add_argument("--location")
    m = sub.add_parser("move", help="move an item")
    m.add_argument("sku"); m.add_argument("location")
    a = sub.add_parser("add", help="add an item")
    a.add_argument("sku"); a.add_argument("name"); a.add_argument("qty", type=int); a.add_argument("price")
    a.add_argument("--location", default="UNASSIGNED")
    a = sub.add_parser("adjust", help="change stock by +/-N")
    a.add_argument("sku"); a.add_argument("delta", type=int)
    a = sub.add_parser("remove", help="delete an item")
    a.add_argument("sku")
    r = sub.add_parser("report", help="reports")
    r.add_argument("kind", choices=["low", "value"])
    r.add_argument("--threshold", type=int, default=10)
    r.add_argument("--by-location", action="store_true")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        inv = storage.load(args.db)
        if args.cmd == "list":
            items = inv.items_at(args.location) if args.location else inv.all()
            print(table(["SKU", "Name", "Qty", "Price", "Location"],
                        [(i.sku, i.name, i.qty, money(i.price_cents), i.location) for i in items]))
        elif args.cmd == "move":
            inv.move(args.sku, args.location)
            storage.save(inv, args.db)
            print(f"{args.sku} moved to {args.location}")
        elif args.cmd == "add":
            inv.add(args.sku, args.name, args.qty, parse_money(args.price), args.location)
            storage.save(inv, args.db)
            print(f"added {args.sku}")
        elif args.cmd == "adjust":
            item = inv.adjust(args.sku, args.delta)
            storage.save(inv, args.db)
            print(f"{item.sku} now {item.qty}")
        elif args.cmd == "remove":
            inv.remove(args.sku)
            storage.save(inv, args.db)
            print(f"removed {args.sku}")
        elif args.cmd == "report":
            print(low_stock_report(inv, args.threshold) if args.kind == "low" else value_report(inv, args.by_location))
    except InventoryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
