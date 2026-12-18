# Task: fix a billing bug

This folder contains `ledger`, a small invoicing library (read `README.md` first).

A customer reports that **invoice totals are sometimes off by one cent**. One existing test already
fails: `python3 -m unittest discover -s tests` shows `test_three_items` failing.

Do this:
1. Find and fix the root cause(s) of the off-by-one-cent errors in the library code. There may be more
   than one; check the whole library against the rules in `README.md`, not only the failing test.
2. Do not edit or delete the existing tests in `tests/test_invoice.py`.
3. Add regression tests for every bug you fix, in a new file `tests/test_regressions.py`.
4. All tests must pass. Use only the Python standard library.
5. Finish with a short report: each bug, its root cause (file and function), and how you fixed it.
