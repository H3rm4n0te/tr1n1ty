# Task: add warehouse locations

This folder contains `inventory`, a small stock-keeping app (read `README.md` and the code first).
Add a **warehouse location** to every item. Requirements:

1. `Item` gets a new field `location` (string). Default: `"UNASSIGNED"`.
2. A valid location is one capital letter, a dash and two digits (for example `A-03`, `C-12`), or exactly
   `UNASSIGNED`. Anything else raises `InventoryError` (on add, on move, and when loading a file).
3. Old data files without a `location` key must still load (items get `UNASSIGNED`). Saving writes
   `location` for every item.
4. `Inventory.add(sku, name, qty, price_cents, location="UNASSIGNED")` accepts the location.
   New methods: `Inventory.move(sku, location)` changes an item's location and returns the item;
   `Inventory.items_at(location)` returns the items at that location, in the same order as `all()`.
5. CLI:
   - `add SKU NAME QTY PRICE --location A-03` (option is optional; default `UNASSIGNED`)
   - new command `move SKU LOCATION` prints `SKU-1 moved to A-03` and saves
   - `list` shows a `Location` column (last column); `list --location A-03` shows only items there
   - `report value --by-location` prints one line per location that has items, sorted by location name,
     each `<location> <total value>` (value with 2 decimals, same layout as the existing TOTAL line),
     followed by the usual `TOTAL` line.
   - Invalid locations print `error: ...` to stderr and exit with code 1 (no traceback).
6. Keep all existing behaviour and tests working. Add tests for the new feature in `tests/test_location.py`.
7. Update `README.md` with the new commands. Python standard library only.
