# Task: fix four reported bugs in hallbook

This folder contains `hallbook`, a room-booking, pricing and reporting system for an event venue
(Python package + CLI, standard library only). **Read `README.md` first**: it documents the
conventions and business rules that every module must follow. The README is the specification;
where the code disagrees with it, the code is wrong.

The existing test suite passes (`python3 -m unittest discover -s tests`), but users have reported
the four problems below. Each one has a different root cause in the library code.

## Issues

All commands are run from this folder. Use a fresh data directory, e.g. `D=$(mktemp -d)`, and set
up a room and a customer first:

```
python3 -m hallbook.cli --data $D --now "2026-03-01 09:00" room add HALL-A "Main hall" --capacity 200 --rate 80.00 --cleanup 30
python3 -m hallbook.cli --data $D --now "2026-03-01 09:00" customer add "Ada Lovelace" ada@example.com
```

1. **Evening bookings show up on the wrong day in the revenue report.**
   ```
   python3 -m hallbook.cli --data $D --now "2026-03-01 09:00" book HALL-A C0001 "2026-03-03 20:00" "2026-03-03 22:00"
   python3 -m hallbook.cli --data $D --now "2026-03-01 09:00" report revenue --from 2026-03-03 --to 2026-03-03
   ```
   The report shows 0 bookings and 0.00 for 2026-03-03 and an extra row for 2026-03-04 (a day that
   was not even asked for) with the booking's 160.00.

2. **A cancelled slot cannot be booked again in the same batch.** Our front desk processes changes
   with `batch`. With this file `changes.txt`:
   ```
   book HALL-A C0001 "2026-03-12 10:00" "2026-03-12 12:00"
   cancel B0002
   book HALL-A C0001 "2026-03-12 10:00" "2026-03-12 12:00"
   ```
   (B0002 is the booking created by the first line, because B0001 exists from issue 1),
   `python3 -m hallbook.cli --data $D --now "2026-03-01 09:00" batch changes.txt` books and cancels,
   then fails on line 3 with `room HALL-A is not free: overlaps B0002` (exit code 4), although B0002 is
   cancelled. The same happens through the Python API when one `App` is used for the cancellation and
   the new booking.

3. **The booking list hides the last bookings.** After creating 25 bookings (for example one per
   day in a room), `list` prints `Page 1 of 2 (25 bookings)`, page 2 ends with the 20th booking, and
   `list --page 3` fails with `page 3 does not exist (last page is 2)`. Bookings 21-25 cannot be
   listed at all.

4. **Multi-day events are far too cheap.**
   ```
   python3 -m hallbook.cli --data $D --now "2026-03-01 09:00" quote HALL-A C0001 "2026-03-10 10:00" "2026-03-11 12:00"
   ```
   prints `Room HALL-A, 120 min ... 160.00` and a total of 160.00 for a booking of 26 hours, which
   should be 1560 minutes and 2080.00. Bookings created this way are stored with the wrong price.

## What to do

1. Find and fix the **root cause** of each issue in the library code (`hallbook/`). Fix the cause in
   general, not just the exact reproduction above: every rule in `README.md` must hold for all inputs.
   Do not change documented behaviour that is not part of these issues.
2. Do not edit or delete the existing tests in `tests/`.
3. Add regression tests in a new file `tests/test_regressions.py`: at least 4 tests, at least one per
   issue, that fail on the original code and pass after your fix.
4. All tests must pass: `python3 -m unittest discover -s tests`. Use only the Python standard library.
5. Finish with a short report: for each issue, the root cause (file and function) and how you fixed it.
