#!/usr/bin/env python3
"""activity.py - activity report for a booking system.

Usage:
    python3 activity.py USERS.csv EVENTS.csv [--top N]

Reads a users file and an events file (CSV, UTF-8, with a header row) and prints
a plain-text report to stdout (UTF-8, "\\n" line endings). The exact input rules and
report layout are documented in FORMAT.md.
"""
import argparse
import csv
import re
import sys
from datetime import date, datetime, timedelta


# ---------------------------------------------------------------- parsing

def parse_ts(text):
    """'YYYY-MM-DDTHH:MM:SS' -> datetime, or None if not a valid timestamp."""
    pattern = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
    if text is None or not pattern.fullmatch(text):
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None


def parse_amount(text):
    """'12', '-3.5', '0.25' -> integer cents, or None if invalid."""
    pattern = re.compile(r"(-?)(\d+)(?:\.(\d{1,2}))?")
    if text is None:
        return None
    m = pattern.fullmatch(text)
    if not m:
        return None
    sign, whole, frac = m.groups()
    frac = (frac or "").ljust(2, "0")
    cents = int(whole) * 100 + int(frac)
    return -cents if sign else cents


def fmt_cents(cents):
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def fmt_avg(cents, n):
    return f"{cents / n / 100:.2f}"


def clean(value):
    return value.strip() if value is not None else None


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_users(path):
    """Returns a list of user dicts in file order (duplicates kept; last one wins on lookup)."""
    users = []
    for row in read_rows(path):
        uid = clean(row.get("user_id"))
        if not uid:
            continue
        name = clean(row.get("name")) or ""
        region = clean(row.get("region")) or ""
        if not region:
            region = "UNKNOWN"
        users.append({"user_id": uid, "name": name, "region": region})
    return users


def load_events(path):
    """Returns (valid events in file order, number of skipped rows)."""
    events = []
    skipped = 0
    for row in read_rows(path):
        eid = clean(row.get("event_id"))
        uid = clean(row.get("user_id"))
        start = clean(row.get("start"))
        end = clean(row.get("end"))
        amount = parse_amount(clean(row.get("amount")))
        if not eid or not uid or amount is None:
            skipped += 1
            continue
        if parse_ts(start) is None or parse_ts(end) is None:
            skipped += 1
            continue
        if parse_ts(end) < parse_ts(start):
            skipped += 1
            continue
        tags = []
        for t in (row.get("tags") or "").split(";"):
            t = t.strip().lower()
            if t and t not in tags:
                tags.append(t)
        events.append({"event_id": eid, "user_id": uid, "start": start, "end": end,
                       "amount": amount, "tags": tags, "seq": len(events)})
    return events, skipped


# ---------------------------------------------------------------- lookups

def find_user(users, uid):
    found = None
    for u in users:
        if u["user_id"] == uid:
            found = u          # keep going: the last matching row wins
    return found


def distinct_users(users):
    ids = []
    for u in users:
        if u["user_id"] not in ids:
            ids.append(u["user_id"])
    return [find_user(users, uid) for uid in ids]


def region_of(users, uid):
    u = find_user(users, uid)
    return u["region"] if u else "UNKNOWN"


def name_of(users, uid):
    u = find_user(users, uid)
    return u["name"] if u else "?"


# ---------------------------------------------------------------- output

class Report:
    """Collects the report text, one section at a time."""

    def __init__(self):
        self.done = ""          # finished sections
        self.section = ""       # section being written

    def line(self, *fields):
        self.section += "\t".join(str(f) for f in fields) + "\n"

    def heading(self, title):
        self.done += self.section
        self.section = "\n## " + title + "\n"

    def text(self):
        return self.done + self.section


# ---------------------------------------------------------------- sections

def summary(rep, users, events, skipped):
    rep.section += "# Activity report\n"
    rep.line("users:", len(distinct_users(users)))
    rep.line("events:", f"{len(events)} valid, {skipped} skipped")
    rep.line("total amount:", fmt_cents(sum(e["amount"] for e in events)))
    if events:
        first = min(events, key=lambda e: parse_ts(e["start"]))["start"]
        last = max(events, key=lambda e: parse_ts(e["end"]))["end"]
        rep.line("span:", f"{first} .. {last}")
    else:
        rep.line("span:", "-")


def peak_concurrency(evs):
    """Max number of events active at the same moment (active: start <= t < end),
    and the earliest start timestamp (as text) at which it is reached."""
    spans = [(parse_ts(e["start"]), parse_ts(e["end"])) for e in evs]
    best, best_at, best_t = 0, None, None
    for i, e in enumerate(evs):
        t = spans[i][0]
        active = 0
        for s, f in spans:
            if s <= t < f:
                active += 1
        if active > best or (active == best and active > 0 and t < best_t):
            best, best_at, best_t = active, e["start"], t
    return best, (best_at if best > 0 else "-")


def regions(rep, users, events):
    rep.heading("Regions")
    names = []
    event_region = []
    for e in events:
        r = region_of(users, e["user_id"])
        event_region.append(r)
        if r not in names:
            names.append(r)
    rows = []
    for r in names:
        evs = [e for i, e in enumerate(events) if event_region[i] == r]
        total = sum(e["amount"] for e in evs)
        peak, peak_at = peak_concurrency(evs)
        rows.append((r, len(evs), total, peak, peak_at))
    rows.sort(key=lambda x: x[0])
    rows.sort(key=lambda x: x[2], reverse=True)
    for r, n, total, peak, peak_at in rows:
        rep.line(r, n, fmt_cents(total), fmt_avg(total, n), peak, peak_at)


def better_event(a, b):
    """True if event a ranks above event b: higher amount, then smaller event_id."""
    if a["amount"] != b["amount"]:
        return a["amount"] > b["amount"]
    return a["event_id"] < b["event_id"]


def top_events(rep, events, k):
    rep.heading("Top events")
    pool = list(events)
    for rank in range(1, k + 1):
        if not pool:
            break
        best_i = 0
        for i in range(1, len(pool)):
            if better_event(pool[i], pool[best_i]):
                best_i = i
        e = pool.pop(best_i)
        rep.line(rank, e["event_id"], e["user_id"], fmt_cents(e["amount"]))


def user_stats(users, events):
    stats = []
    for u in distinct_users(users):
        evs = [e for e in events if e["user_id"] == u["user_id"]]
        total = sum(e["amount"] for e in evs)
        if evs:
            first = min(evs, key=lambda e: parse_ts(e["start"]))["start"]
            last = max(evs, key=lambda e: parse_ts(e["end"]))["end"]
        else:
            first = last = "-"
        stats.append({"user": u, "n": len(evs), "total": total, "first": first, "last": last})
    return stats


def top_users(rep, stats, k):
    rep.heading("Top users")
    pool = [s for s in stats if s["n"] > 0]
    for rank in range(1, k + 1):
        if not pool:
            break
        best_i = 0
        for i in range(1, len(pool)):
            a, b = pool[i], pool[best_i]
            if (a["total"], a["n"]) != (b["total"], b["n"]):
                if (a["total"], a["n"]) > (b["total"], b["n"]):
                    best_i = i
            elif a["user"]["user_id"] < b["user"]["user_id"]:
                best_i = i
        s = pool.pop(best_i)
        rep.line(rank, s["user"]["user_id"], s["user"]["name"], s["n"], fmt_cents(s["total"]))


def tags(rep, events, k):
    rep.heading("Tags")
    seen = []
    for e in events:
        for t in e["tags"]:
            if t not in seen:
                seen.append(t)
    counts = []
    for t in seen:
        n = 0
        for e in events:
            if t in e["tags"]:
                n += 1
        counts.append((t, n))
    counts.sort(key=lambda x: (-x[1], x[0]))
    for t, n in counts[:k]:
        rep.line(t, n)


def days(rep, events):
    rep.heading("Days")
    if not events:
        return
    first = min(parse_ts(e["start"]).date() for e in events)
    last = max(parse_ts(e["start"]).date() for e in events)
    d = first
    while d <= last:
        n = 0
        total = 0
        for e in events:
            if parse_ts(e["start"]).date() == d:
                n += 1
                total += e["amount"]
        rep.line(d.isoformat(), n, fmt_cents(total))
        d += timedelta(days=1)


def users_section(rep, stats):
    rep.heading("Users")
    for s in sorted(stats, key=lambda s: s["user"]["user_id"]):
        u = s["user"]
        rep.line(u["user_id"], u["name"], u["region"], s["n"], fmt_cents(s["total"]), s["first"], s["last"])


def events_section(rep, users, events):
    rep.heading("Events")
    for e in sorted(events, key=lambda e: (parse_ts(e["start"]), e["event_id"])):
        secs = (parse_ts(e["end"]) - parse_ts(e["start"])).total_seconds()
        rep.line(e["event_id"], e["user_id"], name_of(users, e["user_id"]), e["start"],
                 f"{secs / 60:.1f}", fmt_cents(e["amount"]), ",".join(e["tags"]))


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description="Activity report")
    ap.add_argument("users")
    ap.add_argument("events")
    ap.add_argument("--top", type=int, default=25, help="rows in the Top/Tags sections (default 25)")
    args = ap.parse_args(argv)
    if args.top < 0:
        ap.error("--top must be >= 0")

    users = load_users(args.users)
    events, skipped = load_events(args.events)
    stats = user_stats(users, events)

    rep = Report()
    summary(rep, users, events, skipped)
    regions(rep, users, events)
    top_events(rep, events, args.top)
    top_users(rep, stats, args.top)
    tags(rep, events, args.top)
    days(rep, events)
    users_section(rep, stats)
    events_section(rep, users, events)
    sys.stdout.buffer.write(rep.text().encode("utf-8"))


if __name__ == "__main__":
    main()
