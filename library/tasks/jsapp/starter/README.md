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
await store.close();
```

- **Keys**: 1-200 characters from `A-Z a-z 0-9 _ . : -`. Otherwise `StoreError` code `E_KEY`.
- **Values**: anything JSON can store (not `undefined`, functions, `NaN`...). Otherwise code `E_VALUE`.
- **seq**: one global counter; every event gets the next number, starting at 1.
- **version** of a key: number of events (put or del) ever written for that key; 0 = never written.
  Deleting does not reset it: put, del, put gives versions 1, 2, 3.
- `del` of a missing or already deleted key: `StoreError` code `E_NOT_FOUND`.

## Files

A store directory holds `log.jsonl`, one event per line, each line ending in `\n`:

```
{"seq":1,"type":"put","key":"user:1","version":1,"value":{"name":"Ada"}}
{"seq":2,"type":"del","key":"user:1","version":2}
```

A crash can leave a last line without `\n`; on open that partial line is dropped (and cut from the file).

## CLI

```
node bin/jls.js DIR put KEY VALUE    # prints "KEY v<version> seq <seq>"
node bin/jls.js DIR get KEY          # prints the value as JSON
node bin/jls.js DIR del KEY          # prints "KEY deleted v<version> seq <seq>"
```

VALUE is parsed as JSON if it is valid JSON, otherwise it is stored as a plain string
(`put k hello` stores `"hello"`, `put k 42` stores the number 42).

Errors print one line `error: <message>` to stderr (nothing on stdout) and exit with:
`1` key not found, `2` usage error (unknown command, wrong number of arguments) or invalid key/value,
`4` any other error.

## Layout

`src/errors.js` StoreError, `src/validate.js` key/value checks, `src/event.js` event objects + applying
them to state, `src/log.js` reading/appending the log file, `src/store.js` the Store class,
`src/format.js` CLI text formats, `src/index.js` public exports, `bin/jls.js` the CLI.

## Tests

`npm test` (= `node --test`), built-in `node:test` runner only.
