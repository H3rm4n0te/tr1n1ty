/* Chained hash table of cache entries, keyed by the entry's key bytes. */
#ifndef KV_HASHTAB_H
#define KV_HASHTAB_H

#include <stddef.h>
#include <stdint.h>

struct kv_handle;

typedef struct hashtab {
    struct kv_handle **buckets;
    size_t nbuckets;   /* always a power of two */
    size_t n;
} hashtab;

uint64_t ht_hash(const void *key, size_t klen);
int ht_init(hashtab *t, size_t nbuckets);
void ht_destroy(hashtab *t);   /* frees the bucket array only */
struct kv_handle *ht_find(const hashtab *t, const void *key, size_t klen, uint64_t hash);
void ht_insert(hashtab *t, struct kv_handle *e);
void ht_remove(hashtab *t, struct kv_handle *e);

#endif
