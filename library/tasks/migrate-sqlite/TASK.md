# Task: schema migrations for the Stockroom app (v1 -> v3)

The current directory holds **Stockroom**, a small inventory and orders app: Python 3 package `app/`
(standard library only, `sqlite3`), run as `python3 -m app [--db PATH] COMMAND ...`, with unit tests in
`tests/` (`python3 -m unittest`). Read the existing code first. Its database is **schema version 1**
(`app/schema.py`). Customer databases in the field are at version 1 or 2 (version 2 was produced by an
older migration script that no longer exists). The business now needs **schema version 3**.

Your job:

1. a migration framework with version tracking, `migrate` and `db-version` commands;
2. migrations 1 -> 2 and 2 -> 3 that transform the data exactly as specified below;
3. update the app so every command works on a version 3 database (and only on version 3);
4. `init` creates a new database directly at version 3.

Python 3 standard library only. Keep the package name `app` and the CLI shape. Hidden tests run the CLI
(`python3 -m app --db FILE ...`) on several hidden fixture databases (clean and messy version 1 data,
version 2 data, version 3 data, a newer-than-supported database) and compare the resulting tables row by
row, the command output and exit codes, and the schema. Assume every rule below is tested.

## Version tracking

- Version 2 and 3 databases contain the table `schema_version (version INTEGER NOT NULL)` with exactly
  one row holding the version number.
- A database that has a `products` table but no `schema_version` table is version 1.
- A database with no tables at all is "not initialized": every command except `init` fails with exit
  code 1 and `error: database not initialized (run init): PATH` (as today).

## Commands

`python3 -m app [--db PATH] db-version` prints the version number (e.g. `1`) and exits 0, for any
version, including versions newer than 3.

`python3 -m app [--db PATH] migrate [--to N] [--dry-run]` brings the database to version N (default 3)
by applying the steps 1 -> 2 and 2 -> 3 in order.

- For each step applied it prints `applied migration A -> B`; at the end it prints
  `database is at version V` (V = version after the command). Exit 0.
- Nothing to do (already at the target version): prints only `database is at version V`, exit 0, and
  the database file is not modified at all. Running `migrate` twice is therefore safe.
- `--dry-run`: prints `would apply migration A -> B` for each step that would run, then
  `dry run: no changes made`, exit 0. The database file must not be modified at all.
- `--to N` with N not in 1..3: exit 2, `error: unknown target version N` on stderr, no change.
- `--to N` lower than the current version: exit 5, `error: downgrade from V to N is not supported`, no change.
- Database version newer than 3 (e.g. 5): exit 4, `error: database version 5 is newer than this app
  supports (3)`, no change.
- **Each step runs in its own transaction.** If a step fails, everything that step did is rolled back
  (data and schema: the database is exactly as it was before that step), the remaining steps are not
  run, stdout has only the `applied ...` lines of the steps that succeeded (no `database is at version`
  line), stderr gets
  `error: migration A -> B failed: <reason>`, and the exit code is 3. (So a version 1 database whose
  2 -> 3 step fails ends at version 2, fully migrated to version 2.)

All error messages go to stderr prefixed with `error: ` (the existing `AppError` handling in
`app/cli.py` does this).

## Version 2 schema (target of migration 1 -> 2)

```sql
CREATE TABLE schema_version (version INTEGER NOT NULL);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    stock INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE,
    phone TEXT UNIQUE
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(id),
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'
);
CREATE TABLE order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL
);
```

Data rules for 1 -> 2 (all ids of existing products, orders and order items are kept):

**Money.** Every `REAL` dollar amount becomes integer cents: take the float's shortest decimal
representation (Python `repr()` of the float, e.g. `2.675`, `0.30000000000000004`, `19.999`), and round
it to whole cents with **round half up** (halves away from zero). Examples: `19.999 -> 2000`,
`0.30000000000000004 -> 30`, `2.675 -> 268`, `1.005 -> 101`, `0.125 -> 13`, `10.0 -> 1000`.
(`round(x * 100)` gets several of these wrong.) `products.price -> price_cents`,
`order_items.unit_price -> unit_price_cents`. An order item whose `unit_price` is NULL gets its product's
new `price_cents`.

**Orphans.** Order items whose `order_id` has no order, or whose `product_id` has no product, are
deleted. Orders without items are kept.

**Customers.** The free-text `orders.customer_name/customer_email/customer_phone` columns are replaced by
a `customers` table and `orders.customer_id`. Normalization of an order's raw values:

- name: `" ".join(raw.split())` (Python whitespace rules); NULL counts as `""`.
- email: `raw.strip().lower()` (Python `str.lower`, it must work for non-ASCII letters too); the result is
  NULL if it is empty or does not contain exactly one `@`.
- phone: keep only the ASCII digits `0-9`; if that gives 11 digits starting with `1`, drop the leading
  `1`; the result is NULL unless it is exactly 10 digits.

Process the orders in ascending `id` order, with normalized email `e`, phone `p`, name `n`:

1. If `e` and `p` are both NULL: the order gets `customer_id = NULL` (its name is dropped).
2. Else, if `e` is not NULL and a customer with email `e` exists: use that customer.
3. Else, if `p` is not NULL and a customer with phone `p` exists: use that customer.
4. Else create a new customer (`name = n`, `email = e`, `phone = p`); customer ids are 1, 2, 3, ... in
   creation order.

When an existing customer is used (rules 2 and 3), fill in its missing data from this order:
if its `email` is NULL and `e` is not NULL and no customer has email `e`, set it; if its `phone` is NULL and
`p` is not NULL and no customer has phone `p`, set it; if its `name` is `""` and `n` is not empty, set it.
Never overwrite a non-empty value.

Everything else (`products.sku/name/stock`, `orders.created_at/status`, `order_items.qty`) is copied
unchanged.

## Version 3 schema (target of migration 2 -> 3)

```sql
CREATE TABLE schema_version (version INTEGER NOT NULL);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    qty_on_hand INTEGER NOT NULL DEFAULT 0 CHECK (qty_on_hand >= 0),
    deleted_at TEXT
);
-- customers, orders, order_items: exactly as in version 2
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_order_items_order ON order_items(order_id);
CREATE INDEX idx_audit_entity ON audit_log(entity, entity_id);
```

Data rules for 2 -> 3: `products.stock` is renamed to `qty_on_hand` (values unchanged), `deleted_at` is
NULL for all existing products, all other data is unchanged, and exactly one audit row is written:
`(at = now, entity = 'schema', entity_id = 3, action = 'migrate', detail = '2 -> 3')`.
A version 2 database containing a product with negative stock cannot satisfy the CHECK constraint: the
2 -> 3 step must fail as described above (exit 3, that step fully rolled back).

"now" always means `app.clock.now()` (honors `$APP_NOW`; the hidden tests set it).

The schema of a database created by `init` must be identical to the schema of a migrated database and to
the DDL above: same tables, same column names, declared types, NOT NULL, defaults and primary keys
(column order does not matter), same UNIQUE constraints, foreign keys, CHECK constraint, and the three
named indexes. `init` writes no audit rows. The hidden tests also check that the CHECK constraint is
really enforced.

## The app on version 3

- All app commands (`product`, `stock`, `order`, `report`, and the new `audit`) refuse to run on a
  database whose version is not 3: exit 6, stderr `error: database is at version V; this app needs
  version 3 (run migrate)`. `init`, `migrate` and `db-version` work as described above.
- Output formats of the existing commands stay the same (money is still printed with 2 decimals, e.g.
  `19.50`); only the data source changes. Money must be computed exactly in integer cents.
- Prices typed on the command line (`product add`, `product price`) are parsed exactly: a non-negative
  decimal number with at most 2 decimals (`12`, `12.5`, `12.50`, `0.07`). Anything else, including
  `1.005`, fails with exit 1 and `error: invalid price: TEXT`.
- `order create --name/--email/--phone`: the raw values are normalized with the 1 -> 2 rules and the
  customer is found or created with rules 1-4 above, including the fill-in rule (so orders by the
  same person share one customer).
- `order show` prints `customer: ` + `customer_label(name, email, phone)` of the order's customer
  (`customer: -` when the order has no customer). `order list` uses the same label.
- `report customers` groups by customer: one line per customer that has at least one non-cancelled
  order, `customer_label(name, email, None) + ": N orders, TOTAL"` (orders without customer are left
  out), sorted by total spent descending, then customer id ascending; `--top N` keeps the first N.
- **Soft delete.** `product delete SKU` no longer deletes the row and is allowed even when the product has
  orders: it sets `deleted_at = now` and prints `deleted product SKU` as before. A deleted product is
  treated as unknown by `product list`, `product price`, `product delete`, `stock adjust`,
  `order create` (error `unknown product: SKU`, exit 1) and `report low-stock`, but `order show` and
  `report sales` still include its past sales. `product add` with the SKU of a deleted product fails
  with `error: sku already exists: SKU` (exit 1).
- **Audit log.** Each successful change writes one `audit_log` row (`at` = now) in the same transaction
  as the change (a failed command writes no audit row):

  | command | entity | entity_id | action | detail (example) |
  |---|---|---|---|---|
  | product add | `product` | product id | `create` | `sku=W-1 price=9.99 qty=10` |
  | product price | `product` | product id | `price` | `9.99 -> 10.50` |
  | product delete | `product` | product id | `delete` | `` (empty) |
  | stock adjust | `product` | product id | `stock` | `10 -> 7` |
  | order create | `order` | order id | `create` | `items=2 total=39.48` (items = number of item lines, as printed by `order create`) |
  | order status | `order` | order id | `status` | `open -> paid` |

  New command `python3 -m app audit [--entity E] [--id N]` prints the matching rows in ascending `id`
  order, one per line: `{id} {at} {entity} {entity_id} {action} {detail}` (fields joined by single
  spaces; when detail is empty the line ends after the action, no trailing space).

## Tests

Update the unit tests in `tests/` for the new behavior where needed (money in cents, soft delete,
customers report grouping, `init` at version 3) and add tests for the migrations. Do not delete tests
for behavior that did not change. `python3 -m unittest` must pass at the end. (The hidden grading does
not run your unit tests; it checks the behavior described above.)

Work in the current directory. Put the migration code in `app/migrations/` (a package; one module per
step is a good layout).
