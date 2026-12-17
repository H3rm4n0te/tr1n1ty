#!/usr/bin/env python3
"""activity.py - activity report for a booking system (optimised reference).

Usage:
    python3 activity.py USERS.csv EVENTS.csv [--top N]

Same output as the original, byte for byte. See FORMAT.md.
"""
import argparse
import csv
import heapq
import re
import sys
from collections import Counter, defaultdict
from datetime import date

TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
AMOUNT_RE = re.compile(r"(-?)(\d+)(?:\.(\d{1,2}))?")
_day_cache = {}


def day_ordinal(text):
    """'YYYY-MM-DD' -> date ordinal, or None if not a real date (cached: few distinct days)."""
    try:
        return _day_cache[text]
    except KeyError:
        try:
            v = date(int(text[0:4]), int(text[5:7]), int(text[8:10])).toordinal()
        except ValueError:
            v = None
        _day_cache[text] = v
        return v


def parse_ts(text):
    """-> seconds since 0001-01-01 (int) or None; same validity rules as datetime.strptime."""
    if text is None or not TS_RE.fullmatch(text):
        return None
    d = day_ordinal(text[:10])
    if d is None:
        return None
    h, m, s = int(text[11:13]), int(text[14:16]), int(text[17:19])
    if h > 23 or m > 59 or s > 59:
        return None
    return d * 86400 + h * 3600 + m * 60 + s


def parse_amount(text):
    if text is None:
        return None
    m = AMOUNT_RE.fullmatch(text)
    if not m:
        return None
    sign, whole, frac = m.groups()
    cents = int(whole) * 100 + int((frac or "").ljust(2, "0"))
    return -cents if sign else cents


def fmt_cents(cents):
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def fmt_avg(cents, n):
    return f"{cents / n / 100:.2f}"


def read_rows(path, names):
    """Yield one tuple per data row with the given columns (None if missing), like csv.DictReader."""
    with open(path, encoding="utf-8", newline="") as f:
        rd = csv.reader(f)
        header = next(rd, None)        # like DictReader: the first row is the header, even if blank
        if header is None:
            return
        idx = {}
        for i, h in enumerate(header):
            idx[h] = i                      # duplicate header names: the last one wins, like DictReader
        cols = [idx.get(n) for n in names]
        width = len(header)
        for row in rd:
            if not row:
                continue
            n = len(row)
            # DictReader puts extra fields under key None; missing fields become None
            yield tuple((row[c].strip() if c < n else None) if c is not None and c < width else None
                        for c in cols)


def load_users(path):
    users = {}
    for uid, name, region in read_rows(path, ("user_id", "name", "region")):
        if not uid:
            continue
        users[uid] = (name or "", region or "UNKNOWN")   # last row wins
    return users


def main(argv=None):
    ap = argparse.ArgumentParser(description="Activity report")
    ap.add_argument("users")
    ap.add_argument("events")
    ap.add_argument("--top", type=int, default=25, help="rows in the Top/Tags sections (default 25)")
    args = ap.parse_args(argv)
    if args.top < 0:
        ap.error("--top must be >= 0")
    k = args.top

    users = load_users(args.users)

    # ---- events (tags are NOT stripped by clean() in the original: read raw)
    events = []          # (seq, eid, uid, start_txt, end_txt, t0, t1, cents, tags)
    skipped = 0
    with open(args.events, encoding="utf-8", newline="") as f:
        rows = csv.reader(f)
        header = next(rows, None)
        if header is not None:
            idx = {h: i for i, h in enumerate(header)}
            width = len(header)
            ci = [idx.get(n) for n in ("event_id", "user_id", "start", "end", "amount", "tags")]
            ci = [c if c is not None and c < width else None for c in ci]
            c_eid, c_uid, c_st, c_en, c_am, c_tg = ci
            for row in rows:
                if not row:
                    continue
                n = len(row)
                eid = row[c_eid].strip() if c_eid is not None and c_eid < n else None
                uid = row[c_uid].strip() if c_uid is not None and c_uid < n else None
                st = row[c_st].strip() if c_st is not None and c_st < n else None
                en = row[c_en].strip() if c_en is not None and c_en < n else None
                cents = parse_amount(row[c_am].strip() if c_am is not None and c_am < n else None)
                if not eid or not uid or cents is None:
                    skipped += 1
                    continue
                t0 = parse_ts(st)
                t1 = parse_ts(en)
                if t0 is None or t1 is None or t1 < t0:
                    skipped += 1
                    continue
                raw = row[c_tg] if c_tg is not None and c_tg < n else ""
                tags = []
                if raw:
                    for t in raw.split(";"):
                        t = t.strip().lower()
                        if t and t not in tags:
                            tags.append(t)
                events.append((len(events), eid, uid, st, en, t0, t1, cents, tags))

    out = []
    w = out.append

    # ---- per-user stats
    ustat = {}       # uid -> [n, total, first_txt, last_txt]
    for e in events:
        s = ustat.get(e[2])
        if s is None:
            ustat[e[2]] = [1, e[7], e[3], e[4]]
        else:
            s[0] += 1
            s[1] += e[7]
            if e[3] < s[2]:
                s[2] = e[3]
            if e[4] > s[3]:
                s[3] = e[4]

    # ---- summary
    w("# Activity report\n")
    w(f"users:\t{len(users)}\n")
    w(f"events:\t{len(events)} valid, {skipped} skipped\n")
    w(f"total amount:\t{fmt_cents(sum(e[7] for e in events))}\n")
    if events:
        w(f"span:\t{min(e[3] for e in events)} .. {max(e[4] for e in events)}\n")
    else:
        w("span:\t-\n")

    # ---- regions
    w("\n## Regions\n")
    by_region = defaultdict(list)
    for e in events:
        u = users.get(e[2])
        by_region[u[1] if u else "UNKNOWN"].append(e)
    rows = []
    for r, evs in by_region.items():
        total = sum(e[7] for e in evs)
        points = []
        for e in evs:
            if e[6] > e[5]:                       # zero-length events are never active
                points.append((e[5], 1))
                points.append((e[6], 0))          # ends sort before starts at the same moment
        points.sort()
        cur = best = 0
        best_t = None
        for t, kind in points:
            if kind:
                cur += 1
                if cur > best:
                    best, best_t = cur, t
            else:
                cur -= 1
        peak_at = "-"
        if best:
            for e in evs:
                if e[5] == best_t:
                    peak_at = e[3]
                    break
        rows.append((r, len(evs), total, best, peak_at))
    rows.sort(key=lambda x: x[0])
    rows.sort(key=lambda x: x[2], reverse=True)
    for r, n, total, peak, peak_at in rows:
        w(f"{r}\t{n}\t{fmt_cents(total)}\t{fmt_avg(total, n)}\t{peak}\t{peak_at}\n")

    # ---- top events
    w("\n## Top events\n")
    for rank, e in enumerate(heapq.nsmallest(k, events, key=lambda e: (-e[7], e[1], e[0])), 1):
        w(f"{rank}\t{e[1]}\t{e[2]}\t{fmt_cents(e[7])}\n")

    # ---- top users (only users from the users file that have events)
    w("\n## Top users\n")
    cand = [(uid, s) for uid, s in ustat.items() if uid in users]
    for rank, (uid, s) in enumerate(heapq.nsmallest(k, cand, key=lambda x: (-x[1][1], -x[1][0], x[0])), 1):
        w(f"{rank}\t{uid}\t{users[uid][0]}\t{s[0]}\t{fmt_cents(s[1])}\n")

    # ---- tags
    w("\n## Tags\n")
    counts = Counter()
    for e in events:
        counts.update(e[8])
    for t, n in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:k]:
        w(f"{t}\t{n}\n")

    # ---- days
    w("\n## Days\n")
    if events:
        per_day = defaultdict(lambda: [0, 0])
        for e in events:
            d = per_day[e[5] // 86400]
            d[0] += 1
            d[1] += e[7]
        first, last = min(per_day), max(per_day)
        for o in range(first, last + 1):
            d = per_day.get(o)
            n, total = (d[0], d[1]) if d else (0, 0)
            w(f"{date.fromordinal(o).isoformat()}\t{n}\t{fmt_cents(total)}\n")

    # ---- users
    w("\n## Users\n")
    for uid in sorted(users):
        name, region = users[uid]
        s = ustat.get(uid)
        if s:
            w(f"{uid}\t{name}\t{region}\t{s[0]}\t{fmt_cents(s[1])}\t{s[2]}\t{s[3]}\n")
        else:
            w(f"{uid}\t{name}\t{region}\t0\t0.00\t-\t-\n")

    # ---- events
    w("\n## Events\n")
    for e in sorted(events, key=lambda e: (e[5], e[1])):
        u = users.get(e[2])
        w(f"{e[1]}\t{e[2]}\t{u[0] if u else '?'}\t{e[3]}\t{(e[6] - e[5]) / 60:.1f}\t"
          f"{fmt_cents(e[7])}\t{','.join(e[8])}\n")

    sys.stdout.buffer.write("".join(out).encode("utf-8"))


if __name__ == "__main__":
    main()
