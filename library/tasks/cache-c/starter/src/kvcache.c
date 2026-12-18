#include "kvcache.h"

#include <stdlib.h>
#include <string.h>

#include "kv_internal.h"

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

/* Take a linked entry out of the table and the LRU list. Caller holds c->lock. */
static void unlink_entry(kv_cache *c, kv_entry *e)
{
    ht_remove(&c->ht, e);
    lru_remove(&e->lru);
    c->used -= charge_of(e);
    c->count--;
    e->linked = 0;
}

/* Drop an entry that is no longer reachable from the cache. */
static void entry_drop(kv_entry *e)
{
    entry_free(e);
}

/* Evict the least recently used entry. Caller holds c->lock. */
static void evict_lru(kv_cache *c)
{
    kv_entry *e = ENTRY_OF(lru_back(&c->lru));
    unlink_entry(c, e);
    stats_note_eviction(&c->st);
    if (c->on_evict)
        c->on_evict(c->on_evict_ud, e->key, e->klen, e->val, e->vlen, KV_EVICT_CAPACITY);
    entry_drop(e);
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

int kv_put(kv_cache *c, const void *key, size_t klen, const void *val, size_t vlen)
{
    if (!c || !key || klen == 0 || !val)
        return KV_INVAL;
    size_t charge = klen + vlen;
    if (charge < klen || charge > c->capacity)
        return KV_TOOBIG;
    kv_entry *e = entry_new(key, klen, val, vlen);
    if (!e)
        return KV_NOMEM;

    pthread_mutex_lock(&c->lock);
    kv_entry *old = ht_find(&c->ht, key, klen, e->hash);
    if (old) {
        /* Replace: the old record goes away, the new one becomes most recently used. */
        unlink_entry(c, old);
        free(old);
    }
    while (c->used + charge >= c->capacity && !lru_empty(&c->lru))
        evict_lru(c);
    ht_insert(&c->ht, e);
    lru_push_front(&c->lru, &e->lru);
    e->linked = 1;
    c->used += charge;
    c->count++;
    pthread_mutex_unlock(&c->lock);
    return KV_OK;
}

int kv_get(kv_cache *c, const void *key, size_t klen, void **val_out, size_t *vlen_out)
{
    if (!c || !key || klen == 0 || !val_out || !vlen_out)
        return KV_INVAL;
    *val_out = NULL;
    *vlen_out = 0;
    uint64_t h = ht_hash(key, klen);
    int rc = KV_NOTFOUND;

    pthread_mutex_lock(&c->lock);
    kv_entry *e = ht_find(&c->ht, key, klen, h);
    if (e) {
        lru_move_front(&c->lru, &e->lru);
        if (e->vlen == 0) {
            rc = KV_OK;            /* nothing to copy */
        } else {
            void *copy = malloc(e->vlen);
            if (!copy) {
                rc = KV_NOMEM;
            } else {
                memcpy(copy, e->val, e->vlen);
                *val_out = copy;
                *vlen_out = e->vlen;
                rc = KV_OK;
            }
        }
    }
    pthread_mutex_unlock(&c->lock);

    if (rc == KV_OK)
        c->st.hits++;
    else if (rc == KV_NOTFOUND)
        c->st.misses++;
    return rc;
}

int kv_delete(kv_cache *c, const void *key, size_t klen)
{
    if (!c || !key || klen == 0)
        return KV_INVAL;
    uint64_t h = ht_hash(key, klen);
    int rc = KV_NOTFOUND;

    pthread_mutex_lock(&c->lock);
    kv_entry *e = ht_find(&c->ht, key, klen, h);
    if (e) {
        unlink_entry(c, e);
        entry_drop(e);
        rc = KV_OK;
    }
    pthread_mutex_unlock(&c->lock);
    return rc;
}

kv_handle *kv_acquire(kv_cache *c, const void *key, size_t klen)
{
    if (!c || !key || klen == 0)
        return NULL;
    uint64_t h = ht_hash(key, klen);

    pthread_mutex_lock(&c->lock);
    kv_entry *e = ht_find(&c->ht, key, klen, h);
    if (e) {
        e->refs++;
        lru_move_front(&c->lru, &e->lru);
    }
    pthread_mutex_unlock(&c->lock);

    if (e)
        c->st.hits++;
    else
        c->st.misses++;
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

void kv_stats_get(kv_cache *c, kv_stats *out)
{
    if (!c || !out)
        return;
    /* Take the stats lock first so the counters and the sizes form one consistent snapshot. */
    pthread_mutex_lock(&c->st.mu);
    pthread_mutex_lock(&c->lock);
    stats_snapshot(&c->st, out);
    out->count = c->count;
    out->bytes = c->used;
    out->capacity = c->capacity;
    pthread_mutex_unlock(&c->lock);
    pthread_mutex_unlock(&c->st.mu);
}
