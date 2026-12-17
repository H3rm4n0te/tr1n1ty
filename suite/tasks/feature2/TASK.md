# Task: add a query language to `tracker`

This folder contains `tracker`, a small working issue tracker (read `README.md` and the code first).
Add a **query language** for finding issues, a `find` command, and **saved queries**.
Everything below is required and will be checked exactly (messages, columns, exit codes, output).

## 1. Python API

- New module `tracker/query.py` (you may add more modules).
- `tracker/errors.py` gets `class QueryError(TrackerError)` with attributes `message` (str) and `column` (int,
  1-based). `str(e)` must be exactly `"<message> at column <column>"`, e.g. `unknown field 'size' at column 1`.
- `Tracker.find(text)` parses the query string `text` and returns the matching issues as a list of `Issue`
  objects, in result order (section 4). Invalid queries raise `QueryError`.
- `Tracker.save_query(name, text)`, `Tracker.run_query(name)` (same result as `find` on the stored text),
  `Tracker.delete_query(name)` and `Tracker.queries()` (returns a dict name -> text). Details in section 6.

## 2. Tokens

A query is a string. It is split into tokens, left to right:

- **Whitespace** (space, tab, newline, carriage return) separates tokens and is otherwise ignored.
- **Punctuation**: `(` and `)`.
- **Operators**: `=`, `!=`, `<`, `<=`, `>`, `>=`, `~`. The two-character operators win (`<=` is one token).
- **String**: `"` ... `"`. Inside, a backslash starts an escape: `\"` -> `"`, `\\` -> `\`, `\n` -> newline,
  `\t` -> tab. Any other character after a backslash is an error. The string's value is the unescaped text.
- **Word**: a maximal run of the characters `A-Z a-z 0-9 _ - . :` (ASCII only). Examples: `status`, `open`,
  `2026-11-30`, `-1`, `sort:-due`, `limit:5`.
- Anything else (for example `!` not followed by `=`, `@`, `'`, `&`, `\` outside a string) is an error.

The whole query is tokenized before it is parsed, so a token error is reported even if a grammar error
comes earlier in the text.

## 3. Grammar

```
query      := [ expr ] { modifier }
expr       := and_expr { "or" and_expr }
and_expr   := not_expr { "and" not_expr }
not_expr   := "not" not_expr | primary
primary    := "(" expr ")" | comparison
comparison := FIELD OPERATOR VALUE | "tags" "has" VALUE
VALUE      := WORD | STRING
modifier   := WORD starting with "sort:" or "limit:"
```

- Precedence: `not` binds tightest, then `and`, then `or`. `and` and `or` are left-associative. Parentheses
  group. There is no implicit `and` (`status=open priority=1` is an error).
- `and`, `or`, `not`, `has` are keywords only in lowercase and only where the grammar expects them. In VALUE
  position any word is a value (`title~or` searches for the text `or`).
- Field names are lowercase words. A word starting with `sort:` or `limit:` is a modifier; modifiers may only
  come after the expression (or alone).
- Where a comparison (or `not` / `(`) is expected: the words `and`, `or`, `has`, a modifier word, a string, an
  operator or `)` give `unexpected token`; any other word that is not a field name gives `unknown field`.
- An empty query (or one with only modifiers) matches every issue.

## 4. Fields, types and semantics

| field | type | allowed operators |
|---|---|---|
| `id`, `priority` | int | `=` `!=` `<` `<=` `>` `>=` |
| `title`, `status`, `assignee` | string | `=` `!=` `~` |
| `created`, `due` | date | `=` `!=` `<` `<=` `>` `>=` |
| `tags` | tags | `has` only |

- A VALUE may always be a word or a string; its text (after unescaping) is then converted to the field type.
- **int**: the text must match `-?[0-9]+`. Compared numerically.
- **date**: the text must be `YYYY-MM-DD` (4-2-2 digits) and a real calendar date. Compared chronologically.
- **string**: `=` / `!=` are exact, case-sensitive comparisons. `~` is a case-insensitive substring test
  (compare `value.lower()` in `field.lower()`). `assignee=""` matches unassigned issues.
- **tags**: `tags has V` is true when `V` is exactly one of the issue's tags.
- **due may be missing**: an issue without a due date never matches a date comparison on `due` (any operator,
  including `!=`). The special value `none` (as word or string, only for the field `due`, only with `=` and
  `!=`) tests for a missing due date: `due=none` matches issues without one, `due!=none` issues with one.
  `not` simply inverts its operand (`not due<2026-12-01` matches issues without a due date).
- **Result order**: by id ascending, unless a `sort:` modifier is given.
- `sort:FIELD` sorts ascending, `sort:-FIELD` descending, by any field except `tags` (strings by plain Python
  string comparison, so `""` < `"Alice"` < `"alice"`). The sort is stable: issues with equal values stay in id
  order (also when descending). For `sort:due` and `sort:-due`, issues without a due date come last.
- `limit:N` (N matches `[0-9]+`) keeps only the first N results after filtering and sorting. `limit:0` gives none.
- At most one `sort:` and one `limit:` modifier, in either order.

## 5. Errors

Every error raises `QueryError(message, column)`. Only the first error (from the left) is reported. Columns
are 1-based character positions in the query string.

| message (exact) | when | column |
|---|---|---|
| `unexpected character 'C'` | character that starts no token | that character |
| `unterminated string` | input ends inside a string (also right after a backslash) | the opening `"` |
| `invalid escape '\C'` | backslash followed by any other character C | the backslash |
| `unexpected end of query` | input ends where the grammar needs more | length of query + 1 |
| `unexpected token 'T'` | token not allowed here; T is its exact text in the query (strings with their quotes) | token start |
| `unknown field 'F'` | word in FIELD position that is not a field | word start |
| `operator 'OP' not allowed for field 'F'` | operator (or `has`) not in the table for that field | operator start |
| `invalid integer 'V'` | int field, value text does not match `-?[0-9]+` | value token start |
| `invalid date 'V'` | date field, bad date (also `none` with `created`, or with `<` etc. on `due`) | value token start |
| `invalid sort field 'F'` | F (text after `sort:` or `sort:-`) is not a field, or is `tags` | modifier start |
| `invalid limit 'N'` | N (text after `limit:`) does not match `[0-9]+` | modifier start |
| `duplicate modifier 'M'` | second `sort:` (M = `sort`) or second `limit:` (M = `limit`) | second modifier start |

V is the value text after unescaping. Checks happen in parse order: field name, then operator, then value.
Examples:

```
title~"abc          -> unterminated string at column 7
status=open and     -> unexpected end of query at column 16
status=open )       -> unexpected token ')' at column 13
priority~2          -> operator '~' not allowed for field 'priority' at column 9
due<tomorrow        -> invalid date 'tomorrow' at column 5
```

## 6. CLI

- `find EXPR` (EXPR is one argument) prints the matching issues with exactly the same table as `list`
  (including `no issues` when nothing matches).
- `query save NAME EXPR`: the name must match `[a-z][a-z0-9_-]*`. EXPR must be a valid query (checked when
  saving; an invalid one is not saved). Saving an existing name replaces it. Prints `saved query NAME`.
- `query run NAME` prints the result of the saved query like `find`.
- `query list` prints one line `NAME: EXPR` per saved query, sorted by name, or `no saved queries`.
- `query delete NAME` removes it and prints `deleted query NAME`.
- Errors print one line to stderr and nothing to stdout:
  - query errors: `error: <message> at column <N>` (that is, `error: ` + `str(e)`), **exit code 2**;
  - `error: invalid query name 'NAME'` and `error: unknown query 'NAME'`: exit code 1;
  - all existing errors keep exit code 1. No tracebacks.

## 7. Storage

- Saved queries are stored in the data file under a new top-level key `"queries"`: a JSON object mapping
  each name to its query text exactly as given. `"version"` stays `1`.
- Every save writes `"queries"` (an empty object if there are none). Saving for any reason (e.g. `add`,
  `status`) keeps the saved queries.
- Old data files without a `"queries"` key must still load (no saved queries) and keep working.

## 8. Tests and docs

- Keep all existing tests passing and **do not edit** `tests/test_service.py`, `tests/test_storage.py`,
  `tests/test_cli.py` or `tests/helpers.py`.
- Add at least 5 passing tests for the new feature in `tests/test_query.py`.
- Add a section `## Query language` to `README.md` that documents the syntax, the fields, `sort:`/`limit:`
  and the `find` and `query save/run/list/delete` commands.
- Python standard library only. Run the tests with `python3 -m unittest discover -s tests -t .`
