# Task: fix the `kvcache` C library and add TTL expiry

This directory holds `kvcache`, a small thread-safe LRU cache library in C (C11 + pthreads):

    src/kvcache.h      public API with the full contract (read it carefully)
    src/kvcache.c      the cache: put/get/delete, handles, eviction, statistics
    src/hashtab.[ch]   chained hash table      src/lru.[ch]   intrusive LRU list
    src/stats.c        statistics counters     src/kv_internal.h   internal structures
    tests/             visible tests (test_basic.c, test_threads.c, minitest.h)
    Makefile           `make` builds build/libkvcache.a, `make test` builds and runs the visible tests

`make test` passes, but users have reported serious bugs. Your job:

1. **Find and fix the root cause of every bug report below.** Do not paper over a symptom
   (e.g. by removing locking or never freeing memory); each fix must make the library correct
   under the contract in `src/kvcache.h`.
2. **Add per-entry TTL expiry with an injectable clock**, exactly as specified below.
3. Keep the API and ABI of all existing functions unchanged: same names, signatures, constants
   and `KV_EVICT_CAPACITY` value, and the same `kv_stats` struct (same fields, order and types).
   You may add new declarations to `kvcache.h`, and change internals (`kv_internal.h`, the
   `.c` files) however you like.
4. `make test` must still pass. Do not modify `tests/test_basic.c`, `tests/test_threads.c` or
   `tests/minitest.h` (they are restored from the original before grading); you may add new test
   files and Makefile targets.

All `.c` files in `src/` form the library (none of them may define `main`). Work in the current
directory.

## How your work is graded (hidden tests)

Hidden test programs include `kvcache.h` and are compiled together with all of `src/*.c`:

    # warnings check, each file separately
    gcc -std=c11 -D_POSIX_C_SOURCE=200809L -pthread -O2 -Wall -Wextra -Werror -c src/X.c
    # AddressSanitizer + UndefinedBehaviorSanitizer (+ LeakSanitizer for the leak tests)
    gcc -std=c11 -D_POSIX_C_SOURCE=200809L -pthread -g -O1 -fno-omit-frame-pointer \
        -fsanitize=address,undefined -fno-sanitize-recover=all -Isrc src/*.c test.c -o t_asan
    # ThreadSanitizer
    gcc -std=c11 -D_POSIX_C_SOURCE=200809L -pthread -g -O1 -fsanitize=thread \
        -Isrc src/*.c test.c -o t_tsan
    setarch -R ./t_tsan        # TSan needs ASLR off on this machine (otherwise it aborts with
                               # "FATAL: ThreadSanitizer: unexpected memory mapping")

A test passes only if it exits 0 with no sanitizer report (any heap-use-after-free, leak, UB
"runtime error", data race or lock-order inversion fails it). The tests are single-threaded
regression tests for each bug report, multi-threaded stress tests (several threads doing mixed
put/get/acquire/release/delete/stats/expire with an eviction callback, then checking that the
statistics and the stored entries are exactly consistent), TTL tests with a fake clock, and an
API/ABI compatibility test compiled with `-Werror`. A test that deadlocks is killed after 10 s.
Build and run your own tests the same way: the visible tests do not catch these bugs.

## Bug reports

1. "We read values through `kv_acquire`/`kv_handle_value`. Under load the bytes are sometimes
   garbage or the process crashes; ASan says heap-use-after-free in `kv_handle_value`. It happens
   when the entry was evicted, deleted or overwritten while we still held the handle."
2. "With `kv_create(64)` and four puts of 16 charged bytes each (2-byte key, 14-byte value), the
   first key is already gone and `count` is 3. The cache should hold exactly up to its capacity."
3. "Our service overwrites the same keys all day and its memory keeps growing. LeakSanitizer
   reports leaks after `kv_destroy`."
4. "Empty values don't work. `kv_put(c, "k", 1, NULL, 0)` returns `KV_INVAL`, and when we store an
   empty value with a non-NULL pointer, `kv_get` returns `KV_OK` with `*val_out == NULL`, which our
   code treats as out-of-memory."
5. "Production hang: a monitoring thread calling `kv_stats_get` while worker threads `kv_put`
   (with evictions) occasionally deadlocks the whole process."
6. "Under load, `hits + misses` is slightly lower than the number of `kv_get`/`kv_acquire` calls
   we made (TSan also reports a data race)."
7. "Calling `kv_get` or `kv_stats_get` from inside our eviction callback hangs forever."

## Contract details that the hidden tests check

- **Capacity:** each entry is charged `klen + vlen` bytes; after every call the total charge is
  `<= capacity` and a put evicts only as many least-recently-used entries as needed to make the
  new entry fit (an entry whose charge equals the capacity is allowed). When a key is
  overwritten, the old entry's charge no longer counts. `KV_TOOBIG` leaves the cache unchanged.
- **Handles:** a handle pins the value it was acquired with until `kv_release`, even if the
  entry is evicted, deleted, overwritten or expires meanwhile; once nothing references a removed
  entry its memory is freed (no leaks).
- **Empty values:** `vlen == 0` is valid (`val` may be NULL then; `val == NULL` with `vlen > 0`
  is `KV_INVAL`). `kv_get` of an empty value returns `KV_OK`, `*vlen_out == 0` and a non-NULL
  pointer the caller frees; `kv_handle_value` returns non-NULL too.
- **Eviction callback:** called once per entry the cache removes on its own, from the thread
  whose call removed it, before that call returns, **with no cache lock held** (it may call any
  `kv_*` function on the same cache except `kv_destroy`). Entries evicted by one put are reported
  in LRU order (least recently used first). Not called for `kv_delete`, overwrites of live
  entries, or `kv_destroy`. The key/value pointers are valid during the callback.
- **Statistics:** when no other thread is inside a `kv_*` call, `kv_stats_get` is exact:
  `hits`/`misses` count every `kv_get`/`kv_acquire` call (`kv_delete` counts neither),
  `evictions` counts removals with reason `KV_EVICT_CAPACITY`, `expired` counts removals with
  reason `KV_EVICT_EXPIRED`, and `count`/`bytes` match the stored entries. `kv_stats_get` must be
  safe to call at any time from any thread.

## New feature: TTL expiry with an injectable clock

Add to `kvcache.h` exactly:

```c
typedef enum kv_evict_reason {
    KV_EVICT_CAPACITY = 1,     /* unchanged */
    KV_EVICT_EXPIRED = 2       /* new: removed because its time to live ran out */
} kv_evict_reason;

/* Clock: returns the current time in milliseconds. */
typedef uint64_t (*kv_clock_fn)(void *ud);

/* Use fn(ud) as the cache's clock; fn == NULL restores the default clock. */
void kv_set_clock(kv_cache *c, kv_clock_fn fn, void *ud);

/* Like kv_put, plus a time to live in milliseconds (0 = never expires). */
int kv_put_ttl(kv_cache *c, const void *key, size_t klen, const void *val, size_t vlen,
               uint64_t ttl_ms);

/* Remove every expired entry now; returns how many were removed (0 for c == NULL). */
size_t kv_expire(kv_cache *c);
```

Semantics:

- **Clock.** The default clock of every cache is `CLOCK_MONOTONIC` in milliseconds. The clock
  function may be called from any thread, with or without the cache lock held; it never calls
  back into the cache. `kv_set_clock`, like `kv_set_evict_callback`, is called while no other
  thread uses the cache. Each call reads the clock once and uses that value as "now".
- **Deadline.** `kv_put_ttl(..., ttl_ms)` with `ttl_ms > 0` at time `now` gives the entry the
  deadline `now + ttl_ms`. If that sum does not fit in `uint64_t`, the entry never expires.
  `ttl_ms == 0` means no expiry. An entry is **expired when `now >= deadline`** (with deadline
  100, it is still readable at 99 and gone at 100). `kv_put` is `kv_put_ttl` with `ttl_ms = 0`.
- **Overwrite.** A put replaces the entry, including its deadline (a plain `kv_put` over a TTL
  entry makes it permanent; a new `kv_put_ttl` restarts the lifetime). Arguments, return values,
  `KV_TOOBIG` and LRU behaviour are the same as for `kv_put`.
- **Reads do not extend the lifetime.** A live TTL entry takes part in LRU like any other entry
  (a hit makes it most recently used).
- **Expired entries are invisible:** `kv_get`/`kv_acquire` return `KV_NOTFOUND`/NULL and count a
  miss; `kv_delete` returns `KV_NOTFOUND` (and counts neither hit nor miss).
- **Removal of expired entries.** Every removal of an expired entry is reported once to the
  eviction callback with reason `KV_EVICT_EXPIRED` and counted in `stats.expired` (never in
  `stats.evictions`). At the latest, an expired entry is removed:
  - when `kv_get`, `kv_acquire`, `kv_delete`, `kv_put` or `kv_put_ttl` looks up its key (a put
    over an expired entry reports the old entry as expired; a put over a live entry reports
    nothing);
  - when a put needs room: **before evicting any live entry, all expired entries are removed**;
    only if the new entry still does not fit are least-recently-used live entries evicted
    (reason `KV_EVICT_CAPACITY`);
  - by `kv_expire()`.
  An implementation may also remove expired entries earlier (for example at the start of any
  call), so `count`/`bytes` may or may not still include expired entries that nothing has
  touched yet. Call `kv_expire()` first if you need exact numbers.
- Handles to an entry stay valid after it expires, until released.
- Everything stays thread-safe. The TTL functions are tested under ASan/UBSan and under TSan.

When you are done, `make test` passes, your own sanitizer builds of your tests are clean, and the
library implements everything above.
