"""Management reports. All of them work on local calendar days (README.md "Reports")."""
from . import money, timeutil


def revenue_by_day(bookings, first_day, last_day):
    """Revenue per local day for bookings *starting* on each day in ``[first_day, last_day]``.

    Returns one row per day in the range (days without bookings included, in date order)::

        {"day": date, "bookings": n_confirmed, "cancelled": n_cancelled, "revenue_cents": int}

    Revenue is the retained amount: full price for confirmed bookings, price minus refund
    for cancelled ones.
    """
    start, end = timeutil.local_range(first_day, last_day)
    rows = {day: {"day": day, "bookings": 0, "cancelled": 0, "revenue_cents": 0}
            for day in timeutil.iter_days(first_day, last_day)}
    for b in bookings:
        if not (start <= b.start < end):
            continue
        day = timeutil.local_date(b.start)
        row = rows.setdefault(day, {"day": day, "bookings": 0, "cancelled": 0, "revenue_cents": 0})
        if b.is_confirmed:
            row["bookings"] += 1
        else:
            row["cancelled"] += 1
        row["revenue_cents"] += b.retained_cents
    return [rows[d] for d in sorted(rows)]


def utilization(rooms, bookings, first_day, last_day):
    """Share of the time each active room was occupied by confirmed bookings.

    Booked minutes are the parts of bookings (without cleanup) that fall inside the local
    day range; available minutes are 24 h per day. Percentages are basis points, rounded
    half-up. Rows are sorted by room id.
    """
    start, end = timeutil.local_range(first_day, last_day)
    available = timeutil.day_count(first_day, last_day) * 24 * 60
    out = []
    for room in sorted(rooms, key=lambda r: r.id):
        if not room.active:
            continue
        booked = sum(timeutil.overlap_minutes(b.start, b.end, start, end)
                     for b in bookings if b.room_id == room.id and b.is_confirmed)
        out.append({"room_id": room.id, "booked_minutes": booked, "available_minutes": available,
                    "utilization_bp": money.div_half_up(booked * 10000, available)})
    return out


def top_customers(customers, bookings, limit=5):
    """Customers by total retained revenue, highest first; ties by customer id."""
    totals = {}
    for b in bookings:
        totals[b.customer_id] = totals.get(b.customer_id, 0) + b.retained_cents
    names = {c.id: c.name for c in customers}
    ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{"customer_id": cid, "name": names.get(cid, "?"), "revenue_cents": cents}
            for cid, cents in ranked[:limit] if cents > 0]


def render_revenue(rows):
    out = [f"{'day':<12}{'bookings':>9}{'cancelled':>10}{'revenue':>12}"]
    for r in rows:
        out.append(f"{r['day'].isoformat():<12}{r['bookings']:>9}{r['cancelled']:>10}"
                   f"{money.format_cents(r['revenue_cents']):>12}")
    total = sum(r["revenue_cents"] for r in rows)
    out.append(f"{'TOTAL':<31}{money.format_cents(total):>12}")
    return "\n".join(out)


def render_utilization(rows):
    out = [f"{'room':<10}{'booked':>9}{'available':>11}{'used':>9}"]
    for r in rows:
        out.append(f"{r['room_id']:<10}{r['booked_minutes']:>9}{r['available_minutes']:>11}"
                   f"{money.format_bp(r['utilization_bp']):>9}")
    return "\n".join(out)


def render_top_customers(rows):
    out = [f"{'#':<4}{'customer':<9}{'name':<28}{'revenue':>12}"]
    for i, r in enumerate(rows, 1):
        out.append(f"{i:<4}{r['customer_id']:<9}{r['name'][:27]:<28}{money.format_cents(r['revenue_cents']):>12}")
    return "\n".join(out)
