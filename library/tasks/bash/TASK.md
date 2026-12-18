# Task: log summary script in Bash

Write `logstat.sh`, a **Bash** script (no Python, Perl, Ruby or Node; standard tools like awk, sed,
grep, sort, uniq, zcat are fine) that summarises web server access logs in this format:

    10.0.0.1 - - [10/Nov/2026:00:01:10 +0000] "POST /api/items HTTP/1.1" 201 64

A sample is in `access.log`.

Usage: `./logstat.sh [-n N] [--since YYYY-MM-DD] [FILE...]`

- Reads every FILE given (files ending in `.gz` are gzip-compressed and must be read too), or standard
  input when no FILE is given.
- A line is **valid** if it matches the format above: IP address, two fields of any non-space text
  (usually `- -`), timestamp `[DD/Mon/YYYY:HH:MM:SS +ZZZZ]` with an English month abbreviation, quoted
  request with method, path and protocol, a 3-digit numeric status, and a size that is a number or `-`.
  Every other line, including blank lines, is **malformed**.
- `--since YYYY-MM-DD` keeps only valid lines on or after that date (the log's own date, ignore the
  timezone). Malformed lines are always counted.
- `-n N` sets how many top paths to show (default 5).
- The path is the request path without the query string (`/index.html?ref=x` counts as `/index.html`).

Output, exactly this layout (one space between fields, counts for valid lines that pass `--since`):

    requests 9
    unique_ips 5
    status_2xx 4
    status_3xx 2
    status_4xx 2
    status_5xx 1
    malformed 1
    top_paths
    4 /index.html
    3 /api/items
    1 /missing
    1 /old

`top_paths` lists the N most requested paths, most requests first; ties sorted by path (byte order).
The numbers above are the expected output for `./logstat.sh access.log`.

Errors: unknown option, missing option value, a non-number for `-n` or a bad `--since` date: print a
usage message to stderr and exit 2. A FILE that does not exist: print an error to stderr and exit 1.

Also: make the script executable, start it with `#!/usr/bin/env bash` and `set -euo pipefail`, and write
a test script `test_logstat.sh` that checks at least the sample output, `-n 1`, `--since`, stdin and the
error exit codes, and exits non-zero if anything fails.
