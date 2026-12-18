/* API/ABI compatibility: the original declarations must be unchanged. Built with -Werror. */
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>

#include "kvcache.h"

_Static_assert(KV_OK == 0 && KV_NOTFOUND == -1 && KV_INVAL == -2 && KV_NOMEM == -3 &&
                   KV_TOOBIG == -4, "status codes");
_Static_assert(KV_EVICT_CAPACITY == 1, "reason code");
_Static_assert(sizeof(kv_stats) == 4 * sizeof(uint64_t) + 3 * sizeof(size_t), "kv_stats size");
_Static_assert(offsetof(kv_stats, hits) == 0, "hits");
_Static_assert(offsetof(kv_stats, misses) == 8, "misses");
_Static_assert(offsetof(kv_stats, evictions) == 16, "evictions");
_Static_assert(offsetof(kv_stats, expired) == 24, "expired");
_Static_assert(offsetof(kv_stats, count) == 32, "count");
_Static_assert(offsetof(kv_stats, bytes) == 32 + sizeof(size_t), "bytes");
_Static_assert(offsetof(kv_stats, capacity) == 32 + 2 * sizeof(size_t), "capacity");

static void cb(void *ud, const void *key, size_t klen, const void *val, size_t vlen,
               kv_evict_reason reason)
{
    (void)ud; (void)key; (void)klen; (void)val; (void)vlen; (void)reason;
}

int main(void)
{
    kv_cache *(*p_create)(size_t) = kv_create;
    void (*p_destroy)(kv_cache *) = kv_destroy;
    void (*p_setcb)(kv_cache *, kv_evict_fn, void *) = kv_set_evict_callback;
    int (*p_put)(kv_cache *, const void *, size_t, const void *, size_t) = kv_put;
    int (*p_get)(kv_cache *, const void *, size_t, void **, size_t *) = kv_get;
    int (*p_del)(kv_cache *, const void *, size_t) = kv_delete;
    kv_handle *(*p_acq)(kv_cache *, const void *, size_t) = kv_acquire;
    const void *(*p_hv)(const kv_handle *, size_t *) = kv_handle_value;
    void (*p_rel)(kv_cache *, kv_handle *) = kv_release;
    void (*p_stats)(kv_cache *, kv_stats *) = kv_stats_get;
    kv_evict_fn f = cb;

    kv_cache *c = p_create(100);
    p_setcb(c, f, NULL);
    if (p_put(c, "k", 1, "v", 1) != KV_OK)
        return 1;
    void *v;
    size_t n;
    if (p_get(c, "k", 1, &v, &n) != KV_OK || n != 1)
        return 1;
    free(v);
    kv_handle *h = p_acq(c, "k", 1);
    if (!h || p_hv(h, &n) == NULL)
        return 1;
    p_rel(c, h);
    if (p_del(c, "k", 1) != KV_OK)
        return 1;
    kv_stats s;
    p_stats(c, &s);
    p_destroy(c);
    printf("PASS api\n");
    return 0;
}
