/* Internal structures shared by the kvcache source files. Not part of the public API. */
#ifndef KV_INTERNAL_H
#define KV_INTERNAL_H

#include <pthread.h>
#include <stddef.h>
#include <stdint.h>

#include "hashtab.h"
#include "kvcache.h"
#include "lru.h"

/* A cache entry. The public kv_handle type is simply a pointer to an entry. */
struct kv_handle {
    lru_node lru;               /* position in the LRU list (must stay the first member) */
    struct kv_handle *hnext;    /* next entry in the same hash bucket */
    uint64_t hash;
    unsigned refs;              /* outstanding handles from kv_acquire */
    int linked;                 /* 1 while the entry is in the table and the LRU list */
    int reason;                 /* eviction reason while queued for the callback */
    uint64_t deadline;          /* expiry time in ms, 0 = never */
    size_t klen, vlen;
    unsigned char *key;
    unsigned char *val;
};
typedef struct kv_handle kv_entry;

#define ENTRY_OF(node) ((kv_entry *)(node))

/* Counters. Lock order: c->lock, then st.mu. */
typedef struct statbox {
    pthread_mutex_t mu;
    uint64_t hits, misses, evictions, expired;
} statbox;

struct kv_cache {
    pthread_mutex_t lock;       /* protects everything below except `st` */
    size_t capacity;
    size_t used;                /* sum of klen + vlen of linked entries */
    size_t count;
    lru_list lru;
    hashtab ht;
    kv_evict_fn on_evict;
    void *on_evict_ud;
    kv_clock_fn clock;
    void *clock_ud;
    statbox st;
};

/* stats.c */
void stats_init(statbox *s);
void stats_destroy(statbox *s);
void stats_add(statbox *s, uint64_t *counter);
void stats_note_eviction(statbox *s);
void stats_snapshot(statbox *s, kv_stats *out);

#endif
