# Task: transactions, compaction, event streaming and a safe write queue for jlstore

This folder contains `jlstore`, a small Node.js 22 key-value store backed by an append-only JSON-lines
event log (read `README.md` and the code in `src/` and `bin/` first). Extend it as specified below.
Plain Node ESM only: no npm packages. Tests use the built-in `node:test` and `node:assert` and run with
`node --test`.

Everything below is part of the public API and must be importable from `src/index.js`.

## 1. Write queue (concurrency)

All writes (`put`, `del`, `transact`, `compact`) on one store are applied **one at a time, in the order
they were called**, even when the caller does not `await` them. Example: 50 un-awaited
`store.put('k', i)` calls for i = 0..49 must produce 50 events with seq 1..50 and versions 1..50 in call
order (the event of the call with value `i` has version `i + 1`), and the log file must contain exactly
50 valid lines. A write's checks (for example `expectedVersion`) are made when its turn comes, i.e. after
every write called before it has finished. A write that fails (rejects) must not stop or affect the
writes queued after it. `await store.close()` waits until every write called before it has finished.

## 2. Optimistic concurrency and transactions

- `store.put(key, value, { expectedVersion })` and `store.del(key, { expectedVersion })`: the options
  object and `expectedVersion` are optional. If `expectedVersion` is given and is not equal to
  `store.version(key)` at the time the write runs (0 for a key never written), the write is rejected
  with a `ConflictError` and nothing is written.
- `ConflictError` (exported from `src/index.js`) extends `StoreError`, with `name === 'ConflictError'`,
  `code === 'E_CONFLICT'`, and properties `key`, `expectedVersion`, `actualVersion` (numbers). Its message
  is exactly `conflict on <key>: expected version <expected>, actual <actual>`.
- `await store.transact(ops)` applies several writes atomically. `ops` is an array of
  `{ op: 'put', key, value, expectedVersion? }` and `{ op: 'del', key, expectedVersion? }`.
  - All checks are done first, against the state before the transaction: key/value validity
    (`E_KEY`, `E_VALUE`), `del` of a missing key (`E_NOT_FOUND`), every `expectedVersion`
    (`ConflictError` for the first op, in array order, that does not match), an unknown `op`
    (`StoreError` code `E_ARG`), and the same key appearing more than once (`StoreError` code
    `E_ARG`). If any check fails the promise rejects with that error and **nothing** is written:
    no events, no seq numbers used, log file unchanged.
  - Otherwise every op becomes one event, with consecutive seq numbers in array order, all appended to
    the log with a single write. Resolves to the array of events (same shape as `put`/`del` return).
  - An empty array resolves to `[]` and writes nothing.

## 3. Snapshot and compaction

- `await store.compact()` folds the whole state into `DIR/snapshot.json` and empties the log. Resolves to
  `{ folded, seq }`: `folded` = number of events that were in the log, `seq` = the store's last seq.
- Snapshot format: `{"seq": <last seq>, "entries": {"<key>": {"version": n, "value": v}, ...}}`. A deleted
  key keeps its version: `{"version": n, "deleted": true}` (no value).
- Crash safety: write the snapshot to `DIR/snapshot.json.tmp`, then rename it to `DIR/snapshot.json`;
  after that replace the log the same way (`DIR/log.jsonl.tmp`, then rename to `DIR/log.jsonl`). A
  compaction that succeeds leaves no `.tmp` files behind.
- Opening a store: load `snapshot.json` if it exists, then apply the log events whose seq is **greater
  than** the snapshot's seq, in order. Events with seq <= the snapshot seq are skipped (they are already
  in the snapshot; this happens after a crash between the two renames). Leftover `*.tmp` files are
  ignored (they may contain garbage) and must not stop the store from opening or compacting.
- After compaction everything continues as before: seq numbering continues, versions continue (also for
  deleted keys), and the state after reopening is identical to the state of a store that received the
  same writes but never compacted.
- History is not kept across compaction: `history(key)` and `events()` only cover events in the log
  (events after the last snapshot).
- `store.stats()` returns `{ keys, seq, logEvents, snapshotSeq }`: number of live (not deleted) keys,
  last seq, number of events in the log (after the snapshot), and the snapshot's seq (0 if no snapshot).

## 4. Event streaming

`store.events({ from, to, type })` returns an async iterable usable as
`for await (const ev of store.events({ from: 3, type: 'put' })) { ... }`.

- Yields the log events (events after the last snapshot) with `from <= seq <= to`, in ascending seq order.
  All options are optional; `type` is `'put'` or `'del'`. `from > to` yields nothing.
- The set of events is fixed when iteration starts (the first call to `next()`): events written after
  that are not yielded by that iteration. Breaking out of the loop early must work.
- Invalid options (`from`/`to` not an integer >= 1, `type` not `'put'`/`'del'`) throw or reject with
  `StoreError` code `E_ARG` (either from `events()` itself or from the first `next()`).
- Yielded events are copies: changing them must not change the store.

## 5. CLI

Keep the existing commands and output (see README). Add:

```
node bin/jls.js DIR put KEY VALUE [--expect N]   # same output as before
node bin/jls.js DIR del KEY [--expect N]         # same output as before
node bin/jls.js DIR history KEY
node bin/jls.js DIR compact
node bin/jls.js DIR stats
```

- `--expect N` passes `expectedVersion: N` (N must be an integer >= 0, otherwise usage error). It comes
  after the positional arguments.
- `history KEY` prints one line per log event of that key, oldest first: `<seq> put v<version> <value as JSON>`
  or `<seq> del v<version>`. No events: prints nothing, exit 0.
- `compact` prints `compacted <folded> events, snapshot at seq <seq>`.
- `stats` prints exactly four lines: `keys: <n>`, `seq: <n>`, `log events: <n>`, `snapshot seq: <n>`.
- Exit codes: 0 ok, 1 key not found, 2 usage error (unknown command, wrong arguments, bad `--expect`)
  or invalid key/value, **3 conflict** (stderr line `error: conflict on <key>: expected version <e>, actual <a>`),
  4 any other error. Every error prints exactly one line `error: <message>` to stderr and nothing to stdout.

Example:

```
$ node bin/jls.js d put a 1
a v1 seq 1
$ node bin/jls.js d put a '{"x":2}' --expect 1
a v2 seq 2
$ node bin/jls.js d put a 3 --expect 1
error: conflict on a: expected version 1, actual 2      (exit 3)
$ node bin/jls.js d history a
1 put v1 1
2 put v2 {"x":2}
$ node bin/jls.js d compact
compacted 2 events, snapshot at seq 2
$ node bin/jls.js d stats
keys: 1
seq: 2
log events: 0
snapshot seq: 2
```

## 6. Tests and docs

- Do not change the existing tests in `test/`; they must keep passing.
- Add your own tests in new files in `test/` named `*.test.js` (at least 5 tests covering the new
  features). `node --test` must pass.
- Update `README.md` for the new API and CLI commands.
