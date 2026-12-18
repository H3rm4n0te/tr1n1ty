from .formatting import money, table


def low_stock_report(inv, threshold):
    rows = [(i.sku, i.name, i.qty) for i in inv.low_stock(threshold)]
    if not rows:
        return f"No items below {threshold}."
    return table(["SKU", "Name", "Qty"], rows)


def value_report(inv):
    return f"{'TOTAL':<12}{money(inv.total_value_cents()):>12}"
