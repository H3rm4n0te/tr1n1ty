"""Text output helpers shared by the CLI and the reports."""
from . import money


def customer_label(name, email, phone):
    """'Name <email> phone', leaving out the parts that are missing; '-' when all are missing."""
    parts = []
    if name:
        parts.append(name)
    if email:
        parts.append(f"<{email}>")
    if phone:
        parts.append(phone)
    return " ".join(parts) if parts else "-"


def product_table(products):
    lines = [f"{'SKU':<12} {'NAME':<24} {'PRICE':>9} {'QTY':>5}"]
    for p in products:
        lines.append(f"{p.sku:<12} {p.name[:24]:<24} {money.fmt(p.price):>9} {p.stock:>5}")
    return lines


def order_detail(order):
    lines = [f"order {order.id} ({order.status}) {order.created_at}",
             "customer: " + customer_label(order.customer_name, order.customer_email, order.customer_phone)]
    for i in order.items:
        lines.append(f"  {i.sku:<12} {i.name[:24]:<24} {i.qty:>3} x {money.fmt(i.unit_price):>8} = "
                     f"{money.fmt(i.line_total):>9}")
    lines.append(f"total: {money.fmt(order.total)}")
    return lines


def order_line(order):
    who = customer_label(order.customer_name, order.customer_email, order.customer_phone)
    return f"#{order.id:<5} {order.created_at} {order.status:<9} {money.fmt(order.total):>9}  {who}"
