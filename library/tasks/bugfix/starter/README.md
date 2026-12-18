# ledger

Tiny invoicing library + CLI.

- Amounts are handled internally as integer cents.
- Line total = quantity x unit price. A line may have a percentage discount.
- Tax is charged on the discounted subtotal, per region (see `ledger/tax.py`).
- All rounding to whole cents is **half-up** (0.5 cent rounds up), as required by our accountant.

Run: `python3 -m ledger.cli invoice.json`
Tests: `python3 -m unittest discover -s tests`
