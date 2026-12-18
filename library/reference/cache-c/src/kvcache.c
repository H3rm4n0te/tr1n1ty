#include "kvcache.h"

#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "kv_internal.h"

/* Entries removed under the lock that still have to be reported to the callback. */
typedef struct pending {
    kv_entry *head, *tail;
    kv_evict_fn fn;
    void *ud;
} pending;

static size_t charge_of(const kv_entry *e)
{
    return e->klen + e->vlen;
}

static kv_entry *entry_new(const void *key, size_t klen, const void *val, size_t vlen)
{
    kv_entry *e = calloc(1, sizeof *e);
    if (!e)
        return NULL;
    e->key = malloc(klen);
    e->val = malloc(vlen ? vlen : 1);
    if (!e->key || !e->val) {
        free(e->key);
        free(e->val);
        free(e);
        return NULL;
    }
    memcpy(e->key, key, klen);
    if (vlen)
        memcpy(e->val, val, vlen);
    e->klen = klen;
    e->vlen = vlen;
    e->hash = ht_hash(key, klen);
    return e;
}

static void entry_free(kv_entry *e)
{
    free(e->key);
    free(e->val);
    free(e);
}

static uint64_t default_clock(void *ud)
{
    (void)ud;
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000u + (uint64_t)ts.tv_nsec / 1000000u;
}

/* Caller holds c->lock. */
static uint64_t now_ms(kv_cache *c)
{
    return c->clock ? c->clock(c->clock_ud) : default_clock(NULL);
}

static int is_expired(const kv_entry *e, uint64_t now)
{
    return e->deadline != 0 && now >= e->deadline;
}

/*
 * Remove a linked entry from the cache. Caller holds c->lock. reason 0 = delete/overwrite
 * (no callback). Entries pinned by handles or queued for the callback stay allocated until
 * the last reference goes away.
 */
static void remove_entry(kv_cache *c, kv_entry *e, int reason, pending *p)
{
    ht_remove(&c->ht, e);
    lru_remove(&e->lru);
    c->used -= charge_of(e);
    c->count--;
    e->linked = 0;
    if (reason == KV_EVICT_CAPACITY)
        stats_note_eviction(&c->st);
    else if (reason == KV_EVICT_EXPIRED)
        stats_add(&c->st, &c->st.expired);
    if (reason && p && p->fn) {
        e->refs++;                       /* reference held by the pending list */
        e->reason = reason;
        e->hnext = NULL;
        if (p->tail)
            p->tail->hnext = e;
        else
            p->head = e;
        p->tail = e;
    } else if (e->refs == 0) {
        entry_free(e);
    }
}

static void pending_init(kv_cache *c, pending *p)
{
    p->head = p->tail = NULL;
    p->fn = c->on_evict;
    p->ud = c->on_evict_ud;
}

/* Run the callbacks for the pending entries. Caller does NOT hold c->lock. */
static void pending_flush(kv_cache *c, pending *p)
{
    if (!p->head)
        return;
    for (kv_entry *e = p->head; e; e = e->hnext)
        p->fn(p->ud, e->key, e->klen, e->val, e->vlen, (kv_evict_reason)e->reason);
    pthread_mutex_lock(&c->lock);
    kv_entry *e = p->head;
    while (e) {
        kv_entry *next = e->hnext;
        if (--e->refs == 0)
            entry_free(e);
        e = next;
    }
    pthread_mutex_unlock(&c->lock);
    p->head = p->tail = NULL;
}

/* Find a live entry; an expired one is removed on the way. Caller holds c->lock. */
static kv_entry *find_live(kv_cache *c, const void *key, size_t klen, uint64_t h, uint64_t now,
                           pending *p)
{
    kv_entry *e = ht_find(&c->ht, key, klen, h);
    if (e && is_expired(e, now)) {
        remove_entry(c, e, KV_EVICT_EXPIRED, p);
        return NULL;
    }
    return e;
}

/* Remove every expired entry, least recently used first. Caller holds c->lock. */
static size_t purge_expired(kv_cache *c, uint64_t now, pending *p)
{
    size_t n = 0;
    lru_node *node = lru_back(&c->lru);
    while (node) {
        lru_node *prev = lru_prev(&c->lru, node);
        kv_entry *e = ENTRY_OF(node);
        if (is_expired(e, now)) {
            remove_entry(c, e, KV_EVICT_EXPIRED, p);
            n++;
        }
        node = prev;
    }
    return n;
}

kv_cache *kv_create(size_t capacity)
{
    if (capacity == 0)
        return NULL;
    kv_cache *c = calloc(1, sizeof *c);
    if (!c)
        return NULL;
    if (ht_init(&c->ht, 64) != 0) {
        free(c);
        return NULL;
    }
    pthread_mutex_init(&c->lock, NULL);
    lru_init(&c->lru);
    stats_init(&c->st);
    c->capacity = capacity;
    return c;
}

void kv_destroy(kv_cache *c)
{
    if (!c)
        return;
    lru_node *n;
    while ((n = lru_back(&c->lru)) != NULL) {
        kv_entry *e = ENTRY_OF(n);
        lru_remove(n);
        entry_free(e);
    }
    ht_destroy(&c->ht);
    stats_destroy(&c->st);
    pthread_mutex_destroy(&c->lock);
    free(c);
}

void kv_set_evict_callback(kv_cache *c, kv_evict_fn fn, void *ud)
{
    if (!c)
        return;
    pthread_mutex_lock(&c->lock);
    c->on_evict = fn;
    c->on_evict_ud = ud;
    pthread_mutex_unlock(&c->lock);
}

void kv_set_clock(kv_cache *c, kv_clock_fn fn, void *ud)
{
    if (!c)
        return;
    pthread_mutex_lock(&c->lock);
    c->clock = fn;
    c->clock_ud = fn ? ud : NULL;
    pthread_mutex_unlock(&c->lock);
}

int kv_put_ttl(kv_cache *c, const void *key, size_t klen, const void *val, size_t vlen,
               uint64_t ttl_ms)
{
    if (!c || !key || klen == 0 || (!val && vlen > 0))
        return KV_INVAL;
    size_t charge = klen + vlen;
    if (charge < klen || charge > c->capacity)
        return KV_TOOBIG;
    kv_entry *e = entry_new(key, klen, val, vlen);
    if (!e)
        return KV_NOMEM;

    pending p;
    pthread_mutex_lock(&c->lock);
    pending_init(c, &p);
    uint64_t now = now_ms(c);
    if (ttl_ms > 0)
        e->deadline = now + ttl_ms < now ? 0 : now + ttl_ms;
    kv_entry *old = ht_find(&c->ht, key, klen, e->hash);
    if (old)
        remove_entry(c, old, is_expired(old, now) ? KV_EVICT_EXPIRED : 0, &p);
    if (c->used + charge > c->capacity)
        purge_expired(c, now, &p);
    while (c->used + charge > c->capacity && !lru_empty(&c->lru))
        remove_entry(c, ENTRY_OF(lru_back(&c->lru)), KV_EVICT_CAPACITY, &p);
    ht_insert(&c->ht, e);
    lru_push_front(&c->lru, &e->lru);
    e->linked = 1;
    c->used += charge;
    c->count++;
    pthread_mutex_unlock(&c->lock);
    pending_flush(c, &p);
    return KV_OK;
}

int kv_put(kv_cache *c, const void *key, size_t klen, const void *val, size_t vlen)
{
    return kv_put_ttl(c, key, klen, val, vlen, 0);
}

int kv_get(kv_cache *c, const void *key, size_t klen, void **val_out, size_t *vlen_out)
{
    if (!c || !key || klen == 0 || !val_out || !vlen_out)
        return KV_INVAL;
    *val_out = NULL;
    *vlen_out = 0;
    uint64_t h = ht_hash(key, klen);
    int rc = KV_NOTFOUND;
    pending p;

    pthread_mutex_lock(&c->lock);
    pending_init(c, &p);
    kv_entry *e = find_live(c, key, klen, h, now_ms(c), &p);
    if (e) {
        lru_move_front(&c->lru, &e->lru);
        void *copy = malloc(e->vlen ? e->vlen : 1);
        if (!copy) {
            rc = KV_NOMEM;
        } else {
            if (e->vlen)
                memcpy(copy, e->val, e->vlen);
            *val_out = copy;
            *vlen_out = e->vlen;
            rc = KV_OK;
        }
    }
    if (rc == KV_OK)
        stats_add(&c->st, &c->st.hits);
    else if (rc == KV_NOTFOUND)
        stats_add(&c->st, &c->st.misses);
    pthread_mutex_unlock(&c->lock);
    pending_flush(c, &p);
    return rc;
}

int kv_delete(kv_cache *c, const void *key, size_t klen)
{
    if (!c || !key || klen == 0)
        return KV_INVAL;
    uint64_t h = ht_hash(key, klen);
    int rc = KV_NOTFOUND;
    pending p;

    pthread_mutex_lock(&c->lock);
    pending_init(c, &p);
    kv_entry *e = find_live(c, key, klen, h, now_ms(c), &p);
    if (e) {
        remove_entry(c, e, 0, &p);
        rc = KV_OK;
    }
    pthread_mutex_unlock(&c->lock);
    pending_flush(c, &p);
    return rc;
}

kv_handle *kv_acquire(kv_cache *c, const void *key, size_t klen)
{
    if (!c || !key || klen == 0)
        return NULL;
    uint64_t h = ht_hash(key, klen);
    pending p;

    pthread_mutex_lock(&c->lock);
    pending_init(c, &p);
    kv_entry *e = find_live(c, key, klen, h, now_ms(c), &p);
    if (e) {
        e->refs++;
        lru_move_front(&c->lru, &e->lru);
        stats_add(&c->st, &c->st.hits);
    } else {
        stats_add(&c->st, &c->st.misses);
    }
    pthread_mutex_unlock(&c->lock);
    pending_flush(c, &p);
    return e;
}

const void *kv_handle_value(const kv_handle *h, size_t *vlen_out)
{
    if (vlen_out)
        *vlen_out = h->vlen;
    return h->val;
}

void kv_release(kv_cache *c, kv_handle *h)
{
    if (!c || !h)
        return;
    pthread_mutex_lock(&c->lock);
    h->refs--;
    if (h->refs == 0 && !h->linked)
        entry_free(h);
    pthread_mutex_unlock(&c->lock);
}

size_t kv_expire(kv_cache *c)
{
    if (!c)
        return 0;
    pending p;
    pthread_mutex_lock(&c->lock);
    pending_init(c, &p);
    size_t n = purge_expired(c, now_ms(c), &p);
    pthread_mutex_unlock(&c->lock);
    pending_flush(c, &p);
    return n;
}

void kv_stats_get(kv_cache *c, kv_stats *out)
{
    if (!c || !out)
        return;
    pthread_mutex_lock(&c->lock);
    pthread_mutex_lock(&c->st.mu);
    stats_snapshot(&c->st, out);
    pthread_mutex_unlock(&c->st.mu);
    out->count = c->count;
    out->bytes = c->used;
    out->capacity = c->capacity;
    pthread_mutex_unlock(&c->lock);
}
