from .formatting import money, table


def low_stock_report(inv, threshold):
    rows = [(i.sku, i.name, i.qty) for i in inv.low_stock(threshold)]
    if not rows:
        return f"No items below {threshold}."
    return table(["SKU", "Name", "Qty"], rows)


def value_report(inv, by_location=False):
    lines = []
    if by_location:
        for loc in sorted({i.location for i in inv.all()}):
            lines.append(f"{loc:<12}{money(sum(i.value_cents() for i in inv.items_at(loc))):>12}")
    lines.append(f"{'TOTAL':<12}{money(inv.total_value_cents()):>12}")
    return "\n".join(lines)


def _old_value_report(inv):
    return f"{'TOTAL':<12}{money(inv.total_value_cents()):>12}"
