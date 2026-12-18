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

void stats_note_eviction(statbox *s)
{
    pthread_mutex_lock(&s->mu);
    s->evictions++;
    pthread_mutex_unlock(&s->mu);
}

/* Copy the counters. Caller holds s->mu. */
void stats_snapshot(statbox *s, kv_stats *out)
{
    out->hits = s->hits;
    out->misses = s->misses;
    out->evictions = s->evictions;
    out->expired = s->expired;
}
