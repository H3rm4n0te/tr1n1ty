import csv
import sys
from datetime import datetime

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y")


def parse_date(text):
    for pat in DATE_FORMATS:
        try:
            return datetime.strptime(text.strip(), pat).date()
        except ValueError:
            pass
    return None


def parse_amount(text):
    try:
        return float(text.strip().replace("$", "").replace(",", ""))
    except ValueError:
        return None


def read_rows(path, amount_field, extra):
    """Yield (date, product, extra(row), amount) for valid rows, warning on bad ones."""
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            d = parse_date(r["date"])
            if d is None:
                print(f"warning: skipping bad date {r['date']!r}", file=sys.stderr)
                continue
            amt = parse_amount(r[amount_field])
            if amt is None:
                print(f"warning: skipping bad amount {r[amount_field]!r}", file=sys.stderr)
                continue
            rows.append((d, r["product"].strip(), extra(r), amt))
    return rows
