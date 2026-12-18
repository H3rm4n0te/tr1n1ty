# Task: fix the offline-first notes module (Kotlin, coroutines) and add debounced search

This directory holds the logic layer of an Android notes app, written the way Android code is
written (Kotlin, coroutines + Flow, a ViewModel-style state holder, repository pattern, an
offline-first sync engine) but without any `android.*` classes, so it builds and tests on the
plain JVM:

    src/main/kotlin/com/example/notes/
      model/Note.kt              Note, PendingOp, RemoteChange, ChangePage
      json/Json.kt               tiny hand-written JSON reader/writer
      json/NoteJson.kt           wire format of the sync API
      data/LocalStore.kt         local database interface (contract in the KDoc)
      data/InMemoryLocalStore.kt in-memory implementation used by the app's tests
      data/NoteRepository.kt     local edits: write to the store + queue a pending operation
      remote/RemoteApi.kt        the sync server's API (contract in the KDoc)
      sync/ConflictResolver.kt   last-writer-wins rule
      sync/SyncEngine.kt         push pending operations, pull the change feed, retries
      ui/NotesViewModel.kt       state holder of the notes list screen
      ui/NotesUiState.kt, ui/SavedStateHandle.kt
      util/DispatcherProvider.kt, util/Clock.kt
    src/test/kotlin/...          visible tests (JUnit 4 + kotlinx-coroutines-test) and FakeRemoteApi
    libs/                        vendored jars (offline build; do not change)
    build.sh                     `./build.sh` compiles everything with kotlinc and runs the tests

Toolchain: Kotlin 2.5 (`kotlinc`, `kotlin`), Java 21. There is no network: use `./build.sh`
(about 5 s), not Gradle. `./build.sh` passes, but users have reported bugs. Your job:

1. **Find and fix the root cause of every bug report below.** Each one has a different cause.
2. **Implement debounced search** in `NotesViewModel`, exactly as specified below.
3. Keep the public API listed under "API the hidden tests use" source-compatible. You may add
   new declarations and change internals freely. Do not import `android.*`/`androidx.*`.
4. `./build.sh` must still pass. Do not modify the existing files in `src/test/` (they are
   restored from the original before grading); you may add new test files.

Work in the current directory.

## How your work is graded (hidden tests)

Hidden JUnit 4 tests are compiled against your `src/main/kotlin` (with the jars in `libs/`) and
run on virtual time with `kotlinx-coroutines-test` (`runTest`, `StandardTestDispatcher`,
`advanceTimeBy`, `runCurrent`). They use their own `DispatcherProvider` whose `main` and `io` are
two **different** `StandardTestDispatcher`s on the test's scheduler, a `Clock` that returns the
scheduler's virtual time, their own fake server implementing `RemoteApi` (it applies the same
last-writer-wins rule and may add latency or throw `IOException`), and a `LocalStore` wrapper
around your `InMemoryLocalStore` that counts `observeNotes()` collectors and `search()` calls.
There are regression tests for every bug report, tests for every rule in this file, and a seeded
randomized test: random interleavings of local edits, writes by other devices, overlapping
background syncs, latency and network failures (100 seeds); after the network comes back and the
final syncs succeed, the local store must equal the server exactly, no pending operations may be
left, and every local edit must have reached the server (or lost to a newer version). Texts in
these tests contain quotes, backslashes, control characters, slashes, non-ASCII characters and
emoji; the server escapes every character outside printable ASCII as `\uXXXX` (surrogate pairs
for emoji) and `/` as `\/`. Write your own tests for the cases below: the visible ones do not
catch these bugs.

## Bug reports

1. "A note whose text ends with a backslash (for example a Windows path `C:\temp\`) breaks sync:
   from then on every sync fails with 'bad server response'."
2. "Edits I make while a sync is running are sometimes lost: they stay on my phone, but other
   devices never get them."
3. "When the tablet and the phone edit the same note in the same millisecond, the two devices
   keep showing different versions forever."
4. "With many changes on the server, a few notes never arrive on the phone. It seems to happen
   at page boundaries of the change feed."
5. "When the server is down, tapping Sync makes the UI stutter (the profiler shows the network
   calls running on the main dispatcher), and the retry log shows attempts at 0 s, 1 s, 3 s,
   6 s and 10 s although the backoff is meant to double."
6. "Closing the notes screen does not stop its work: it keeps syncing in the background every
   minute and keeps collecting the database, forever."
7. "After the app is restored from process death, the selected note is lost, and for a moment
   the screen shows an empty search box and the unfiltered list before the restored search
   appears."

## Rules the hidden tests check

**Conflicts (`ConflictResolver`).** Version A is newer than B if `A.updatedAt > B.updatedAt`, or
the timestamps are equal and `A.updatedBy > B.updatedBy` (`String.compareTo`). Equal `updatedAt`
and `updatedBy` means the same write (not newer). `wins(candidate, current)` is true exactly when
`current == null` or candidate is newer than current; `resolve(local, remote)` returns `remote`
if it wins against `local`, else `local`. Tombstones (`deleted = true`) follow the same rule.
The server uses the same rule.

**Local edits (`NoteRepository`, unchanged behaviour).** `create` stamps `updatedAt = clock.now()`;
`update`/`delete` stamp `updatedAt = max(clock.now(), current.updatedAt + 1)`, `updatedBy =
deviceId`. Every edit is written to the store and queued with `LocalStore.enqueue`.

**`SyncEngine.sync()`** runs push, then pull. Calls never overlap (a second call waits).
- *Push:* if there are pending operations, take the current list (in opId order) and send all
  their notes in one `push`. When the push succeeds, remove exactly those operations (by opId).
  Operations queued while the push was in flight stay queued for the next sync.
- *Pull:* starting at `after = store.getCursor()`, call `pull(after, config.pageSize)`; apply
  every change in the page (store the remote note if it wins against the local version, else
  keep the local one); then set the cursor to the **seq of the last change in that page** (with
  `setCursor`, after applying the page, so a later failure resumes from there) and request the
  next page with that cursor; stop after a page with `hasMore == false`.
- *Threads:* every `RemoteApi` call and all JSON encoding/decoding run on `dispatchers.io`
  (e.g. `withContext(dispatchers.io)`); `sync()` may be called from any dispatcher.
- *Retries:* each `RemoteApi` request is retried separately when it throws `IOException`: retry
  number k (k = 1..`maxRetries`) starts `initialBackoffMs * 2^(k-1)` ms after the previous
  attempt failed (defaults: attempts at 0, 1000, 3000, 7000, 15000 ms), using `delay` (virtual
  time). No other delays. The next request starts with a fresh retry budget. When a request
  still fails after `maxRetries` retries, `sync()` returns `SyncResult.Failure` (operations not
  yet acknowledged stay queued; the cursor keeps the last applied page). A malformed response
  (`JsonException`) is a `Failure` without retries. Cancellation must propagate (never return a
  result or keep retrying after the calling coroutine is cancelled).
- *Result:* `Success(pushed, pulled)`: `pushed` = number of notes sent in the push (0 if none),
  `pulled` = number of changes received from the feed in this sync.

**`NotesViewModel`.**
- Constructor: `NotesViewModel(repository, syncEngine, savedState, dispatchers,
  autoSyncIntervalMs = 0)`. All its coroutines run on `dispatchers.main`.
- `uiState.value.notes` is the result of `repository.search(appliedQuery)` (which calls
  `LocalStore.search`: non-deleted notes whose title or body contains the query ignoring case,
  newest first, then by id; a blank query matches all). It is recomputed whenever the store's
  notes change (no debounce for that) or the applied query changes. It is loaded as soon as the
  main dispatcher runs after construction (no time needs to pass).
- `refresh()` starts a sync. Every sync started by the view model sets `lastSyncError` to the
  `Failure` message, or to null on success; `isSyncing` mirrors `syncEngine.isSyncing`.
- If `autoSyncIntervalMs > 0`, the view model syncs periodically: the first sync starts
  `autoSyncIntervalMs` after construction, each next one `autoSyncIntervalMs` after the previous
  sync finished.
- `onCleared()` cancels everything the view model started, directly or through other objects:
  afterwards no more `RemoteApi` calls are made for it (periodic or refresh), no `LocalStore`
  flow is collected for it, and `LocalStore.search` is not called again.
- Saved state: the search text is saved under `KEY_QUERY` ("query") and the selected note id
  under `KEY_SELECTED` ("selectedNoteId") as soon as they change (`onQueryChanged`,
  `onNoteSelected`; selecting null stores null). A view model created with a `SavedStateHandle`
  holding these keys (process-death restore) must expose them in `uiState.value.query` /
  `uiState.value.selectedNoteId` **immediately after the constructor returns** (before any
  dispatcher runs), and the restored query is applied right away (no debounce): the list is
  filtered by it as soon as the main dispatcher runs.

## New feature: debounced search

- `onQueryChanged(q)` sets `uiState.value.query = q` and saves it **synchronously** (visible as
  soon as the call returns).
- The *applied* query (the one the list is filtered by) becomes `q` exactly **300 ms** of virtual
  time after the last `onQueryChanged` call, if no other call came in between (each call restarts
  the 300 ms). Example: calls at 0, 100 and 200 ms with "a", "ap", "apr": at 499 ms the list is
  still the old one, at 500 ms it shows the results for "apr", and `LocalStore.search` was never
  called with "a" or "ap".
- A blank `q` (`q.isBlank()`) is applied immediately (as soon as the main dispatcher runs) and
  cancels a pending, not yet applied query.
- `LocalStore.search` is called with the query text exactly as passed to `onQueryChanged`.
- A search can be slow. When the applied query or the store's notes change while a search is
  running, that search is cancelled and its result is never shown; the list only ever shows the
  result for the current applied query (stale results must never appear in `uiState`, not even
  briefly).
- Expose the delay as `NotesViewModel.SEARCH_DEBOUNCE_MS = 300L` (companion constant).

## API the hidden tests use (keep these signatures)

- `Note`, `PendingOp`, `RemoteChange`, `ChangePage` (data classes, same properties and order).
- `Json.parse(String): Any?`, `Json.write(Any?): String`, `JsonException`;
  `NoteJson.decodePage(String)`; `NoteJson.encodePush(List<Note>)`.
- `LocalStore` (all members), `InMemoryLocalStore()`; `RemoteApi` (`push`, `pull`).
- `NoteRepository(store, clock, deviceId, newId)` with `create`, `update`, `delete`, `get`,
  `search`, `observeNotes`.
- `ConflictResolver.wins(candidate, current)`, `ConflictResolver.resolve(local, remote)`.
- `SyncEngine(store, api, dispatchers, config = SyncConfig())`, `sync(): SyncResult`,
  `isSyncing`; `SyncConfig(pageSize, maxRetries, initialBackoffMs)`;
  `SyncResult.Success(pushed, pulled)`, `SyncResult.Failure(message)`.
- `NotesViewModel(...)` as above with `uiState: StateFlow<NotesUiState>`, `onQueryChanged`,
  `onNoteSelected`, `refresh`, `onCleared`, `KEY_QUERY`, `KEY_SELECTED`;
  `NotesUiState` (same properties); `SavedStateHandle`; `DispatcherProvider`; `Clock`.

When you are done, `./build.sh` passes and the module behaves as specified above.
