# hallbook

Room booking, pricing, invoicing and reporting for **Riverside Halls**, a venue with several
rentable rooms. It is a pure-Python (3.10+, standard library only) package with a CLI. Data is
kept in JSON files in a data directory.

```
python3 -m hallbook.cli --data ./data room add HALL-A "Main hall" --capacity 200 --rate 80.00 --cleanup 30
python3 -m hallbook.cli --data ./data customer add "Ada Lovelace" ada@example.com --tier silver
python3 -m hallbook.cli --data ./data book HALL-A C0001 "2026-03-03 18:00" "2026-03-03 22:00" --attendees 120
python3 -m hallbook.cli --data ./data report revenue --from 2026-03-01 --to 2026-03-31
```

Run the tests with `python3 -m unittest discover -s tests`.

## Layout

| module | responsibility |
|---|---|
| `config.py` | every rate, offset and limit (nothing else hard-codes them) |
| `errors.py` | exception classes and their CLI exit codes |
| `timeutil.py` | UTC/local conversion, local-day boundaries, durations |
| `money.py` | cents parsing/formatting, half-up rounding, basis points |
| `models.py` | `Room`, `Customer`, `Promo`, `Booking` and their JSON form |
| `storage.py` | `JsonStore`: one JSON file per collection, atomic writes |
| `repository.py` | typed repositories with a per-process cache |
| `availability.py` | `AvailabilityIndex`: in-memory occupancy of every room |
| `validation.py` | input checks shared by services and CLI |
| `pricing.py` | `PricingEngine` / `Quote` |
| `discounts.py` | promo codes |
| `rooms.py`, `customers.py` | room and customer management |
| `booking_service.py` | create / reschedule bookings |
| `cancellation.py` | cancel bookings, refunds, store credit |
| `invoicing.py` | customer invoices |
| `reports.py` | revenue, utilization, top customers |
| `schedule.py` | front-desk day sheet |
| `search.py` | filtering, sorting and pagination for `list` |
| `export.py` | CSV export |
| `audit.py` | append-only audit log |
| `app.py` | `App`: wires everything together |
| `cli.py` | command-line interface |

## Conventions (all modules must follow these)

### Time
* Every datetime inside the library is a **timezone-aware UTC** `datetime`. Storage uses
  `YYYY-MM-DDTHH:MM:SSZ`.
* The venue runs on a **fixed offset of UTC-05:00** all year (`config.VENUE_UTC_OFFSET_MINUTES`,
  no daylight saving time). Users type and read **local** times (`YYYY-MM-DD HH:MM`).
* Whenever something is attributed to a **day** (reports, invoices, the day sheet, promo validity,
  date filters, weekend surcharge) it is the **venue-local calendar day**. Use
  `timeutil.local_date()`, `timeutil.local_day_bounds()` and `timeutil.local_range()`; never take
  `.date()` or `.weekday()` of a UTC datetime. Example: a booking starting at 20:00 local on
  3 March starts at 01:00 UTC on 4 March, but it belongs to **3 March**.
* Date ranges given by users (`--from`/`--to`) are **inclusive** local days. Internally they become
  the half-open UTC interval `[start of first day, start of the day after the last day)` via
  `timeutil.local_range()`.
* Durations are integer **minutes**, computed with `timeutil.minutes_between()`. Bookings may span
  several days (up to `MAX_BOOKING_MINUTES` = 72 h), so durations must include whole days.

### Intervals
* A booking covers the half-open interval `[start, end)`.
* A confirmed booking **occupies** its room for `[start, end + room.cleanup_minutes)`. A new booking
  `[s, e)` occupies `[s, e + cleanup)` and conflicts with an existing confirmed booking in the same
  room if the two occupied intervals overlap. Touching intervals do not overlap: with 30 min cleanup,
  a booking ending at 12:00 allows the next one to start at 12:30 exactly.
* Cancelled bookings occupy nothing.

### Money
* All amounts are **integer cents**; decimal strings exist only at the edges (`money.parse_amount`,
  `money.format_cents`).
* Percentages are **basis points** (1 bp = 0.01 %, 10000 bp = 100 %).
* Any fraction of a cent is rounded **half-up** (0.5 cent goes up), always via `money.div_half_up`
  (`apply_bp`, `prorate` use it).

### Caches
* Repositories (`repository.py`) cache model objects per process and hand out **copies**. `save()`
  writes through to disk and updates that repository's cache.
* The `AvailabilityIndex` is built once per `App` and is **not** re-read from disk. **Any code that
  creates a booking or changes a booking's room, start, end or status must call
  `app.availability.refresh(booking)` right after saving it.** `refresh` handles every case (new,
  moved, cancelled) and is idempotent.
* Everything in one process should share one `App` (the CLI's `batch` command runs many commands in
  one `App`).

### Ids
* Bookings get `B0001`, `B0002`, ...; customers `C0001`, ... Room ids and promo codes are chosen by
  the user (upper-case).

## Business rules

### Rooms and customers
* A room has an id, name, capacity, hourly rate, cleanup buffer (minutes) and features. Deactivated
  rooms cannot get new bookings; existing bookings stay.
* Changing a room's rate does not change the price of existing bookings.
* Customer tiers: `standard` (0 %), `silver` (5 %), `gold` (10 %) discount. Email addresses are unique
  (case-insensitive). Customers have a store credit balance in cents.

### Bookings
* Start and end must be on a 15-minute boundary (local time), length 30 minutes to 72 hours.
* The start must be in the future (`App.now()`); attendees must not exceed the room capacity.
* The room must be free (see Intervals). The price is fixed at booking time.
* Rescheduling keeps the room, re-checks availability (ignoring the booking itself) and re-prices
  the booking at the room's current rate. The booking's promo code stays attached and is neither
  re-checked nor counted again.

### Pricing
Each step in integer cents, each rounded half-up:
1. **base** = hourly rate x booked minutes / 60 (billed by the exact minute; a 26-hour booking is
   billed 1560 minutes)
2. **weekend surcharge** = 15 % of base if the booking **starts** on a local Saturday or Sunday
3. **tier discount** = the customer's tier percentage of (base + surcharge)
4. **promo discount** = the promo percentage of (base + surcharge - tier discount)
5. **total** = base + surcharge - tier discount - promo discount

Example: rate 80.00, 2 h on a Saturday, silver customer, 10 % promo: base 160.00, surcharge 24.00,
tier 9.20, promo 17.48, total 157.32.

### Promo codes
* A promo has a percentage, an inclusive range of local days on which the booking must **start**, and
  an optional maximum number of uses. Creating a booking with the code uses it once.

### Cancellation
* Notice = whole minutes from now until the booking start (rounded down). Refund of the booking
  price: notice >= 72 h: 100 %; >= 24 h: 50 %; less: 0 % (rounded half-up). A booking that has
  started cannot be cancelled.
* The refund is added to the customer's store credit. The booking keeps its record with status
  `cancelled`, `cancelled_at` and `refund_cents`; its slot becomes free **immediately**, also for
  later commands in the same process.

### Invoices
* Cover the customer's bookings whose start is on a local day in `[--from, --to]`. Confirmed bookings
  at their price; cancelled bookings as a "cancellation fee" for the retained amount (price - refund),
  omitted when it is zero. Lines sorted by start, then booking id.
* Tax 8.25 % is computed once on the subtotal (half-up). Total = subtotal + tax.

### Reports
* **revenue** `--from D1 --to D2`: one row per local day from D1 to D2 inclusive (days without
  bookings show zeros, no other days appear). A booking counts on the local day its **start** falls
  on. Columns: confirmed bookings, cancelled bookings, revenue = retained amount (price for confirmed,
  price - refund for cancelled). Last line is the total.
* **utilization** `--from D1 --to D2`: per active room, minutes of confirmed bookings (without
  cleanup) inside the local day range, divided by 24 h x number of days, in basis points rounded
  half-up.
* **top-customers**: customers by total retained revenue, highest first, ties by customer id.

### Listing and pagination (`list`)
* Filters: room, customer, status, `--from`/`--to` (inclusive local days, on the booking start),
  `--text` (substring of notes, case-insensitive). Sorts: `start` (default), `price` (highest first),
  `created`, `room`; every sort ends with the booking id as tie-break.
* Pages are **1-based**; page size defaults to 10 (max 100). `total_pages` = the number of pages
  needed to show every result, i.e. `ceil(total / page_size)`, minimum 1 (no results = one empty
  page). Every result appears on exactly one page. Asking for a page after the last is an error
  (exit code 2).
* The last line of `list` output is `Page P of N (T bookings)`.

## CLI

```
python3 -m hallbook.cli [--data DIR] [--now "YYYY-MM-DD HH:MM"] COMMAND ...
```
`--data` defaults to `$HALLBOOK_DATA` or `./data`. `--now` fixes the current local time (testing and
back-dating). Exit codes: 0 ok, 2 validation, 3 not found, 4 conflict, 5 policy, 6 storage.

| command | output |
|---|---|
| `room add ID NAME --capacity N --rate AMOUNT [--cleanup MIN] [--feature F]...` | `Added room ID` |
| `room list [--all]`, `room set-rate ID AMOUNT`, `room deactivate ID` | |
| `customer add NAME EMAIL [--tier T]` | `Added customer C0001` |
| `customer list`, `customer set-tier ID TIER` | |
| `promo add CODE PERCENT --from D --to D [--max-uses N]`, `promo list` | |
| `quote ROOM CUSTOMER START END [--promo CODE]` | price breakdown, last line `Total` |
| `book ROOM CUSTOMER START END [--attendees N] [--promo CODE] [--notes TEXT]` | `Booked B0001: ROOM START to END, price 160.00` |
| `cancel BOOKING [--reason TEXT]` | `Cancelled B0001, refund 160.00 (100.00%)` |
| `reschedule BOOKING START END` | `Moved B0001: START to END, price ...` |
| `show BOOKING` | stored fields |
| `list [--room R] [--customer C] [--status S] [--from D] [--to D] [--text T] [--sort K] [--page P] [--page-size N]` | one line per booking, then `Page P of N (T bookings)` |
| `free ROOM DAY` | free gaps of that local day, e.g. `12:30-24:00` |
| `schedule DAY` | day sheet |
| `report revenue --from D --to D [--csv]` | `day bookings cancelled revenue` table + `TOTAL` |
| `report utilization --from D --to D`, `report top-customers [--limit N]` | |
| `invoice CUSTOMER --from D --to D [--json]` | |
| `export FILE` | CSV of all bookings (local times) |
| `batch FILE` | runs one command per line in one process; `#` comments; stops at the first error |

## Python API

```python
from hallbook.app import App
from hallbook import timeutil, reports, search, invoicing

app = App("data", now=timeutil.parse_local("2026-03-01 09:00"))   # fixed clock
app.room_service.add("HALL-A", "Main hall", 200, "80.00", cleanup_minutes=30)
c = app.customer_service.add("Ada", "ada@example.com")
b = app.booking_service.create("HALL-A", c.id, timeutil.parse_local("2026-03-03 18:00"),
                               timeutil.parse_local("2026-03-03 22:00"), attendees=50)
app.cancellation_service.cancel(b.id)
rows = reports.revenue_by_day(app.bookings.all(), first_day, last_day)
page = search.search(app.bookings.all(), search.BookingFilter(room_id="HALL-A"), page=2)
inv = invoicing.build_invoice(app, c.id, first_day, last_day)
```
