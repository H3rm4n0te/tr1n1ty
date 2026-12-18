# Task: refactor the shop reports

`reports.py` works, but the three report functions copy-paste the same CSV reading, date parsing,
amount parsing and table rendering. Refactor it. **Behaviour must not change at all**: every command
must print exactly the same stdout and stderr (including warnings, spacing, rounding and exit codes)
as before, for any input file, not only the sample data.

Required structure:
1. A package `shopreport/` containing at least:
   - `shopreport/parsing.py` with `parse_date(text)` (returns a `datetime.date`, or `None` if the text
     is not a valid `YYYY-MM-DD` or `DD/MM/YYYY` date; surrounding spaces are ignored) and
     `parse_amount(text)` (returns a float, ignoring `$`, `,` and surrounding spaces, or `None` if invalid),
   - `shopreport/render.py` with `render_table(headers, rows)`: returns the text table as a string
     (header line, dash line, one line per row; first column left-aligned, the others right-aligned,
     two spaces between columns), and a CSV renderer,
   - the three report functions, importable as `from shopreport import sales_report, returns_report, top_products`.
2. `reports.py` stays the command-line entry point (`python3 reports.py ...` works the same) and
   `import reports; reports.sales_report(...)` etc. still work. It must be 30 lines or fewer.
3. No duplication: in the non-test code, `strptime` may appear only once and the `$`-stripping
   amount logic only once. No function longer than 30 lines.
4. Keep `tests/test_reports.py` unchanged and passing. Add unit tests for `parse_date`,
   `parse_amount` and `render_table` in `tests/test_parsing.py`.
5. Python standard library only.

Tip: save the current outputs of all commands before you start, and compare after.
