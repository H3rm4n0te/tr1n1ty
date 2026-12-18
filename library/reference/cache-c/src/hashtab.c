#include "hashtab.h"

#include <stdlib.h>
#include <string.h>

#include "kv_internal.h"

/* FNV-1a, 64 bit. */
uint64_t ht_hash(const void *key, size_t klen)
{
    const unsigned char *p = key;
    uint64_t h = 1469598103934665603ULL;
    for (size_t i = 0; i < klen; i++) {
        h ^= p[i];
        h *= 1099511628211ULL;
    }
    return h;
}

int ht_init(hashtab *t, size_t nbuckets)
{
    size_t nb = 8;
    while (nb < nbuckets)
        nb <<= 1;
    t->buckets = calloc(nb, sizeof *t->buckets);
    if (!t->buckets)
        return -1;
    t->nbuckets = nb;
    t->n = 0;
    return 0;
}

void ht_destroy(hashtab *t)
{
    free(t->buckets);
    t->buckets = NULL;
    t->nbuckets = t->n = 0;
}

kv_entry *ht_find(const hashtab *t, const void *key, size_t klen, uint64_t hash)
{
    for (kv_entry *e = t->buckets[hash & (t->nbuckets - 1)]; e; e = e->hnext)
        if (e->hash == hash && e->klen == klen && memcmp(e->key, key, klen) == 0)
            return e;
    return NULL;
}

/* Double the bucket array. On allocation failure the table simply stays smaller. */
static void ht_grow(hashtab *t)
{
    size_t nb = t->nbuckets * 2;
    kv_entry **nbk = calloc(nb, sizeof *nbk);
    if (!nbk)
        return;
    for (size_t i = 0; i < t->nbuckets; i++) {
        kv_entry *e = t->buckets[i];
        while (e) {
            kv_entry *next = e->hnext;
            size_t j = e->hash & (nb - 1);
            e->hnext = nbk[j];
            nbk[j] = e;
            e = next;
        }
    }
    free(t->buckets);
    t->buckets = nbk;
    t->nbuckets = nb;
}

void ht_insert(hashtab *t, kv_entry *e)
{
    if (t->n + 1 > t->nbuckets)
        ht_grow(t);
    size_t i = e->hash & (t->nbuckets - 1);
    e->hnext = t->buckets[i];
    t->buckets[i] = e;
    t->n++;
}

void ht_remove(hashtab *t, kv_entry *e)
{
    kv_entry **pp = &t->buckets[e->hash & (t->nbuckets - 1)];
    while (*pp && *pp != e)
        pp = &(*pp)->hnext;
    if (*pp) {
        *pp = e->hnext;
        e->hnext = NULL;
        t->n--;
    }
}
