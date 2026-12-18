/*
 * kvcache - a small thread-safe LRU cache for byte-string keys and values.
 *
 * Ownership and copy rules
 *   - kv_put copies the key and the value; the caller keeps ownership of its buffers.
 *   - kv_get returns a freshly malloc'ed COPY of the value; the caller must free() it.
 *   - kv_acquire returns a handle that pins the entry's value in memory. The value pointer
 *     returned by kv_handle_value stays valid and unchanged until kv_release, even if the
 *     entry is evicted, deleted or overwritten in the meantime (an overwrite creates a new
 *     entry; the handle keeps seeing the old value).
 *   - Pointers passed to the eviction callback are only valid during the callback.
 *
 * Sizes
 *   Every entry is charged klen + vlen bytes. The cache keeps the total charge <= capacity.
 *
 * Thread safety
 *   All functions may be called concurrently from any number of threads on the same cache,
 *   except kv_create, kv_destroy and kv_set_evict_callback (call those while no other thread
 *   uses the cache). A handle may be released from any thread.
 */
#ifndef KVCACHE_H
#define KVCACHE_H

#include <stddef.h>
#include <stdint.h>

#define KV_OK        0
#define KV_NOTFOUND (-1)
#define KV_INVAL    (-2)
#define KV_NOMEM    (-3)
#define KV_TOOBIG   (-4)

typedef struct kv_cache kv_cache;
typedef struct kv_handle kv_handle;

typedef enum kv_evict_reason {
    KV_EVICT_CAPACITY = 1,     /* removed to make room for a new entry */
    KV_EVICT_EXPIRED = 2       /* removed because its time to live ran out */
} kv_evict_reason;

/*
 * Eviction callback. Called once for every entry the cache removes on its own
 * (never for kv_delete, overwrites or kv_destroy). It is invoked from the thread whose
 * call caused the removal, before that call returns, WITHOUT any cache lock held, so it
 * may call other kv_* functions on the same cache (except kv_destroy).
 */
typedef void (*kv_evict_fn)(void *ud, const void *key, size_t klen,
                            const void *val, size_t vlen, kv_evict_reason reason);

typedef struct kv_stats {
    uint64_t hits;        /* kv_get / kv_acquire calls that found the key */
    uint64_t misses;      /* kv_get / kv_acquire calls that did not find the key */
    uint64_t evictions;   /* entries removed with reason KV_EVICT_CAPACITY */
    uint64_t expired;     /* entries removed with reason KV_EVICT_EXPIRED */
    size_t count;         /* entries currently stored */
    size_t bytes;         /* total charge (klen + vlen) of the stored entries */
    size_t capacity;      /* capacity given to kv_create */
} kv_stats;

/* Create a cache holding at most `capacity` charged bytes. Returns NULL if capacity is 0
 * or memory is exhausted. */
kv_cache *kv_create(size_t capacity);

/* Free the cache and all entries. All handles must have been released. No callbacks. */
void kv_destroy(kv_cache *c);

/* Set (or clear with fn == NULL) the eviction callback. */
void kv_set_evict_callback(kv_cache *c, kv_evict_fn fn, void *ud);

/*
 * Insert or replace key -> value. klen must be >= 1. vlen may be 0 (an empty value; `val`
 * may then be NULL). The new entry becomes the most recently used. If klen + vlen exceeds
 * the capacity, returns KV_TOOBIG and leaves the cache unchanged. Otherwise least recently
 * used entries are evicted (callback reason KV_EVICT_CAPACITY) until the new entry fits.
 * Returns KV_OK, KV_INVAL (NULL cache/key, klen 0, or val NULL with vlen > 0), KV_TOOBIG
 * or KV_NOMEM.
 */
int kv_put(kv_cache *c, const void *key, size_t klen, const void *val, size_t vlen);

/*
 * Look up key. On KV_OK, *val_out is a malloc'ed copy of the value (never NULL, also for an
 * empty value; the caller frees it) and *vlen_out its length; the entry becomes the most
 * recently used. On KV_NOTFOUND, *val_out = NULL and *vlen_out = 0. Counts one hit or miss.
 * Returns KV_OK, KV_NOTFOUND, KV_INVAL (NULL argument or klen 0) or KV_NOMEM.
 */
int kv_get(kv_cache *c, const void *key, size_t klen, void **val_out, size_t *vlen_out);

/* Remove key. Returns KV_OK if it was present, KV_NOTFOUND otherwise (KV_INVAL for bad
 * arguments). No callback. Does not count hits or misses. */
int kv_delete(kv_cache *c, const void *key, size_t klen);

/* Like kv_get, but returns a handle instead of a copy (NULL if not found or on bad
 * arguments). Counts one hit or miss and marks the entry most recently used. */
kv_handle *kv_acquire(kv_cache *c, const void *key, size_t klen);

/* The pinned value of a handle (never NULL, also for an empty value). */
const void *kv_handle_value(const kv_handle *h, size_t *vlen_out);

/* Release a handle obtained from kv_acquire on the same cache. NULL is ignored. */
void kv_release(kv_cache *c, kv_handle *h);

/* Snapshot of the statistics. */
void kv_stats_get(kv_cache *c, kv_stats *out);

/* ---- expiry ---- */

/* Clock: returns the current time in milliseconds. */
typedef uint64_t (*kv_clock_fn)(void *ud);

/* Replace the clock (NULL restores the default CLOCK_MONOTONIC clock). */
void kv_set_clock(kv_cache *c, kv_clock_fn fn, void *ud);

/* Like kv_put; with ttl_ms > 0 the entry expires at now + ttl_ms (never on overflow). */
int kv_put_ttl(kv_cache *c, const void *key, size_t klen, const void *val, size_t vlen,
               uint64_t ttl_ms);

/* Remove all expired entries now; returns how many were removed. */
size_t kv_expire(kv_cache *c);

#endif
