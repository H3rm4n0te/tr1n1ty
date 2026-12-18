/* Hidden tests for the TTL / injectable clock feature. */
#include "common.h"

static uint64_t g_now;
static uint64_t test_clock(void *ud)
{
    return *(uint64_t *)ud;
}

static kv_cache *mk(size_t cap, evlog *log)
{
    kv_cache *c = kv_create(cap);
    CHECK(c);
    kv_set_clock(c, test_clock, &g_now);
    if (log)
        kv_set_evict_callback(c, ht_log_cb, log);
    return c;
}

static int ttl_put(kv_cache *c, const char *k, const char *v, uint64_t ttl)
{
    return kv_put_ttl(c, k, strlen(k), v, strlen(v), ttl);
}

static void t_ttl_boundary(void)
{
    evlog log = {0};
    g_now = 1000;
    kv_cache *c = mk(1000, &log);
    CHECK_EQ(ttl_put(c, "a", "va", 100), KV_OK);
    g_now = 1099;
    CHECK(ht_has(c, "a", "va"));
    g_now = 1100;
    CHECK(ht_absent(c, "a"));
    CHECK_EQ(log.n, 1);
    CHECK(strcmp(log.key[0], "a") == 0);
    CHECK_EQ(log.reason[0], KV_EVICT_EXPIRED);
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ(s.hits, 1);
    CHECK_EQ(s.misses, 1);
    CHECK_EQ(s.expired, 1);
    CHECK_EQ(s.evictions, 0);
    CHECK_EQ(s.count, 0);
    CHECK_EQ(s.bytes, 0);
    CHECK_EQ(ttl_put(c, "b", "vb", 1), KV_OK);
    CHECK(ht_has(c, "b", "vb"));
    g_now = 1101;
    CHECK(kv_acquire(c, "b", 1) == NULL);
    CHECK_EQ(log.n, 2);
    CHECK_EQ(log.reason[1], KV_EVICT_EXPIRED);
    kv_stats_get(c, &s);
    CHECK_EQ(s.hits, 2);
    CHECK_EQ(s.misses, 2);
    CHECK_EQ(s.expired, 2);
    /* expiry counted once only */
    CHECK(ht_absent(c, "b"));
    CHECK_EQ(log.n, 2);
    kv_stats_get(c, &s);
    CHECK_EQ(s.expired, 2);
    kv_destroy(c);
}

static void t_ttl_overwrite(void)
{
    evlog log = {0};
    g_now = 0;
    kv_cache *c = mk(1000, &log);
    CHECK_EQ(ttl_put(c, "a", "1", 50), KV_OK);
    g_now = 10;
    CHECK_EQ(ht_put(c, "a", "2"), KV_OK);          /* plain put removes the TTL */
    CHECK_EQ(ttl_put(c, "z", "zero", 0), KV_OK);   /* ttl 0 = never expires */
    g_now = 1000000;
    CHECK(ht_has(c, "a", "2"));
    CHECK(ht_has(c, "z", "zero"));

    g_now = 1000;
    CHECK_EQ(ht_put(c, "b", "plain"), KV_OK);
    CHECK_EQ(ttl_put(c, "b", "ttl", 20), KV_OK);   /* now expires at 1020 */
    g_now = 1019;
    CHECK(ht_has(c, "b", "ttl"));
    g_now = 1021;
    CHECK(ht_absent(c, "b"));

    g_now = 2000;
    CHECK_EQ(ttl_put(c, "c", "long", 100), KV_OK);
    g_now = 2050;
    CHECK_EQ(ttl_put(c, "c", "short", 10), KV_OK); /* deadline 2060 */
    g_now = 2059;
    CHECK(ht_has(c, "c", "short"));
    g_now = 2061;
    CHECK(ht_absent(c, "c"));
    CHECK_EQ(log.n, 2);
    for (int i = 0; i < log.n; i++)
        CHECK_EQ(log.reason[i], KV_EVICT_EXPIRED);

    /* overwriting an expired entry reports the old one as expired */
    g_now = 3000;
    CHECK_EQ(ttl_put(c, "d", "old", 10), KV_OK);
    g_now = 3011;
    CHECK_EQ(ht_put(c, "d", "new"), KV_OK);
    CHECK_EQ(log.n, 3);
    CHECK(strcmp(log.key[2], "d") == 0);
    CHECK_EQ(log.reason[2], KV_EVICT_EXPIRED);
    /* overwriting a live entry is not reported */
    CHECK_EQ(ttl_put(c, "d", "newer", 5), KV_OK);
    CHECK_EQ(log.n, 3);
    CHECK(ht_has(c, "d", "newer"));
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ(s.expired, 3);
    CHECK_EQ(s.count, 3);
    CHECK_EQ(s.bytes, 2 + 5 + 6);
    kv_destroy(c);
}

static void t_ttl_capacity(void)
{
    evlog log = {0};
    kv_stats s;
    /* 1: an expired entry is removed instead of evicting a live one, even if it was used recently */
    g_now = 0;
    kv_cache *c = mk(45, &log);
    CHECK_EQ(ttl_put(c, "a", "aaaaaaaaa", 100), KV_OK);
    CHECK_EQ(ht_put(c, "b", "bbbbbbbbb"), KV_OK);
    CHECK_EQ(ht_put(c, "c", "ccccccccc"), KV_OK);
    CHECK_EQ(ht_put(c, "d", "ddddddddd"), KV_OK);
    CHECK(ht_has(c, "a", "aaaaaaaaa"));
    g_now = 101;
    CHECK_EQ(ht_put(c, "e", "eeeeeeeee"), KV_OK);
    CHECK_EQ(log.n, 1);
    CHECK(strcmp(log.key[0], "a") == 0);
    CHECK_EQ(log.reason[0], KV_EVICT_EXPIRED);
    kv_stats_get(c, &s);
    CHECK_EQ(s.evictions, 0);
    CHECK_EQ(s.expired, 1);
    CHECK_EQ(s.count, 4);
    CHECK_EQ(s.bytes, 40);
    CHECK(ht_has(c, "b", "bbbbbbbbb"));
    kv_destroy(c);

    /* 2: all expired entries go first; LRU eviction only if still needed */
    memset(&log, 0, sizeof log);
    g_now = 0;
    c = mk(45, &log);
    CHECK_EQ(ttl_put(c, "x", "xxxxxxxxx", 50), KV_OK);
    CHECK_EQ(ht_put(c, "y", "yyyyyyyyy"), KV_OK);
    CHECK_EQ(ttl_put(c, "z", "zzzzzzzzz", 50), KV_OK);
    CHECK_EQ(ht_put(c, "w", "wwwwwwwww"), KV_OK);
    CHECK(ht_has(c, "x", "xxxxxxxxx"));
    CHECK(ht_has(c, "z", "zzzzzzzzz"));
    g_now = 51;
    CHECK_EQ(ht_put(c, "big", "bbbbbbbbbbbbbbbbb"), KV_OK); /* 20 bytes */
    CHECK_EQ(log.n, 2);
    CHECK(log.reason[0] == KV_EVICT_EXPIRED && log.reason[1] == KV_EVICT_EXPIRED);
    CHECK((strcmp(log.key[0], "x") == 0 && strcmp(log.key[1], "z") == 0) ||
          (strcmp(log.key[0], "z") == 0 && strcmp(log.key[1], "x") == 0));
    CHECK_EQ(ht_put(c, "v", "vvvvvvvvv"), KV_OK);            /* evicts y (LRU) */
    CHECK_EQ(log.n, 3);
    CHECK(strcmp(log.key[2], "y") == 0);
    CHECK_EQ(log.reason[2], KV_EVICT_CAPACITY);
    kv_stats_get(c, &s);
    CHECK_EQ(s.evictions, 1);
    CHECK_EQ(s.expired, 2);
    CHECK_EQ(s.count, 3);
    CHECK_EQ(s.bytes, 40);
    kv_destroy(c);

    /* 3: expired first, then LRU in the same put */
    memset(&log, 0, sizeof log);
    g_now = 0;
    c = mk(35, &log);
    CHECK_EQ(ttl_put(c, "p", "ppppppppp", 10), KV_OK);
    CHECK_EQ(ht_put(c, "q", "qqqqqqqqq"), KV_OK);
    CHECK_EQ(ht_put(c, "r", "rrrrrrrrr"), KV_OK);
    g_now = 11;
    CHECK_EQ(ht_put(c, "s", "sssssssssssssssssss"), KV_OK); /* 20 bytes */
    CHECK_EQ(log.n, 2);
    CHECK(strcmp(log.key[0], "p") == 0);
    CHECK_EQ(log.reason[0], KV_EVICT_EXPIRED);
    CHECK(strcmp(log.key[1], "q") == 0);
    CHECK_EQ(log.reason[1], KV_EVICT_CAPACITY);
    kv_stats_get(c, &s);
    CHECK_EQ(s.evictions, 1);
    CHECK_EQ(s.expired, 1);
    CHECK_EQ(s.count, 2);
    CHECK_EQ(s.bytes, 30);
    /* TOOBIG with a TTL leaves everything alone */
    CHECK_EQ(kv_put_ttl(c, "t", 1, "01234567890123456789012345678901234", 35, 5), KV_TOOBIG);
    CHECK_EQ(log.n, 2);
    kv_destroy(c);
}

static void t_ttl_lru_handle(void)
{
    evlog log = {0};
    kv_stats s;
    g_now = 0;
    kv_cache *c = mk(35, &log);
    /* reads do not extend the lifetime */
    CHECK_EQ(ttl_put(c, "a", "aaaaaaaa", 100), KV_OK);
    g_now = 60;
    CHECK(ht_has(c, "a", "aaaaaaaa"));
    g_now = 99;
    CHECK(ht_has(c, "a", "aaaaaaaa"));
    g_now = 101;
    CHECK(ht_absent(c, "a"));
    CHECK_EQ(log.n, 1);

    /* a live TTL entry takes part in LRU like any other */
    CHECK_EQ(ttl_put(c, "t", "ttttttttt", 1000), KV_OK);
    CHECK_EQ(ht_put(c, "b", "bbbbbbbbb"), KV_OK);
    CHECK_EQ(ht_put(c, "c", "ccccccccc"), KV_OK);
    CHECK(ht_has(c, "t", "ttttttttt"));
    CHECK_EQ(ht_put(c, "d", "ddddddddd"), KV_OK); /* evicts b */
    CHECK_EQ(log.n, 2);
    CHECK(strcmp(log.key[1], "b") == 0);
    CHECK_EQ(log.reason[1], KV_EVICT_CAPACITY);
    kv_destroy(c);

    /* handles survive expiry; kv_expire */
    memset(&log, 0, sizeof log);
    g_now = 500;
    c = mk(1000, &log);
    CHECK_EQ(kv_expire(c), 0);
    CHECK_EQ(ttl_put(c, "h", "held-value", 10), KV_OK);
    CHECK_EQ(ttl_put(c, "i", "other", 20), KV_OK);
    CHECK_EQ(ttl_put(c, "j", "later", 100), KV_OK);
    CHECK_EQ(ht_put(c, "k", "forever"), KV_OK);
    kv_handle *h = kv_acquire(c, "h", 1);
    CHECK(h);
    g_now = 521;
    CHECK_EQ(kv_expire(c), 2);
    CHECK_EQ(log.n, 2);
    CHECK(log.reason[0] == KV_EVICT_EXPIRED && log.reason[1] == KV_EVICT_EXPIRED);
    kv_stats_get(c, &s);
    CHECK_EQ(s.expired, 2);
    CHECK_EQ(s.count, 2);
    CHECK_EQ(s.bytes, 6 + 8);
    size_t n = 0;
    const char *v = kv_handle_value(h, &n);
    CHECK_EQ(n, 10);
    CHECK(memcmp(v, "held-value", 10) == 0);
    CHECK(kv_acquire(c, "h", 1) == NULL);
    kv_release(c, h);
    CHECK_EQ(kv_expire(c), 0);

    /* deleting an expired entry: KV_NOTFOUND, reported as expired, no hit/miss */
    kv_stats_get(c, &s);
    uint64_t hits = s.hits, misses = s.misses;
    g_now = 601;
    CHECK_EQ(kv_delete(c, "j", 1), KV_NOTFOUND);
    CHECK_EQ(log.n, 3);
    CHECK(strcmp(log.key[2], "j") == 0);
    CHECK_EQ(log.reason[2], KV_EVICT_EXPIRED);
    kv_stats_get(c, &s);
    CHECK_EQ(s.expired, 3);
    CHECK_EQ(s.hits, hits);
    CHECK_EQ(s.misses, misses);
    CHECK_EQ(s.count, 1);
    CHECK_EQ(kv_delete(c, "k", 1), KV_OK);
    CHECK_EQ(log.n, 3);
    kv_destroy(c);
}

static void sleep_ms(long ms)
{
    struct timespec ts = {ms / 1000, (ms % 1000) * 1000000L};
    while (nanosleep(&ts, &ts) != 0)
        ;
}

static void t_ttl_edge(void)
{
    g_now = 10;
    kv_cache *c = mk(1000, NULL);
    CHECK_EQ(ttl_put(c, "a", "1", UINT64_MAX), KV_OK);       /* overflows: never expires */
    CHECK_EQ(ttl_put(c, "b", "2", UINT64_MAX - 5), KV_OK);   /* overflows: never expires */
    CHECK_EQ(ttl_put(c, "c", "3", UINT64_MAX - 10), KV_OK);  /* deadline UINT64_MAX exactly */
    g_now = UINT64_MAX - 1;
    CHECK(ht_has(c, "a", "1"));
    CHECK(ht_has(c, "b", "2"));
    CHECK(ht_has(c, "c", "3"));
    g_now = UINT64_MAX;
    CHECK(ht_has(c, "a", "1"));
    CHECK(ht_has(c, "b", "2"));
    CHECK(ht_absent(c, "c"));
    /* argument checks */
    CHECK_EQ(kv_put_ttl(NULL, "x", 1, "y", 1, 5), KV_INVAL);
    CHECK_EQ(kv_put_ttl(c, "x", 0, "y", 1, 5), KV_INVAL);
    CHECK_EQ(kv_put_ttl(c, "x", 1, NULL, 1, 5), KV_INVAL);
    CHECK_EQ(kv_put_ttl(c, "x", 1, NULL, 0, 5), KV_OK);
    CHECK_EQ(kv_expire(NULL), 0);

    /* back to the default (monotonic, milliseconds) clock */
    kv_set_clock(c, NULL, NULL);
    CHECK_EQ(ttl_put(c, "d", "4", 60000), KV_OK);
    CHECK_EQ(ttl_put(c, "e", "5", 1), KV_OK);
    sleep_ms(30);
    CHECK(ht_has(c, "d", "4"));
    CHECK(ht_absent(c, "e"));
    kv_destroy(c);

    /* a new cache uses the default clock */
    c = kv_create(100);
    CHECK_EQ(kv_put_ttl(c, "f", 1, "6", 1, 5000), KV_OK);
    CHECK_EQ(kv_put_ttl(c, "g", 1, "7", 1, 2), KV_OK);
    sleep_ms(30);
    CHECK_EQ(kv_expire(c), 1);
    CHECK(ht_has(c, "f", "6"));
    kv_destroy(c);
}

/* ---------- stress with TTLs, a moving clock and a re-entrant callback ---------- */
#define TS_THREADS 5
#define TS_OPS 3000
#define TS_KEYS 150
#define TS_CAP 1500
static kv_cache *g_c;
static atomic_ullong ts_clock;
static atomic_ulong ts_cap, ts_exp, ts_lookups;

static uint64_t ts_clock_fn(void *ud)
{
    (void)ud;
    return atomic_load(&ts_clock);
}

static void ts_cb(void *ud, const void *key, size_t klen, const void *val, size_t vlen,
                  kv_evict_reason reason)
{
    (void)ud;
    char k[16];
    CHECK(klen > 1 && klen < sizeof k);
    memcpy(k, key, klen);
    k[klen] = 0;
    CHECK(ht_check_val(val, vlen, (uint32_t)strtoul(k + 1, NULL, 10)));
    if (reason == KV_EVICT_CAPACITY)
        atomic_fetch_add(&ts_cap, 1);
    else if (reason == KV_EVICT_EXPIRED)
        atomic_fetch_add(&ts_exp, 1);
    else
        CHECK(!"bad reason");
    kv_stats s;
    kv_stats_get(g_c, &s);
    CHECK(s.bytes <= TS_CAP);
}

static void *ts_worker(void *arg)
{
    uint64_t s = (uint64_t)(uintptr_t)arg * 104729 + 5;
    unsigned char v[40];
    kv_handle *held = NULL;
    uint32_t held_k = 0;
    unsigned long lookups = 0;
    for (int i = 0; i < TS_OPS; i++) {
        atomic_fetch_add(&ts_clock, 1);
        uint32_t k = ht_rand(&s) % TS_KEYS;
        char key[16];
        snprintf(key, sizeof key, "t%u", k);
        uint32_t op = ht_rand(&s) % 100;
        if (op < 40) {
            size_t len = ht_make_val(v, k, ht_rand(&s), 8 + ht_rand(&s) % 33);
            uint64_t ttl = ht_rand(&s) % 4 ? 1 + ht_rand(&s) % 200 : 0;
            CHECK_EQ(kv_put_ttl(g_c, key, strlen(key), v, len, ttl), KV_OK);
        } else if (op < 70) {
            void *out;
            size_t n;
            lookups++;
            if (kv_get(g_c, key, strlen(key), &out, &n) == KV_OK) {
                CHECK(ht_check_val(out, n, k));
                free(out);
            }
        } else if (op < 88) {
            if (held) {
                size_t n;
                const void *hv = kv_handle_value(held, &n);
                CHECK(ht_check_val(hv, n, held_k));
                kv_release(g_c, held);
            }
            held = kv_acquire(g_c, key, strlen(key));
            held_k = k;
            lookups++;
        } else if (op < 95) {
            kv_delete(g_c, key, strlen(key));
        } else {
            kv_expire(g_c);
        }
    }
    if (held)
        kv_release(g_c, held);
    atomic_fetch_add(&ts_lookups, lookups);
    return NULL;
}

static void t_ttl_stress(void)
{
    g_c = kv_create(TS_CAP);
    kv_set_clock(g_c, ts_clock_fn, NULL);
    kv_set_evict_callback(g_c, ts_cb, NULL);
    pthread_t t[TS_THREADS];
    for (uintptr_t i = 0; i < TS_THREADS; i++)
        pthread_create(&t[i], NULL, ts_worker, (void *)i);
    for (int i = 0; i < TS_THREADS; i++)
        pthread_join(t[i], NULL);
    atomic_fetch_add(&ts_clock, 1000);
    kv_expire(g_c);
    kv_stats s;
    kv_stats_get(g_c, &s);
    CHECK_EQ(s.evictions, atomic_load(&ts_cap));
    CHECK_EQ(s.expired, atomic_load(&ts_exp));
    CHECK(s.expired > 0);
    CHECK(s.evictions > 0);
    CHECK_EQ(s.hits + s.misses, atomic_load(&ts_lookups));
    size_t count = 0, bytes = 0;
    for (uint32_t k = 0; k < TS_KEYS; k++) {
        char key[16];
        snprintf(key, sizeof key, "t%u", k);
        void *out;
        size_t n;
        if (kv_get(g_c, key, strlen(key), &out, &n) == KV_OK) {
            CHECK(ht_check_val(out, n, k));
            count++;
            bytes += strlen(key) + n;
            free(out);
        }
    }
    CHECK_EQ(s.count, count);
    CHECK_EQ(s.bytes, bytes);
    kv_destroy(g_c);
}

static const ht_test TESTS[] = {
    {"ttl_boundary", t_ttl_boundary},
    {"ttl_overwrite", t_ttl_overwrite},
    {"ttl_capacity", t_ttl_capacity},
    {"ttl_lru_handle", t_ttl_lru_handle},
    {"ttl_edge", t_ttl_edge},
    {"ttl_stress", t_ttl_stress},
    {NULL, NULL},
};

int main(int argc, char **argv)
{
    return ht_main(TESTS, argc, argv);
}
