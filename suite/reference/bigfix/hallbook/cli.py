"""Command-line interface.

    python3 -m hallbook.cli [--data DIR] [--now "YYYY-MM-DD HH:MM"] COMMAND ...

All times typed on the command line and printed are venue local time. See README.md "CLI"
for every command and its output format. Exit codes: 0 ok, 1 unexpected error, and
errors.*.exit_code for library errors (2 validation, 3 not found, 4 conflict, 5 policy,
6 storage).
"""
import argparse
import json
import os
import shlex
import sys

from . import export, invoicing, money, reports, schedule, search, timeutil
from .app import App
from .errors import HallbookError, ValidationError


class _Parser(argparse.ArgumentParser):
    """argparse that raises instead of exiting, so ``batch`` can report the line number."""

    def error(self, message):
        raise ValidationError(message)


def build_parser():
    p = _Parser(prog="hallbook", description="Room booking for " + "Riverside Halls")
    p.add_argument("--data", default=os.environ.get("HALLBOOK_DATA", "data"),
                   help="data directory (default: $HALLBOOK_DATA or ./data)")
    p.add_argument("--now", help="pretend the current local time is this (YYYY-MM-DD HH:MM)")
    _add_commands(p)
    return p


def _add_commands(p):
    sub = p.add_subparsers(dest="cmd", parser_class=_Parser)
    sub.required = True

    room = sub.add_parser("room", help="manage rooms").add_subparsers(dest="action", parser_class=_Parser)
    room.required = True
    r = room.add_parser("add")
    r.add_argument("room_id"); r.add_argument("name")
    r.add_argument("--capacity", required=True); r.add_argument("--rate", required=True)
    r.add_argument("--cleanup", default="0"); r.add_argument("--feature", action="append", default=[])
    room.add_parser("list").add_argument("--all", action="store_true")
    r = room.add_parser("set-rate"); r.add_argument("room_id"); r.add_argument("rate")
    room.add_parser("deactivate").add_argument("room_id")

    cust = sub.add_parser("customer", help="manage customers").add_subparsers(dest="action", parser_class=_Parser)
    cust.required = True
    c = cust.add_parser("add"); c.add_argument("name"); c.add_argument("email"); c.add_argument("--tier", default="standard")
    cust.add_parser("list")
    c = cust.add_parser("set-tier"); c.add_argument("customer_id"); c.add_argument("tier")

    promo = sub.add_parser("promo", help="manage promo codes").add_subparsers(dest="action", parser_class=_Parser)
    promo.required = True
    pr = promo.add_parser("add"); pr.add_argument("code"); pr.add_argument("percent")
    pr.add_argument("--from", dest="first", required=True); pr.add_argument("--to", dest="last", required=True)
    pr.add_argument("--max-uses")
    promo.add_parser("list")

    for name in ("quote", "book"):
        b = sub.add_parser(name)
        b.add_argument("room_id"); b.add_argument("customer_id"); b.add_argument("start"); b.add_argument("end")
        b.add_argument("--promo")
        if name == "book":
            b.add_argument("--attendees", default="1"); b.add_argument("--notes", default="")

    c = sub.add_parser("cancel"); c.add_argument("booking_id"); c.add_argument("--reason", default="")
    r = sub.add_parser("reschedule"); r.add_argument("booking_id"); r.add_argument("start"); r.add_argument("end")
    sub.add_parser("show").add_argument("booking_id")

    ls = sub.add_parser("list")
    ls.add_argument("--room"); ls.add_argument("--customer"); ls.add_argument("--status")
    ls.add_argument("--from", dest="first"); ls.add_argument("--to", dest="last"); ls.add_argument("--text")
    ls.add_argument("--sort", default="start"); ls.add_argument("--page", default="1")
    ls.add_argument("--page-size", default=None)

    f = sub.add_parser("free"); f.add_argument("room_id"); f.add_argument("day")
    sub.add_parser("schedule").add_argument("day")

    rep = sub.add_parser("report").add_subparsers(dest="action", parser_class=_Parser)
    rep.required = True
    for name in ("revenue", "utilization"):
        x = rep.add_parser(name)
        x.add_argument("--from", dest="first", required=True); x.add_argument("--to", dest="last", required=True)
        if name == "revenue":
            x.add_argument("--csv", action="store_true")
    rep.add_parser("top-customers").add_argument("--limit", default="5")

    inv = sub.add_parser("invoice"); inv.add_argument("customer_id")
    inv.add_argument("--from", dest="first", required=True); inv.add_argument("--to", dest="last", required=True)
    inv.add_argument("--json", action="store_true")

    sub.add_parser("export").add_argument("path")
    sub.add_parser("batch").add_argument("path")


# --- command implementations -------------------------------------------------------------

def _booking_line(b):
    return (f"{b.id}  {b.room_id:<8} {timeutil.format_local(b.start)} -> {timeutil.format_local(b.end)}  "
            f"{b.customer_id}  {b.status:<9} {money.format_cents(b.price_cents):>9}")


def run(app, args, out):
    cmd, action = args.cmd, getattr(args, "action", None)
    if cmd == "room":
        if action == "add":
            room = app.room_service.add(args.room_id, args.name, args.capacity, args.rate,
                                        args.cleanup, args.feature)
            print(f"Added room {room.id}", file=out)
        elif action == "list":
            for r in app.room_service.list(include_inactive=args.all):
                flag = "" if r.active else "  (inactive)"
                print(f"{r.id:<10} {r.name:<24} cap {r.capacity:>4}  {money.format_cents(r.hourly_rate_cents):>8}/h"
                      f"  cleanup {r.cleanup_minutes} min{flag}", file=out)
        elif action == "set-rate":
            room = app.room_service.set_rate(args.room_id, args.rate)
            print(f"Room {room.id} rate is now {money.format_cents(room.hourly_rate_cents)}/h", file=out)
        elif action == "deactivate":
            app.room_service.deactivate(args.room_id)
            print(f"Room {args.room_id} deactivated", file=out)
    elif cmd == "customer":
        if action == "add":
            c = app.customer_service.add(args.name, args.email, args.tier)
            print(f"Added customer {c.id}", file=out)
        elif action == "list":
            for c in app.customer_service.list():
                print(f"{c.id}  {c.name:<24} {c.email:<28} {c.tier:<8} credit {money.format_cents(c.credit_cents)}",
                      file=out)
        elif action == "set-tier":
            c = app.customer_service.set_tier(args.customer_id, args.tier)
            print(f"Customer {c.id} tier is now {c.tier}", file=out)
    elif cmd == "promo":
        if action == "add":
            p = app.promo_service.add(args.code, args.percent, timeutil.parse_date(args.first),
                                      timeutil.parse_date(args.last), args.max_uses)
            print(f"Added promo {p.code} ({money.format_bp(p.percent_bp)} off)", file=out)
        else:
            for p in app.promo_service.list():
                uses = f"{p.uses}/{p.max_uses}" if p.max_uses else f"{p.uses}/-"
                print(f"{p.code:<12} {money.format_bp(p.percent_bp):>8}  {p.first_day} to {p.last_day}  uses {uses}",
                      file=out)
    elif cmd == "quote":
        q = app.booking_service.quote(args.room_id, args.customer_id, timeutil.parse_local(args.start),
                                      timeutil.parse_local(args.end), args.promo)
        for label, cents in q.lines():
            print(f"{label:<40}{money.format_cents(cents):>12}", file=out)
    elif cmd == "book":
        b = app.booking_service.create(args.room_id, args.customer_id, timeutil.parse_local(args.start),
                                       timeutil.parse_local(args.end), args.attendees, args.promo, args.notes)
        print(f"Booked {b.id}: {b.room_id} {timeutil.format_local(b.start)} to {timeutil.format_local(b.end)},"
              f" price {money.format_cents(b.price_cents)}", file=out)
    elif cmd == "cancel":
        b = app.cancellation_service.cancel(args.booking_id, args.reason)
        bp = money.div_half_up(b.refund_cents * 10000, b.price_cents) if b.price_cents else 0
        print(f"Cancelled {b.id}, refund {money.format_cents(b.refund_cents)} ({money.format_bp(bp)})", file=out)
    elif cmd == "reschedule":
        b = app.booking_service.reschedule(args.booking_id, timeutil.parse_local(args.start),
                                           timeutil.parse_local(args.end))
        print(f"Moved {b.id}: {timeutil.format_local(b.start)} to {timeutil.format_local(b.end)},"
              f" price {money.format_cents(b.price_cents)}", file=out)
    elif cmd == "show":
        b = app.booking_service.get(args.booking_id)
        for k, v in b.to_dict().items():
            print(f"{k:<13} {v}", file=out)
    elif cmd == "list":
        flt = search.BookingFilter(
            room_id=args.room, customer_id=args.customer, status=_status(args.status),
            first_day=timeutil.parse_date(args.first) if args.first else None,
            last_day=timeutil.parse_date(args.last) if args.last else None, text=args.text)
        page = search.search(app.bookings.all(), flt, args.sort, args.page, args.page_size)
        for b in page.items:
            print(_booking_line(b), file=out)
        print(f"Page {page.page} of {page.total_pages} ({page.total} bookings)", file=out)
    elif cmd == "free":
        day = timeutil.parse_date(args.day)
        app.rooms.get(args.room_id)
        slots = app.availability.free_slots(args.room_id, day)
        for s, e in slots:
            end = "24:00" if timeutil.local_date(e) != day else timeutil.format_local_time(e)
            print(f"{timeutil.format_local_time(s)}-{end}", file=out)
        if not slots:
            print("(fully booked)", file=out)
    elif cmd == "schedule":
        day = timeutil.parse_date(args.day)
        print(schedule.render_schedule(day, schedule.day_schedule(app, day)), file=out)
    elif cmd == "report":
        if action == "top-customers":
            rows = reports.top_customers(app.customers.all(), app.bookings.all(), int(args.limit))
            print(reports.render_top_customers(rows), file=out)
            return 0
        first, last = timeutil.parse_date(args.first), timeutil.parse_date(args.last)
        if action == "revenue":
            rows = reports.revenue_by_day(app.bookings.all(), first, last)
            if args.csv:
                export.write_revenue_csv(rows, out)
            else:
                print(reports.render_revenue(rows), file=out)
        else:
            rows = reports.utilization(app.rooms.all(), app.bookings.all(), first, last)
            print(reports.render_utilization(rows), file=out)
    elif cmd == "invoice":
        inv = invoicing.build_invoice(app, args.customer_id, timeutil.parse_date(args.first),
                                      timeutil.parse_date(args.last))
        if args.json:
            print(json.dumps(inv.to_dict(), indent=2), file=out)
        else:
            print(invoicing.render_invoice(inv), file=out)
    elif cmd == "export":
        with open(args.path, "w", encoding="utf-8", newline="") as fh:
            n = export.write_bookings_csv(app.bookings.all(), fh)
        print(f"Exported {n} bookings to {args.path}", file=out)
    elif cmd == "batch":
        return run_batch(app, args.path, out)
    return 0


def _status(value):
    from . import validation
    return validation.status(value)


def run_batch(app, path, out):
    """Run one command per line of ``path`` in this process (same App). Blank lines and
    lines starting with '#' are skipped. Stops at the first failing line."""
    parser = _Parser(prog="hallbook batch")
    _add_commands(parser)
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    for number, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            args = parser.parse_args(shlex.split(line))
            if args.cmd == "batch":
                raise ValidationError("batch files cannot run other batch files")
            run(app, args, out)
        except HallbookError as exc:
            print(f"error: line {number}: {exc}", file=sys.stderr)
            return exc.exit_code
    return 0


def main(argv=None, out=None):
    out = out or sys.stdout
    try:
        args = build_parser().parse_args(argv)
        now = timeutil.parse_local(args.now) if args.now else None
        app = App(args.data, now=now)
        return run(app, args, out)
    except HallbookError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":
    sys.exit(main())
