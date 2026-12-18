# activity.py: input and report format

    python3 activity.py USERS.csv EVENTS.csv [--top N]

`--top N` (default 25, must be >= 0) sets how many rows the Top events, Top users and Tags
sections show. The report goes to stdout as UTF-8 with `\n` line endings. Fields in a report line
are separated by one TAB.

## Input

Both files are UTF-8 CSV (Python `csv` module, default dialect) with a header row; columns are found
by header name, extra columns are ignored, blank lines are ignored, a missing column or a short row
gives an empty value. A file may be empty or contain only the header. All values are stripped of
surrounding whitespace (Python `str.strip()`), except that the tags column is split first (see below).

**users.csv**: `user_id,name,region`
- Rows with an empty `user_id` are ignored.
- A `user_id` may appear more than once: the **last** row for that id wins (name and region).
- An empty region becomes `UNKNOWN`.

**events.csv**: `event_id,user_id,start,end,amount,tags`
- `start`/`end`: exactly `YYYY-MM-DDTHH:MM:SS` (zero-padded, no time zone) and a real date/time.
- `amount`: optional `-`, digits, optionally `.` and 1 or 2 digits (`12`, `12.5`, `-0.25`).
  Amounts are exact (integer cents internally).
- A row is **skipped** (and counted as skipped) if `event_id` or `user_id` is empty, the amount is
  invalid, either timestamp is invalid, or `end` is before `start`. `end == start` is valid
  (a zero-length event).
- `event_id` is not unique: every valid row is a separate event.
- `tags`: split on `;`, each part stripped and lower-cased with `str.lower()`, empty parts dropped,
  duplicates inside one event dropped (first occurrence kept, original order).
- An event whose `user_id` is not in users.csv belongs to region `UNKNOWN` and has name `?`.

## Report

Amounts are printed with exactly 2 decimals (`-3.50`). Sections, in this order, each preceded by an
empty line and a `## Title` line (except the first):

1. `# Activity report`, then
   `users:<TAB><number of distinct user ids>`,
   `events:<TAB><valid> valid, <skipped> skipped`,
   `total amount:<TAB><sum of all valid amounts>`,
   `span:<TAB><earliest start> .. <latest end>` (`span:<TAB>-` if there are no valid events).
2. `## Regions`: one line per region that has events:
   `region, events, total, average, peak, peak_at`.
   `average` = total / events, printed as `f"{total_cents / n / 100:.2f}"`.
   `peak` = the largest number of that region's events active at the same moment (an event is active
   at time t if `start <= t < end`, so zero-length events are never active and an event ending at t
   does not overlap one starting at t); `peak_at` = the earliest moment at which that peak is
   reached (it is always some event's start), or `-` if peak is 0.
   Order: total descending, then region name ascending.
3. `## Top events`: top N events: `rank, event_id, user_id, amount`. Order: amount descending, then
   event_id ascending (string order), then input order. Rank is 1, 2, 3, ... (no shared ranks).
4. `## Top users`: top N users from users.csv that have at least one event:
   `rank, user_id, name, events, total`. Order: total descending, then number of events descending,
   then user_id ascending.
5. `## Tags`: top N tags: `tag, number of events with that tag`. Order: count descending, then tag
   ascending.
6. `## Days`: one line per calendar day from the day of the earliest start to the day of the latest
   start, including days without events: `YYYY-MM-DD, events starting that day, their total`.
   No lines if there are no events.
7. `## Users`: every user id in users.csv, ordered by user_id ascending (string order):
   `user_id, name, region, events, total, first start, last end` (`-` and `-` if no events).
8. `## Events`: every valid event: `event_id, user_id, name, start, minutes, amount, tags`.
   `minutes` = duration in seconds / 60 printed as `f"{seconds / 60:.1f}"`; tags joined with `,`.
   Order: start ascending, then event_id ascending, then input order.

"String order" / "ascending" means Python's default `str` comparison (by code point).
`sample/expected.txt` is the report for `sample/users.csv` + `sample/events.csv`.
