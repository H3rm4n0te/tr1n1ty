import argparse
import sys

from . import config, dates, storage
from .errors import QueryError, TrackerError
from .formatting import issue_details, issue_table
from .models import STATUSES
from .report import overdue, summary


def build_parser():
    p = argparse.ArgumentParser(prog="tracker", description="Small JSON-file issue tracker.")
    p.add_argument("--db", default=config.default_db(), help="JSON data file (default: $TRACKER_DB or tracker.json)")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="create an issue")
    a.add_argument("title")
    a.add_argument("--priority", type=int, default=3, help="1 (urgent) .. 5 (low), default 3")
    a.add_argument("--assignee", default="")
    a.add_argument("--tag", action="append", default=[], help="repeatable")
    a.add_argument("--due", help="YYYY-MM-DD")
    a.add_argument("--created", help="YYYY-MM-DD (default: today)")

    a = sub.add_parser("list", help="list issues in id order")
    a.add_argument("--status", choices=STATUSES)
    a.add_argument("--tag")

    a = sub.add_parser("show", help="show one issue")
    a.add_argument("id", type=int)

    a = sub.add_parser("status", help="change an issue's status")
    a.add_argument("id", type=int)
    a.add_argument("status")

    a = sub.add_parser("assign", help="set the assignee ('' to unassign)")
    a.add_argument("id", type=int)
    a.add_argument("name")

    a = sub.add_parser("tag", help="add a tag to an issue")
    a.add_argument("id", type=int)
    a.add_argument("tag")

    a = sub.add_parser("untag", help="remove a tag from an issue")
    a.add_argument("id", type=int)
    a.add_argument("tag")

    a = sub.add_parser("find", help="list issues matching a query (see README, Query language)")
    a.add_argument("expr")

    q = sub.add_parser("query", help="saved queries").add_subparsers(dest="qcmd", required=True)
    a = q.add_parser("save", help="save (or replace) a named query")
    a.add_argument("name")
    a.add_argument("expr")
    a = q.add_parser("run", help="run a saved query")
    a.add_argument("name")
    q.add_parser("list", help="list saved queries")
    a = q.add_parser("delete", help="delete a saved query")
    a.add_argument("name")

    r = sub.add_parser("report", help="reports")
    r.add_argument("kind", choices=["summary", "overdue"])
    r.add_argument("--today", help="YYYY-MM-DD (default: today), for `overdue`")
    return p


def run(args):
    tracker = storage.load(args.db)
    if args.cmd == "add":
        issue = tracker.add(args.title, args.priority, args.assignee, args.tag,
                            dates.parse_date(args.due) if args.due else None,
                            dates.parse_date(args.created) if args.created else None)
        storage.save(tracker, args.db)
        print(f"added #{issue.id}")
    elif args.cmd == "list":
        print(issue_table(tracker.filter(args.status, args.tag)))
    elif args.cmd == "show":
        print(issue_details(tracker.get(args.id)))
    elif args.cmd == "status":
        issue = tracker.set_status(args.id, args.status)
        storage.save(tracker, args.db)
        print(f"#{issue.id} is now {issue.status}")
    elif args.cmd == "assign":
        issue = tracker.assign(args.id, args.name)
        storage.save(tracker, args.db)
        print(f"#{issue.id} assigned to {issue.assignee or '-'}")
    elif args.cmd in ("tag", "untag"):
        issue = (tracker.tag if args.cmd == "tag" else tracker.untag)(args.id, args.tag)
        storage.save(tracker, args.db)
        print(f"#{issue.id} tags: {', '.join(issue.tags) or '-'}")
    elif args.cmd == "find":
        print(issue_table(tracker.find(args.expr)))
    elif args.cmd == "query":
        if args.qcmd == "save":
            tracker.save_query(args.name, args.expr)
            storage.save(tracker, args.db)
            print(f"saved query {args.name}")
        elif args.qcmd == "run":
            print(issue_table(tracker.run_query(args.name)))
        elif args.qcmd == "list":
            qs = tracker.queries()
            print("\n".join(f"{n}: {t}" for n, t in qs.items()) if qs else "no saved queries")
        else:
            tracker.delete_query(args.name)
            storage.save(tracker, args.db)
            print(f"deleted query {args.name}")
    elif args.cmd == "report":
        if args.kind == "summary":
            print(summary(tracker))
        else:
            today = dates.parse_date(args.today) if args.today else dates.today()
            print(issue_table(overdue(tracker, today)))


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        run(args)
    except QueryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except TrackerError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
