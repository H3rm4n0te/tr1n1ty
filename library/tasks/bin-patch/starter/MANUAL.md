# ledgerchk 1.4.2 - manual

`ledgerchk` validates, totals and converts stock ledger files.

    ledgerchk check [-s] FILE
    ledgerchk sum FILE
    ledgerchk fmt FILE
    ledgerchk --version | --help

`FILE` may be `-` for standard input.

## Ledger format

A ledger is a text file with one record per line. Lines end with `\n`; a `\r` directly before the `\n`
(Windows line ending) is ignored. The last line does not need a newline.

- An **empty line** or a line starting with `#` (comment) is skipped and is not a record.
- Every other line is a **record** (lines are numbered from 1, counting every physical line, including
  blank and comment lines).
- A line longer than **255 bytes** (not counting the `\n`; a `\r` counts) is always an invalid record
  with the error `line too long`, even if it starts with `#`.

A record has exactly 5 fields separated by `|`:

    ID|DATE|ITEM|QTY|PRICE

| field | rule | error message |
|-------|------|---------------|
| (count) | exactly 5 fields | `wrong field count` |
| ID    | 1-8 characters, only `A-Z` and `0-9`, first character `A-Z` | `bad id` |
| DATE  | `YYYY-MM-DD` (exactly 10 characters, digits and two `-`); year 1900-2099, month 01-12, day 01 up to the number of days in that month (Gregorian calendar: Feb has 29 days in leap years; a year is a leap year if divisible by 4, except years divisible by 100 that are not divisible by 400) | `bad date` |
| ITEM  | 1-31 characters. Longer than 31 characters: `item too long` (checked first). Otherwise only printable ASCII (bytes 0x20-0x7E), must not start or end with a space; an empty item is also `bad item` | `item too long` / `bad item` |
| QTY   | an integer from **1 to 1000 inclusive**, written with 1-4 digits, no sign, no leading zero | `bad quantity` |
| PRICE | digits, `.`, exactly two digits. The part before the `.` has 1-5 digits and no leading zero (a single `0` is fine). Value at least 0.01 (so 0.01 to 99999.99) | `bad price` |

Fields are checked in this order (count, ID, DATE, ITEM, QTY, PRICE); only the first error is reported.

## check [-s] FILE

Prints one line per invalid record to standard output:

    NAME:LINE: MESSAGE

`NAME` is the `FILE` argument exactly as given, or `<stdin>` for `-`. Then a summary line:

    NAME: OK, N records                 (no invalid records; exit status 0)
    NAME: N records, M invalid          (exit status 1)

`N` counts all records (valid and invalid), `M` the invalid ones.

**Strict mode (`-s`)**: additionally, a record whose ID was already used by an earlier *valid* record is
invalid, with the message `duplicate id ID (first on line L)` where `L` is the line of that first valid
record. Invalid records never register their ID. Without `-s`, duplicate IDs are allowed and not reported.
`-s` must come directly after `check`.

## sum FILE

Totals over the valid records (duplicate IDs are allowed, as in non-strict `check`). Always exit status 0
once the file could be read:

    records: N          (all records)
    valid: V            (valid records)
    quantity: Q         (sum of QTY of valid records)
    total: T            (sum of QTY * PRICE of valid records, two decimals, e.g. 1234.50)

## fmt FILE

Converts the valid records to CSV on standard output (invalid records are skipped silently, duplicate IDs
are kept). First line `id,date,item,qty,price`, then one line per valid record:

    ID,YYYY-MM-DD,ITEM,QTY,PRICE

`PRICE` with two decimals. An ITEM containing `,` or `"` is wrapped in double quotes, with each `"` inside
doubled (`say "hi"` becomes `"say ""hi"""`). Exit status 0.

## Other options and errors

- `ledgerchk --version` prints `ledgerchk 1.4.2` and exits 0 (only when it is the only argument).
- `ledgerchk --help` prints the usage text to standard output and exits 0.
- No arguments, or the wrong number of arguments for a command: usage text on standard error, exit 2.
- Any other first argument: `ledgerchk: unknown command 'ARG'` and then the usage text, both on
  standard error, exit 2.
- A file that cannot be opened: `ledgerchk: cannot open FILE` on standard error, exit 2.

Usage text (exactly):

    usage: ledgerchk check [-s] FILE
           ledgerchk sum FILE
           ledgerchk fmt FILE
           ledgerchk --version | --help
    FILE may be - for standard input.

Exit status summary: 0 success, 1 `check` found invalid records, 2 usage or file error.
