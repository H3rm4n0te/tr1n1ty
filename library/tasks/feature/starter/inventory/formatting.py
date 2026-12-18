from decimal import Decimal, InvalidOperation

from .errors import InventoryError


def parse_money(text):
    try:
        return int(Decimal(str(text)) * 100)
    except InvalidOperation:
        raise InventoryError(f"bad price {text!r}")


def money(cents):
    return f"{cents // 100}.{cents % 100:02d}"


def table(headers, rows):
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    fmt = lambda r: "  ".join(str(x).ljust(w) for x, w in zip(r, widths)).rstrip()
    return "\n".join([fmt(headers), "  ".join("-" * w for w in widths)] + [fmt(r) for r in rows])
