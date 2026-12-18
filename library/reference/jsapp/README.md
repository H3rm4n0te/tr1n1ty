# jlstore

An offline-first key-value store for Node.js 22 (no dependencies). Every change is an **event**
appended to a JSON-lines log; the current state is rebuilt by replaying the log when the store opens.

## API

```js
import { openStore, StoreError } from './src/index.js';

const store = await openStore('data/mystore');   // a directory; created if missing
await store.put('user:1', { name: 'Ada' });      // -> { seq: 1, type: 'put', key: 'user:1', version: 1, value: {...} }
store.get('user:1');                             // -> { name: 'Ada' }   (undefined if missing/deleted)
store.version('user:1');                         // -> 1
await store.del('user:1');                       // -> { seq: 2, type: 'del', key: 'user:1', version: 2 }
store.has('user:1');                             // -> false
store.keys();                                    // live keys, sorted
store.history('user:1');                         // events of that key, oldest first
store.seq;                                       // last sequence number (0 = empty store)
await store.put('user:1', 'x', { expectedVersion: 2 });   // ConflictError if version('user:1') !== 2
await store.transact([{ op: 'put', key: 'a', value: 1 }, { op: 'del', key: 'b', expectedVersion: 3 }]);
await store.compact();                           // -> { folded, seq }; writes snapshot.json, empties the log
store.stats();                                   // -> { keys, seq, logEvents, snapshotSeq }
for await (const ev of store.events({ from: 1, to: 10, type: 'put' })) { /* ascending seq */ }
await store.close();                             // waits for pending writes
```

- **Keys**: 1-200 characters from `A-Z a-z 0-9 _ . : -`. Otherwise `StoreError` code `E_KEY`.
- **Values**: anything JSON can store (not `undefined`, functions, `NaN`...). Otherwise code `E_VALUE`.
- **seq**: one global counter; every event gets the next number, starting at 1.
- **version** of a key: number of events (put or del) ever written for that key; 0 = never written.
  Deleting does not reset it: put, del, put gives versions 1, 2, 3.
- `del` of a missing or already deleted key: `StoreError` code `E_NOT_FOUND`.

Writes are queued and applied one at a time in call order. `ConflictError` (code `E_CONFLICT`,
properties `key`, `expectedVersion`, `actualVersion`) extends `StoreError`. Transactions are all or
nothing. `history()` and `events()` only see events after the last compaction.

## Files

A store directory holds `log.jsonl`, one event per line, each line ending in `\n`:

```
{"seq":1,"type":"put","key":"user:1","version":1,"value":{"name":"Ada"}}
{"seq":2,"type":"del","key":"user:1","version":2}
```

`compact()` writes `snapshot.json` (`{seq, entries}`) via `snapshot.json.tmp` + rename, then empties the
log the same way. On open the snapshot is loaded and only log events with a higher seq are applied;
`*.tmp` files are ignored.

A crash can leave a last line without `\n`; on open that partial line is dropped (and cut from the file).

## CLI

```
node bin/jls.js DIR put KEY VALUE    # prints "KEY v<version> seq <seq>"
node bin/jls.js DIR get KEY          # prints the value as JSON
node bin/jls.js DIR del KEY          # prints "KEY deleted v<version> seq <seq>"
node bin/jls.js DIR put KEY VALUE --expect N   # also for del; conflict exits 3
node bin/jls.js DIR history KEY      # "<seq> put v<version> <json>" / "<seq> del v<version>"
node bin/jls.js DIR compact          # "compacted <n> events, snapshot at seq <seq>"
node bin/jls.js DIR stats            # keys / seq / log events / snapshot seq
```

VALUE is parsed as JSON if it is valid JSON, otherwise it is stored as a plain string
(`put k hello` stores `"hello"`, `put k 42` stores the number 42).

Errors print one line `error: <message>` to stderr (nothing on stdout) and exit with:
`1` key not found, `2` usage error (unknown command, wrong number of arguments) or invalid key/value, `3` conflict,
`4` any other error.

## Layout

`src/errors.js` StoreError, `src/validate.js` key/value checks, `src/event.js` event objects + applying
them to state, `src/log.js` reading/appending the log file, `src/store.js` the Store class,
`src/format.js` CLI text formats, `src/index.js` public exports, `bin/jls.js` the CLI.

## Tests

`npm test` (= `node --test`), built-in `node:test` runner only.
