#!/usr/bin/env python3
"""gen_data.py - generate test input for activity.py.

    python3 gen_data.py --size small|medium|large [--seed N] [--out DIR]

Writes DIR/users.csv and DIR/events.csv (default DIR: data/<size>). The data contains
the awkward cases the real exports have: duplicate ids, unknown users, invalid rows,
unicode names and tags, zero-length events and many ties.
"""
import argparse
import csv
import os
import random
from datetime import datetime, timedelta

SIZES = {  # users, events, days, tag vocabulary
    "small": (30, 150, 4, 25),
    "medium": (1500, 8000, 30, 600),
    "large": (10000, 40000, 150, 2500),
}
REGIONS = ["north", "south", "east", "west", "central", "Île-de-France", "Zürich", "東京", " Nord-Ost ", ""]
REGION_WEIGHTS = [40, 15, 10, 8, 6, 6, 5, 3, 4, 3]
FIRST = ["Ana", "Björn", "Chloé", "Dmitri", "Eve", "François", "Gül", "Hana", "Ivan", "Jürgen",
         "Kenji", "Łukasz", "María", "Nils", "Olúfẹ́mi", "Priya", "Quinn", "Renée", "Søren", "Tomás",
         "Uma", "Văn", "Wei", "Xóchitl", "Yusuf", "Zoë", "李", "Ἀλέξανδρος"]
LAST = ["Smith", "Müller", "García", "Nguyễn", "O'Brien", "Kowalski", "Øster", "Šimek", "Dubois",
        "Yılmaz", "Tanaka", "Ivanova", "Silva", "Chen", "Begum", "Rossi", "van Dijk", "Straße"]
SPECIAL_TAGS = ["Straße", "STRASSE", "Café", "CAFÉ", "İzmir", "über", "ÜBER", "naïve", "🎉party",
                "Ωmega", "東京", "ﬁle", "Σίσυφος", "VIP", "vip ", " Vip"]


def make_tags(rng, vocab):
    out = []
    for _ in range(rng.choice([0, 1, 1, 2, 2, 3, 4])):
        if rng.random() < 0.08:
            t = rng.choice(SPECIAL_TAGS)
        else:
            t = vocab[min(int(rng.paretovariate(0.5)) - 1, len(vocab) - 1)]
            if rng.random() < 0.2:
                t = t.upper()
            elif rng.random() < 0.2:
                t = t.title()
        if rng.random() < 0.1:
            t = "  " + t + " "
        out.append(t)
    if out and rng.random() < 0.05:
        out.append(out[0])          # duplicate tag inside one event
    if rng.random() < 0.05:
        out.append("")              # empty entry
    return ";".join(out)


def amount_text(rng):
    r = rng.random()
    if r < 0.3:
        cents = rng.choice([500, 1000, 1250, 1999, 2500, 5000, 9999, 10000])   # ties
    elif r < 0.95:
        cents = rng.randint(1, 250000)
    else:
        cents = -rng.randint(1, 20000)                                       # refunds
    sign = "-" if cents < 0 else ""
    c = abs(cents)
    style = rng.random()
    if c % 100 == 0 and style < 0.5:
        return f"{sign}{c // 100}"
    if c % 10 == 0 and style < 0.7:
        return f"{sign}{c // 100}.{(c % 100) // 10}"
    return f"{sign}{c // 100}.{c % 100:02d}"


def bad_row(rng, n, uid):
    kind = rng.randrange(7)
    good = ("2025-03-02T10:00:00", "2025-03-02T11:00:00")
    if kind == 0:
        return [f"e{n}", uid, "2025-02-30T10:00:00", good[1], "10", ""]
    if kind == 1:
        return [f"e{n}", uid, "2025-3-2T10:00:00", good[1], "10", ""]
    if kind == 2:
        return [f"e{n}", uid, good[0], good[1], "1.234", "x"]
    if kind == 3:
        return [f"e{n}", uid, good[0], good[1], "abc", ""]
    if kind == 4:
        return [f"e{n}", uid, good[1], good[0], "10", ""]          # ends before it starts
    if kind == 5:
        return [f"e{n}", "", good[0], good[1], "10", ""]
    return [f"e{n}", uid, good[0] + "Z", good[1], "10", ""]


def generate(size, seed, out):
    n_users, n_events, n_days, n_vocab = SIZES[size]
    rng = random.Random(seed)
    os.makedirs(out, exist_ok=True)
    vocab = sorted({"".join(rng.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(rng.randint(3, 9)))
                    for _ in range(n_vocab)})
    rng.shuffle(vocab)

    ids = []
    with open(os.path.join(out, "users.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["user_id", "name", "region"])
        for i in range(n_users):
            if ids and rng.random() < 0.03:
                uid = rng.choice(ids)                                # duplicate id: last row wins
            else:
                uid = f"u{rng.randint(1, n_users * 20)}"
                ids.append(uid)
            name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            shown = f" {uid} " if rng.random() < 0.05 else uid
            w.writerow([shown, name, rng.choices(REGIONS, REGION_WEIGHTS)[0]])
        if rng.random() < 0.5:
            w.writerow(["", "No Id", "north"])

    base = datetime(2025, 3, 1)
    eids = []
    with open(os.path.join(out, "events.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["event_id", "user_id", "start", "end", "amount", "tags"])
        for n in range(1, n_events + 1):
            uid = rng.choice(ids) if rng.random() < 0.96 else f"u{rng.randint(1, n_users * 20)}x"
            if rng.random() < 0.01:
                w.writerow(bad_row(rng, n, uid))
                continue
            if eids and rng.random() < 0.01:
                eid = rng.choice(eids)                               # duplicate event id
            else:
                eid = f"e{n}"
                eids.append(eid)
            start = base + timedelta(seconds=15 * rng.randrange(n_days * 86400 // 15))
            dur = 0 if rng.random() < 0.03 else 15 * rng.randint(1, 4 * 240)
            end = start + timedelta(seconds=dur)
            w.writerow([eid, uid, start.isoformat(), end.isoformat(), amount_text(rng), make_tags(rng, vocab)])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", choices=sorted(SIZES), default="small")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out")
    a = ap.parse_args()
    out = a.out or os.path.join("data", a.size)
    generate(a.size, a.seed, out)
    print(f"wrote {out}/users.csv and {out}/events.csv")


if __name__ == "__main__":
    main()
