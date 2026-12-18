"""Command line interface: python3 -m app [--db PATH] COMMAND ..."""
import argparse
import sys

from . import audit, config, db, migrations, money, reports, validation
from .clock import parse_date
from .errors import AppError
from .formatting import order_detail, order_line, product_table
from .services import InventoryService, OrderService


def build_parser():
    p = argparse.ArgumentParser(prog="python3 -m app", description="Stockroom inventory and orders")
    p.add_argument("--db", help="database file (default: $APP_DB or ./inventory.db)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="create a new database")

    prod = sub.add_parser("product", help="manage products").add_subparsers(dest="action", required=True)
    a = prod.add_parser("add")
    a.add_argument("sku")
    a.add_argument("name")
    a.add_argument("price")
    a.add_argument("--stock", type=int, default=0)
    prod.add_parser("list")
    pr = prod.add_parser("price")
    pr.add_argument("sku")
    pr.add_argument("price")
    pd = prod.add_parser("delete")
    pd.add_argument("sku")

    st = sub.add_parser("stock", help="change stock levels").add_subparsers(dest="action", required=True)
    adj = st.add_parser("adjust")
    adj.add_argument("sku")
    adj.add_argument("delta", type=int)

    order = sub.add_parser("order", help="manage orders").add_subparsers(dest="action", required=True)
    oc = order.add_parser("create")
    oc.add_argument("--name")
    oc.add_argument("--email")
    oc.add_argument("--phone")
    oc.add_argument("items", nargs="+", metavar="SKU[:QTY]")
    os_ = order.add_parser("status")
    os_.add_argument("id", type=int)
    os_.add_argument("status")
    sh = order.add_parser("show")
    sh.add_argument("id", type=int)
    ol = order.add_parser("list")
    ol.add_argument("--status")

    rep = sub.add_parser("report", help="reports").add_subparsers(dest="action", required=True)
    rs = rep.add_parser("sales")
    rs.add_argument("--since", type=parse_date_arg)
    rs.add_argument("--until", type=parse_date_arg)
    rc = rep.add_parser("customers")
    rc.add_argument("--top", type=int)
    rl = rep.add_parser("low-stock")
    rl.add_argument("--threshold", type=int, default=5)

    au = sub.add_parser("audit", help="show the audit log")
    au.add_argument("--entity")
    au.add_argument("--id", type=int)

    mg = sub.add_parser("migrate", help="upgrade the database schema")
    mg.add_argument("--to", type=int, default=None)
    mg.add_argument("--dry-run", action="store_true")
    sub.add_parser("db-version", help="print the schema version")
    return p


def parse_date_arg(text):
    try:
        return parse_date(text)
    except AppError as e:
        raise argparse.ArgumentTypeError(e.message)


def out(lines):
    for line in lines:
        print(line)


def cmd_product(conn, args):
    inv = InventoryService(conn)
    if args.action == "add":
        sku = validation.sku(args.sku)
        pid = inv.add_product(sku, validation.product_name(args.name), money.parse_price(args.price), args.stock)
        print(f"added product {sku} (id {pid})")
    elif args.action == "list":
        out(product_table(inv.list_products()))
    elif args.action == "price":
        sku = validation.sku(args.sku)
        old, new = inv.change_price(sku, money.parse_price(args.price))
        print(f"price of {sku}: {money.fmt(old)} -> {money.fmt(new)}")
    elif args.action == "delete":
        sku = validation.sku(args.sku)
        inv.delete_product(sku)
        print(f"deleted product {sku}")


def cmd_stock(conn, args):
    sku = validation.sku(args.sku)
    old, new = InventoryService(conn).adjust_stock(sku, args.delta)
    print(f"stock of {sku}: {old} -> {new}")


def clean_opt(text):
    if text is None:
        return None
    text = text.strip()
    return text or None


def cmd_order(conn, args):
    svc = OrderService(conn)
    if args.action == "create":
        items = [validation.item_spec(s) for s in args.items]
        order = svc.create_order(items, clean_opt(args.name), clean_opt(args.email), clean_opt(args.phone))
        print(f"created order {order.id}: {len(order.items)} items, total {money.fmt(order.total)}")
    elif args.action == "status":
        old, new = svc.change_status(args.id, args.status)
        print(f"order {args.id}: {old} -> {new}")
    elif args.action == "show":
        out(order_detail(svc.get(args.id)))
    elif args.action == "list":
        out(order_line(o) for o in svc.list(args.status))


def cmd_report(conn, args):
    if args.action == "sales":
        out(reports.sales(conn, args.since, args.until))
    elif args.action == "customers":
        out(reports.customers(conn, args.top))
    elif args.action == "low-stock":
        out(reports.low_stock(conn, args.threshold))


def cmd_audit(conn, args):
    out(audit.line(r) for r in audit.rows(conn, args.entity, args.id))


COMMANDS = {"product": cmd_product, "stock": cmd_stock, "order": cmd_order, "report": cmd_report,
            "audit": cmd_audit}


def main(argv=None):
    args = build_parser().parse_args(argv)
    path = config.db_path(args.db)
    try:
        if args.cmd == "init":
            db.init_db(path)
            print(f"initialized {path}")
            return 0
        if args.cmd == "migrate":
            target = migrations.LATEST if args.to is None else args.to
            migrations.migrate(path, target, args.dry_run)
            return 0
        if args.cmd == "db-version":
            conn, version = db.open_any(path)
            conn.close()
            print(version)
            return 0
        conn = db.open_db(path)
        try:
            COMMANDS[args.cmd](conn, args)
        finally:
            conn.close()
    except AppError as e:
        print(f"error: {e.message}", file=sys.stderr)
        return e.code
    return 0
