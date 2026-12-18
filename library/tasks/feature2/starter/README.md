# tracker

A small issue tracker. All data lives in one JSON file (`--db PATH`, default `$TRACKER_DB` or `tracker.json`).

    python3 -m tracker --db data/sample.json list
    python3 -m tracker --db data/sample.json list --status open --tag bug
    python3 -m tracker --db data/sample.json add "Fix login" --priority 1 --tag bug --due 2026-12-24
    python3 -m tracker --db data/sample.json show 4
    python3 -m tracker --db data/sample.json status 4 done
    python3 -m tracker --db data/sample.json assign 4 bob
    python3 -m tracker --db data/sample.json tag 4 backend
    python3 -m tracker --db data/sample.json untag 4 backend
    python3 -m tracker --db data/sample.json report summary
    python3 -m tracker --db data/sample.json report overdue --today 2026-11-25

## Issues

| field | type | notes |
|---|---|---|
| `id` | int | assigned automatically, 1, 2, 3, ... |
| `title` | string | not empty |
| `status` | string | `open`, `in_progress` or `done` |
| `priority` | int | 1 (most urgent) to 5 |
| `assignee` | string | `""` = unassigned (shown as `-`) |
| `tags` | list of strings | lowercase letters, digits, `-` |
| `created` | date | `YYYY-MM-DD` |
| `due` | date or none | `YYYY-MM-DD`, or `null` in the file (shown as `-`) |

Errors are printed as `error: <message>` on stderr; the exit code is then 1.

## Layout

`tracker/`: `models.py` (Issue), `errors.py`, `validation.py`, `dates.py`, `config.py`, `storage.py` (JSON
load/save, file format in its docstring), `service.py` (`Tracker`: all operations), `formatting.py` (tables),
`report.py`, `cli.py` (argparse), `__main__.py`.

Tests: `python3 -m unittest discover -s tests -t .`
