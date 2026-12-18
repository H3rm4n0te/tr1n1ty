# Task: Billing app - database schema v1 -> v3 and the bugs that come with it

The current directory is **Billing**, a small invoicing app for a shop (Elixir 1.20, Ecto 3.15,
PostgreSQL 18). It has customers, invoices, invoice line items and payments:

    mix.exs, mix.lock, deps/           Ecto, Ecto SQL, Postgrex, Jason (vendored: there is no network)
    config/                            Repo configuration (unix socket from environment variables)
    lib/billing/*.ex                   schemas (Customer, Invoice, LineItem, Payment) and contexts
                                       (Customers, Invoices, Payments, Reports, Money)
    priv/repo/migrations/              the existing migrations = schema v1
    test/                              ExUnit tests; test/support/test_db.ex has database helpers
    scripts/test.sh                    runs the tests against a throwaway PostgreSQL cluster

The production database is at **schema v1** and contains years of messy data. Your job:

1. Write the Ecto migrations that take a v1 database to **v2** and then to **v3**, transforming
   the existing rows exactly as specified below.
2. Update the schemas, changesets and context functions so that the app works on a **v3**
   database and does exactly what the "App behaviour (v3)" section says. Some of the current code
   is buggy (see "Bug reports"); find and fix the root causes.

Work in the current directory. Do not add dependencies.

## Running the tests

`scripts/test.sh` (any `mix test` arguments are passed through, e.g. `scripts/test.sh test/billing/migration_test.exs`)
creates a temporary PostgreSQL cluster (unix socket only, trust auth, server time zone UTC),
creates the database `billing`, runs `mix test`, and removes the cluster afterwards. Use it; do not
start PostgreSQL any other way. The tools are in `~/.local/bin` (the script puts it first on PATH).
There is no network: everything you need is in `deps/`. The visible tests in `test/` currently fail;
they are examples, not the full grading.

## How your work is graded

The grader copies your directory, **replaces** `mix.exs`, `mix.lock`, `deps/`, `config/`, `scripts/`
and `test/` with the originals plus hidden tests, starts a fresh cluster like `scripts/test.sh`
does and runs the hidden ExUnit tests (async: false, each test has a time limit). It also restores the four v1 migration files. So only your
`lib/` and the rest of `priv/` count. If the project does not compile, the score is 0.

The hidden tests use the helpers in `test/support/test_db.ex` (`reset!`, `migrate!`, `rollback!`,
...). They:

- migrate an empty database to v1, insert a **messy v1 data set** with SQL, migrate to v2 and to v3
  and compare tables row by row with the expected data;
- roll v3 back to v2 and compare schema and data with what v2 was;
- check columns, constraints and indexes by name, and insert bad rows with SQL to see that the
  database rejects them;
- call the context functions on v3 databases (data inserted with SQL) and compare results exactly;
- run operations **concurrently** (25 processes at once, pool of 10 connections) and check that
  the data stays consistent;
- count the queries some functions send to the database (Ecto telemetry events).

Points: v2 migration 6, v3 migration 4, rollback + fresh database 1.5, app behaviour 8.5 (20 total).

## Schema versions = migration version ranges

- v1 = the four existing migrations (`20250101000001` .. `20250101000004`). Do not change them.
- v2 = v1 plus every migration with a version from `20260101000000` to `20260101235959`.
- v3 = v2 plus every migration with a version from `20260301000000` to `20260301235959`.

Put your migrations in `priv/repo/migrations/` with versions in these ranges (one file per
version step or several, as you like). The tests do
`Ecto.Migrator.run(Repo, path, :up, to: 20260101235959)` for v2,
`... :up, to: 20260301235959` for v3, and `... :down, to: 20260301000000` to roll back to v2.

General rules for both steps:
- Each step must work on an empty database too (fresh install: empty -> v1 -> v2 -> v3).
- Migrations never change `inserted_at` / `updated_at` and never change ids.
- v1 -> v2 does **not** have to be reversible. v2 -> v3 **must** be reversible: rolling back all
  v3 migrations gives exactly the v2 schema (same columns with the same types, nullability and
  defaults, same constraints, same indexes) and exactly the v2 data.

## v1 data (what can be in a v1 database)

See the v1 migrations. In addition:
- `customers.email` may have surrounding whitespace and any upper/lower case. Several customer rows
  can have the same e-mail address once trimmed and lowercased (duplicates of one customer).
- `invoices.status` is one of `draft`, `sent`, `paid`, `void`, `cancelled`, `canceled`, in any
  upper/lower case, possibly with surrounding whitespace. `invoices.number` values are unique.
  `invoices.total` is a stale cached value; ignore it.
- `line_items.quantity` can be 0 or negative (junk lines). `line_items.unit_price` (euros, as a
  float) has at most 3 decimal places and can be negative (discount lines).
- `payments.amount` (euros, float) is at least 0.01 and has at most 3 decimal places.
  `payments.paid_at` is the **shop's local wall-clock time in Europe/Berlin** (no time zone stored);
  the data contains no local times that are ambiguous or skipped by daylight-saving changes.
  The payments of an invoice never add up to more than the invoice's v2 `total_cents`.

**Money conversion rule** (used for all euro -> cents conversions): take the amount as the decimal
number it is written as (at most 3 decimal places), multiply by 100 and round to an integer, halves
away from zero. Examples: `2.675 -> 268`, `1.005 -> 101`, `0.29 -> 29`, `-0.125 -> -13`,
`0.015 -> 2`, `19.99 -> 1999`. (Careful: these are floats; `2.675 * 100` in float arithmetic is
`267.49999999999997`.)

## v2 (migration v1 -> v2)

Data:
1. `customers.email` := trimmed and lowercased. Customers with the same resulting e-mail are
   merged: the row with the smallest id is kept (with its own name), every invoice of the other
   rows is moved to it, and the other rows are deleted.
2. `invoices.status` := trimmed and lowercased; `sent` becomes `open`; `cancelled` and `canceled`
   become `void`. v2 statuses: `draft`, `open`, `paid`, `void`.
3. Line items with `quantity <= 0` are deleted. `line_items.unit_price` is replaced by
   `unit_price_cents` (money conversion rule).
4. `invoices.total` is replaced by `total_cents` = sum of `quantity * unit_price_cents` over the
   invoice's (remaining) line items, 0 if it has none.
5. `payments.amount` is replaced by `amount_cents` (money conversion rule).

Schema (in addition to v1; the columns `total`, `unit_price`, `amount` no longer exist):
- `invoices.total_cents bigint NOT NULL DEFAULT 0`
- `line_items.unit_price_cents bigint NOT NULL`
- `payments.amount_cents bigint NOT NULL`
- unique index `customers_email_index` on `customers (email)`
- unique index `invoices_number_index` on `invoices (number)`
- check constraint `invoices_status_must_be_valid`: status is one of the four v2 statuses

## v3 (migration v2 -> v3, reversible)

Data:
1. `payments.paid_at` is converted from Europe/Berlin local time to **UTC** (same column, still
   `timestamp(0) without time zone`; in Ecto it becomes a `:utc_datetime` field). Mind daylight
   saving time: Berlin is UTC+1 in winter and UTC+2 in summer.
2. New `invoices.paid_cents` = sum of the invoice's `payments.amount_cents` (0 if none).
3. New `line_items.position` = 1, 2, 3, ... within each invoice, in order of line item id.

Schema (in addition to v2):
- `invoices.paid_cents bigint NOT NULL DEFAULT 0`
- `line_items.position integer NOT NULL`
- unique index `line_items_invoice_id_position_index` on `line_items (invoice_id, position)`
- index `invoices_customer_id_issued_on_index` on `invoices (customer_id, issued_on)`
- check constraint `line_items_quantity_must_be_positive`: `quantity > 0`
- check constraint `payments_amount_must_be_positive`: `amount_cents > 0`
- check constraint `invoices_paid_cents_within_total`: `paid_cents >= 0 AND paid_cents <= total_cents`
- the foreign key `line_items_invoice_id_fkey` (line_items.invoice_id -> invoices.id) becomes
  `ON DELETE CASCADE` (same name); the other foreign keys stay as they are.

## App behaviour (v3)

All money values are **integer cents** (Elixir integers, never floats or `Decimal`s).
Changeset errors use Ecto's standard messages: `"can't be blank"`, `"has invalid format"`,
`"has already been taken"`, `"must be greater than 0"`, `"is invalid"`, `"does not exist"`.
Functions that write several rows must be **atomic** (all or nothing) and correct when called
concurrently. They must never raise for the error cases listed here.

Schemas: `Invoice` has fields `total_cents` and `paid_cents` (no `total`); `LineItem` has
`position` and `unit_price_cents` (no `unit_price`); `Payment` has `amount_cents` (no `amount`) and
`paid_at` as `:utc_datetime`. Invoice statuses are `draft`, `open`, `paid`, `void`.

### `Billing.Customers.create_customer(attrs)`
`{:ok, %Customer{}}` or `{:error, changeset}`. `name` and `email` are required; the e-mail is
trimmed and lowercased before it is validated and stored, and must match `^[^@\s]+@[^@\s]+$`. An
e-mail that already exists (after normalizing) gives `{:error, changeset}` with
`email: "has already been taken"` (not an exception).

### `Billing.Invoices`
- `create_invoice(customer_id, attrs, lines)`: `attrs` has `:number`, `:issued_on`, optional
  `:due_on`, optional `:currency` (default `"EUR"`); `lines` is a list of maps with
  `:description`, `:quantity`, `:unit_price_cents`. Creates a `draft` invoice and its line items
  with positions 1..n in list order, and `total_cents` = sum of quantity * unit_price_cents.
  Returns `{:ok, invoice}` with `line_items` preloaded in position order. On any error nothing is
  stored and it returns `{:error, changeset}`: the invoice changeset for invoice errors (for example
  `number: "has already been taken"`, `customer_id: "does not exist"` when there is no such
  customer), or the changeset of the first invalid line (for example
  `quantity: "must be greater than 0"`, `description: "can't be blank"`).
- `add_line_item(invoice_id, attrs)` (attrs as one line above): appends the line at position
  max + 1 and adds its amount to `total_cents`. `{:ok, %LineItem{}}`, `{:error, :not_found}`,
  `{:error, :not_draft}` (invoice is not a draft) or `{:error, changeset}`. Concurrent calls on
  the same invoice must all succeed, with positions 1..n without gaps or duplicates and a correct
  total.
- `issue_invoice(invoice_id)`: draft -> `open`. `{:ok, invoice}`, `{:error, :not_found}`,
  `{:error, :not_draft}`, or `{:error, :empty}` when `total_cents <= 0`.
- `delete_invoice(invoice_id)`: deletes a draft invoice together with its line items; `:ok`,
  `{:error, :not_found}` or `{:error, :not_draft}`.
- `overdue_invoices(today)`: the `open` invoices whose `due_on` is **before** `today` (invoices
  without a due date are never overdue), sorted by `due_on`, then `number`, with `customer` and
  `line_items` (in position order) preloaded. It must send **at most 3 queries** to the database,
  however many invoices there are.

### `Billing.Payments`
- `record_payment(invoice_id, amount_cents, method, paid_at \\ DateTime.utc_now())`: `paid_at`
  is a UTC `DateTime`, stored truncated to seconds. Checks, in this order:
  no such invoice -> `{:error, :not_found}`; invalid payment (amount not > 0, method not one of
  `card`, `transfer`, `cash`) -> `{:error, changeset}` with the error on `amount_cents` or
  `method`; invoice not `open` ->
  `{:error, :not_open}`; `paid_cents + amount_cents > total_cents` -> `{:error, :overpayment}`.
  Otherwise it stores the payment, adds the amount to the invoice's `paid_cents`, sets the status
  to `paid` when `paid_cents` reaches `total_cents`, and returns `{:ok, %Payment{}}`. Many
  concurrent payments on one invoice must never overpay it and never lose an update.
- `daily_takings(date)`: map `method => cents` summing the payments whose `paid_at` falls on
  `date` in **Europe/Berlin local time** (the shop's business day). Only methods with payments
  that day appear; `%{}` if none.

### `Billing.Reports`
- `aging(as_of)`: outstanding cents (`total_cents - paid_cents`) of all `open` invoices, in a map
  with exactly the keys `"current"`, `"1-30"`, `"31-60"`, `"61+"` (0 when empty). Days overdue =
  `as_of - due_on` in days; no due date or days <= 0 -> `"current"`; 1..30 -> `"1-30"`;
  31..60 -> `"31-60"`; more -> `"61+"`.
- `customer_balances()`: one map `%{customer_id: id, name: name, outstanding_cents: cents}` for
  **every** customer (0 if nothing outstanding), outstanding = sum over the customer's `open`
  invoices of `total_cents - paid_cents`; sorted by outstanding descending, then name, then id.

### `Billing.Money.format(cents, currency)`
Two decimals, comma thousands separators, sign in front: `format(123456, "EUR") == "1,234.56 EUR"`,
`format(-5, "EUR") == "-0.05 EUR"`, `format(0, "USD") == "0.00 USD"`,
`format(-100000000, "USD") == "-1,000,000.00 USD"`.

## Bug reports (from the v1 app; they must be gone in v3)

1. "Two customers with the same e-mail in different case were created; on v2 a duplicate e-mail
   crashes the request with `Ecto.ConstraintError` instead of showing a form error."
2. "Creating an invoice with an invalid line left a half-created invoice behind."
3. "Two clerks added lines to the same draft at the same time; one line went missing from the
   total."
4. "Two card terminals booked payments for the same invoice at the same time and it ended up
   overpaid."
5. "The reminder job is slow with many invoices (one query per invoice) and reminds customers on
   the due date itself."
6. "The aging report counts payments twice when an invoice has several line items, puts a 30-day
   overdue invoice into the wrong bucket, and the balance report leaves out customers that owe
   nothing."
7. "`Money.format` prints `-123.45` as `-,123.45` and drops the minus sign of `-0.05`."
