#include <string.h>

#include "kv_internal.h"

void stats_init(statbox *s)
{
    pthread_mutex_init(&s->mu, NULL);
    s->hits = s->misses = s->evictions = s->expired = 0;
}

void stats_destroy(statbox *s)
{
    pthread_mutex_destroy(&s->mu);
}

/* Bump one counter. Callers hold the cache lock (lock order: cache lock, then s->mu). */
void stats_add(statbox *s, uint64_t *counter)
{
    pthread_mutex_lock(&s->mu);
    (*counter)++;
    pthread_mutex_unlock(&s->mu);
}

void stats_note_eviction(statbox *s)
{
    stats_add(s, &s->evictions);
}

/* Copy the counters. Caller holds s->mu. */
void stats_snapshot(statbox *s, kv_stats *out)
{
    out->hits = s->hits;
    out->misses = s->misses;
    out->evictions = s->evictions;
    out->expired = s->expired;
}
