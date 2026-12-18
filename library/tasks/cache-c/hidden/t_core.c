/* Hidden regression tests for the existing API (bug fixes). */
#include "common.h"

/* ---------- handles stay valid after eviction (use-after-free) ---------- */
static void t_handle_after_evict(void)
{
    char big[32];
    kv_cache *c = kv_create(100);
    CHECK_EQ(kv_put(c, "a", 1, ht_fill(big, 20, 'A'), 20), KV_OK);
    kv_handle *h1 = kv_acquire(c, "a", 1);
    kv_handle *h2 = kv_acquire(c, "a", 1);
    CHECK(h1 && h2);
    for (int i = 0; i < 40; i++) {
        char k[16];
        snprintf(k, sizeof k, "k%02d", i);
        CHECK_EQ(kv_put(c, k, strlen(k), ht_fill(big, 20, (char)('a' + i % 26)), 20), KV_OK);
    }
    CHECK(ht_absent(c, "a"));
    size_t n = 0;
    const char *v = kv_handle_value(h1, &n);
    CHECK_EQ(n, 20);
    CHECK(memcmp(v, ht_fill(big, 20, 'A'), 20) == 0);
    kv_release(c, h1);
    for (int i = 0; i < 40; i++) {
        char k[16];
        snprintf(k, sizeof k, "z%02d", i);
        CHECK_EQ(kv_put(c, k, strlen(k), ht_fill(big, 20, 'z'), 20), KV_OK);
    }
    v = kv_handle_value(h2, &n);
    CHECK_EQ(n, 20);
    CHECK(memcmp(v, ht_fill(big, 20, 'A'), 20) == 0);
    kv_release(c, h2);
    CHECK_EQ(kv_put(c, "a", 1, "again", 5), KV_OK);
    CHECK(ht_has(c, "a", "again"));
    kv_destroy(c);
}

/* ---------- handles stay valid after delete and overwrite ---------- */
static void t_handle_after_delete_overwrite(void)
{
    kv_cache *c = kv_create(1000);
    CHECK_EQ(ht_put(c, "d", "delete-me"), KV_OK);
    kv_handle *hd = kv_acquire(c, "d", 1);
    CHECK(hd);
    CHECK_EQ(kv_delete(c, "d", 1), KV_OK);
    CHECK(kv_acquire(c, "d", 1) == NULL);
    size_t n = 0;
    const char *v = kv_handle_value(hd, &n);
    CHECK_EQ(n, 9);
    CHECK(memcmp(v, "delete-me", 9) == 0);
    kv_release(c, hd);
    CHECK_EQ(kv_delete(c, "d", 1), KV_NOTFOUND);

    CHECK_EQ(ht_put(c, "o", "old-value"), KV_OK);
    kv_handle *ho = kv_acquire(c, "o", 1);
    CHECK(ho);
    CHECK_EQ(ht_put(c, "o", "new"), KV_OK);
    CHECK(ht_has(c, "o", "new"));
    v = kv_handle_value(ho, &n);
    CHECK_EQ(n, 9);
    CHECK(memcmp(v, "old-value", 9) == 0);
    kv_handle *hn = kv_acquire(c, "o", 1);
    CHECK(hn);
    v = kv_handle_value(hn, &n);
    CHECK_EQ(n, 3);
    CHECK(memcmp(v, "new", 3) == 0);
    CHECK_EQ(ht_put(c, "o", "third"), KV_OK);
    kv_release(c, ho);
    v = kv_handle_value(hn, &n);
    CHECK(n == 3 && memcmp(v, "new", 3) == 0);
    kv_release(c, hn);
    CHECK(ht_has(c, "o", "third"));
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ(s.count, 1);
    CHECK_EQ(s.bytes, 6);
    kv_destroy(c);
}

/* ---------- capacity accounting is exact ---------- */
static void t_exact_capacity(void)
{
    char v[80];
    kv_cache *c = kv_create(64);
    evlog log = {0};
    kv_set_evict_callback(c, ht_log_cb, &log);
    for (int i = 0; i < 4; i++) {
        char k[16];
        snprintf(k, sizeof k, "k%d", i);
        CHECK_EQ(kv_put(c, k, 2, ht_fill(v, 14, 'v'), 14), KV_OK); /* 16 bytes each */
    }
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ(log.n, 0);
    CHECK_EQ(s.evictions, 0);
    CHECK_EQ(s.count, 4);
    CHECK_EQ(s.bytes, 64);
    CHECK_EQ(kv_put(c, "k4", 2, v, 14), KV_OK); /* exactly one eviction: k0 */
    kv_stats_get(c, &s);
    CHECK_EQ(log.n, 1);
    CHECK(strcmp(log.key[0], "k0") == 0);
    CHECK_EQ(s.evictions, 1);
    CHECK_EQ(s.count, 4);
    CHECK_EQ(s.bytes, 64);
    /* 32-byte entry: k1 and k2 must go (48 + 32 > 64, 32 + 32 == 64 fits) */
    CHECK_EQ(kv_put(c, "X", 1, ht_fill(v, 31, 'x'), 31), KV_OK);
    kv_stats_get(c, &s);
    CHECK_EQ(log.n, 3);
    CHECK(strcmp(log.key[1], "k1") == 0);
    CHECK(strcmp(log.key[2], "k2") == 0);
    CHECK_EQ(s.evictions, 3);
    CHECK_EQ(s.count, 3);
    CHECK_EQ(s.bytes, 64);
    /* an entry of exactly the capacity replaces everything */
    CHECK_EQ(kv_put(c, "Y", 1, ht_fill(v, 63, 'y'), 63), KV_OK);
    kv_stats_get(c, &s);
    CHECK_EQ(s.count, 1);
    CHECK_EQ(s.bytes, 64);
    CHECK(ht_has(c, "Y", ht_fill(v, 63, 'y')));
    kv_destroy(c);
}

static void t_exact_capacity2(void)
{
    char v[80];
    kv_cache *c = kv_create(10);
    CHECK_EQ(kv_put(c, "a", 1, ht_fill(v, 9, 'a'), 9), KV_OK);
    CHECK(ht_has(c, "a", ht_fill(v, 9, 'a')));
    CHECK_EQ(kv_put(c, "b", 1, ht_fill(v, 10, 'b'), 10), KV_TOOBIG);
    CHECK(ht_has(c, "a", ht_fill(v, 9, 'a')));
    CHECK_EQ(kv_put(c, "a", 1, ht_fill(v, 10, 'a'), 10), KV_TOOBIG);
    CHECK(ht_has(c, "a", ht_fill(v, 9, 'a')));
    kv_destroy(c);

    c = kv_create(60);
    CHECK_EQ(kv_put(c, "p", 1, ht_fill(v, 29, 'p'), 29), KV_OK);
    CHECK_EQ(kv_put(c, "q", 1, ht_fill(v, 29, 'q'), 29), KV_OK);
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ(s.count, 2);
    CHECK_EQ(s.bytes, 60);
    /* overwrite with a value of the same size must not evict the other entry */
    CHECK_EQ(kv_put(c, "p", 1, ht_fill(v, 29, 'P'), 29), KV_OK);
    kv_stats_get(c, &s);
    CHECK_EQ(s.count, 2);
    CHECK_EQ(s.evictions, 0);
    CHECK(ht_has(c, "q", ht_fill(v, 29, 'q')));
    kv_destroy(c);
}

/* ---------- no leaks (run with LeakSanitizer) ---------- */
static int leak_cb_calls;
static void leak_cb(void *ud, const void *key, size_t klen, const void *val, size_t vlen,
                    kv_evict_reason reason)
{
    (void)ud; (void)key; (void)klen; (void)val; (void)vlen; (void)reason;
    leak_cb_calls++;
}

static void t_no_leaks(void)
{
    char v[64];
    kv_cache *c = kv_create(400);
    for (int i = 0; i < 300; i++) {
        char k[16];
        snprintf(k, sizeof k, "k%d", i % 7);
        CHECK_EQ(kv_put(c, k, strlen(k), ht_fill(v, (size_t)(i % 13 + 1), 'o'), (size_t)(i % 13 + 1)), KV_OK);
    }
    kv_set_evict_callback(c, leak_cb, NULL);
    CHECK_EQ(ht_put(c, "k3", "replaced"), KV_OK);
    CHECK_EQ(kv_delete(c, "k4", 2), KV_OK);
    for (int i = 0; i < 200; i++) {
        char k[16];
        snprintf(k, sizeof k, "e%d", i);
        CHECK_EQ(kv_put(c, k, strlen(k), ht_fill(v, 30, 'e'), 30), KV_OK);
    }
    CHECK(leak_cb_calls > 0);
    CHECK_EQ(kv_put(c, "empty", 5, "", 0), KV_OK);
    for (int i = 0; i < 50; i++)
        CHECK_EQ(ht_put(c, "same", i % 2 ? "x" : "a longer value"), KV_OK);
    kv_destroy(c);
}

/* ---------- empty values ---------- */
static void t_empty_value(void)
{
    kv_cache *c = kv_create(100);
    CHECK_EQ(kv_put(c, "e", 1, NULL, 0), KV_OK);
    CHECK_EQ(kv_put(c, "f", 1, "ignored", 0), KV_OK);
    CHECK_EQ(kv_put(c, "g", 1, NULL, 3), KV_INVAL);
    void *v = NULL;
    size_t n = 99;
    CHECK_EQ(kv_get(c, "e", 1, &v, &n), KV_OK);
    CHECK(v != NULL);
    CHECK_EQ(n, 0);
    free(v);
    v = NULL;
    n = 99;
    CHECK_EQ(kv_get(c, "f", 1, &v, &n), KV_OK);
    CHECK(v != NULL);
    CHECK_EQ(n, 0);
    free(v);
    kv_handle *h = kv_acquire(c, "e", 1);
    CHECK(h);
    n = 99;
    CHECK(kv_handle_value(h, &n) != NULL);
    CHECK_EQ(n, 0);
    kv_release(c, h);
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ(s.count, 2);
    CHECK_EQ(s.bytes, 2);
    CHECK_EQ(s.hits, 3);
    CHECK_EQ(ht_put(c, "e", "abc"), KV_OK);
    CHECK(ht_has(c, "e", "abc"));
    CHECK_EQ(kv_put(c, "e", 1, NULL, 0), KV_OK);
    CHECK(ht_has(c, "e", ""));
    /* a key alone may fill the whole cache */
    kv_cache *c2 = kv_create(4);
    CHECK_EQ(kv_put(c2, "four", 4, NULL, 0), KV_OK);
    CHECK(ht_has(c2, "four", ""));
    CHECK_EQ(kv_put(c2, "fiver", 5, NULL, 0), KV_TOOBIG);
    kv_destroy(c2);
    kv_destroy(c);
}

/* ---------- callback may call back into the cache ---------- */
typedef struct reent {
    kv_cache *c;
    int calls;
    int get_rc;
    char got[16];
    size_t stats_count;
    char key[16];
    int other_rc;
} reent;

static void *reent_other(void *arg)
{
    reent *r = arg;
    void *v = NULL;
    size_t n = 0;
    r->other_rc = kv_get(r->c, "keep", 4, &v, &n);
    free(v);
    return NULL;
}

static void reent_cb(void *ud, const void *key, size_t klen, const void *val, size_t vlen,
                     kv_evict_reason reason)
{
    reent *r = ud;
    r->calls++;
    CHECK_EQ(reason, KV_EVICT_CAPACITY);
    CHECK(klen < sizeof r->key);
    memcpy(r->key, key, klen);
    r->key[klen] = 0;
    CHECK_EQ(vlen, 8);
    CHECK(memcmp(val, "vvvvvvvv", 8) == 0);
    kv_stats s;
    kv_stats_get(r->c, &s);
    r->stats_count = s.count;
    void *v = NULL;
    size_t n = 0;
    r->get_rc = kv_get(r->c, "keep", 4, &v, &n);
    if (r->get_rc == KV_OK) {
        CHECK(n < sizeof r->got);
        memcpy(r->got, v, n);
        r->got[n] = 0;
        free(v);
    }
    kv_handle *h = kv_acquire(r->c, "keep", 4);
    CHECK(h);
    kv_release(r->c, h);
    /* no lock may be held: another thread must be able to use the cache right now */
    pthread_t t;
    CHECK(pthread_create(&t, NULL, reent_other, r) == 0);
    pthread_join(t, NULL);
    CHECK_EQ(r->other_rc, KV_OK);
}

static void t_callback_reentrant(void)
{
    reent r = {0};
    r.c = kv_create(45);
    kv_set_evict_callback(r.c, reent_cb, &r);
    CHECK_EQ(ht_put(r.c, "keep", "vvvvvv"), KV_OK);   /* 10 */
    CHECK_EQ(ht_put(r.c, "k1", "vvvvvvvv"), KV_OK);   /* 10 */
    CHECK_EQ(ht_put(r.c, "k2", "vvvvvvvv"), KV_OK);   /* 10 */
    CHECK_EQ(ht_put(r.c, "k3", "vvvvvvvv"), KV_OK);   /* 10 */
    CHECK(ht_has(r.c, "keep", "vvvvvv"));
    CHECK_EQ(ht_put(r.c, "k4", "vvvvvvvv"), KV_OK);   /* evicts k1 */
    CHECK_EQ(r.calls, 1);
    CHECK(strcmp(r.key, "k1") == 0);
    CHECK_EQ(r.get_rc, KV_OK);
    CHECK(strcmp(r.got, "vvvvvv") == 0);
    CHECK(r.stats_count >= 3 && r.stats_count <= 4);
    CHECK_EQ(ht_put(r.c, "k5", "vvvvvvvv"), KV_OK);   /* evicts k2 (keep was used in the callback) */
    CHECK_EQ(r.calls, 2);
    CHECK(strcmp(r.key, "k2") == 0);
    kv_destroy(r.c);
}

/* ---------- statistics are exact ---------- */
static void t_stats_exact(void)
{
    char v[32];
    kv_cache *c = kv_create(50);
    CHECK_EQ(kv_put(c, "a", 1, ht_fill(v, 9, 'a'), 9), KV_OK);
    CHECK_EQ(kv_put(c, "b", 1, ht_fill(v, 9, 'b'), 9), KV_OK);
    CHECK_EQ(kv_put(c, "c", 1, ht_fill(v, 9, 'c'), 9), KV_OK);
    CHECK(ht_has(c, "a", ht_fill(v, 9, 'a')));        /* hit */
    CHECK(ht_absent(c, "x"));                          /* miss */
    kv_handle *h = kv_acquire(c, "b", 1);              /* hit */
    CHECK(h);
    kv_release(c, h);
    CHECK(kv_acquire(c, "y", 1) == NULL);              /* miss */
    CHECK_EQ(kv_put(c, "a", 1, ht_fill(v, 19, 'A'), 19), KV_OK);
    CHECK_EQ(kv_delete(c, "c", 1), KV_OK);
    CHECK_EQ(kv_delete(c, "c", 1), KV_NOTFOUND);
    CHECK_EQ(kv_put(c, "d", 1, ht_fill(v, 19, 'd'), 19), KV_OK);
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ(s.count, 3);
    CHECK_EQ(s.bytes, 50);
    CHECK_EQ(s.evictions, 0);
    CHECK_EQ(kv_put(c, "e", 1, ht_fill(v, 9, 'e'), 9), KV_OK);   /* evicts b */
    CHECK_EQ(kv_put(c, "z", 1, NULL, 0), KV_OK);                   /* evicts a */
    kv_stats_get(c, &s);
    CHECK_EQ(s.hits, 2);
    CHECK_EQ(s.misses, 2);
    CHECK_EQ(s.evictions, 2);
    CHECK_EQ(s.expired, 0);
    CHECK_EQ(s.count, 3);
    CHECK_EQ(s.bytes, 31);
    CHECK_EQ(s.capacity, 50);
    CHECK(ht_absent(c, "a"));
    CHECK(ht_absent(c, "b"));
    CHECK(ht_has(c, "d", ht_fill(v, 19, 'd')));
    kv_destroy(c);
}

/* ---------- concurrency (run under ThreadSanitizer) ---------- */
static kv_cache *g_c;

static void *lo_writer(void *arg)
{
    uint64_t s = (uint64_t)(uintptr_t)arg + 1;
    unsigned char v[40];
    for (int i = 0; i < 3000; i++) {
        uint32_t k = ht_rand(&s) % 5000;
        char key[16];
        snprintf(key, sizeof key, "w%u", k);
        size_t len = ht_make_val(v, k, (uint32_t)i, 8 + ht_rand(&s) % 30);
        CHECK_EQ(kv_put(g_c, key, strlen(key), v, len), KV_OK);
    }
    return NULL;
}

static void *lo_reader(void *arg)
{
    (void)arg;
    for (int i = 0; i < 3000; i++) {
        kv_stats s;
        kv_stats_get(g_c, &s);
        CHECK(s.bytes <= s.capacity);
        CHECK(s.count <= s.bytes / 9 + 1);
    }
    return NULL;
}

static void t_stats_vs_eviction(void)
{
    g_c = kv_create(600);
    pthread_t t[4];
    for (uintptr_t i = 0; i < 3; i++)
        pthread_create(&t[i], NULL, lo_writer, (void *)i);
    pthread_create(&t[3], NULL, lo_reader, NULL);
    for (int i = 0; i < 4; i++)
        pthread_join(t[i], NULL);
    kv_stats s;
    kv_stats_get(g_c, &s);
    CHECK(s.evictions > 100);
    CHECK(s.bytes <= 600);
    kv_destroy(g_c);
}

static void *cr_worker(void *arg)
{
    uint64_t s = (uint64_t)(uintptr_t)arg * 977 + 3;
    uint64_t *res = calloc(2, sizeof *res); /* hits, misses */
    for (int i = 0; i < 5000; i++) {
        uint32_t k = ht_rand(&s) % 150;
        char key[16];
        snprintf(key, sizeof key, "c%u", k);
        if (ht_rand(&s) % 2) {
            void *v;
            size_t n;
            int rc = kv_get(g_c, key, strlen(key), &v, &n);
            if (rc == KV_OK) {
                CHECK(k < 100 && ht_check_val(v, n, k));
                free(v);
                res[0]++;
            } else {
                CHECK(k >= 100 && rc == KV_NOTFOUND);
                res[1]++;
            }
        } else {
            kv_handle *h = kv_acquire(g_c, key, strlen(key));
            if (h) {
                size_t n;
                const void *v = kv_handle_value(h, &n);
                CHECK(k < 100 && ht_check_val(v, n, k));
                kv_release(g_c, h);
                res[0]++;
            } else {
                CHECK(k >= 100);
                res[1]++;
            }
        }
    }
    return res;
}

static void t_counter_race(void)
{
    g_c = kv_create(1 << 20);
    unsigned char v[40];
    for (uint32_t k = 0; k < 100; k++) {
        char key[16];
        snprintf(key, sizeof key, "c%u", k);
        CHECK_EQ(kv_put(g_c, key, strlen(key), v, ht_make_val(v, k, 1, 8 + k % 30)), KV_OK);
    }
    pthread_t t[4];
    for (uintptr_t i = 0; i < 4; i++)
        pthread_create(&t[i], NULL, cr_worker, (void *)i);
    uint64_t hits = 0, misses = 0;
    for (int i = 0; i < 4; i++) {
        uint64_t *r;
        pthread_join(t[i], (void **)&r);
        hits += r[0];
        misses += r[1];
        free(r);
    }
    kv_stats s;
    kv_stats_get(g_c, &s);
    CHECK_EQ(s.hits, hits);
    CHECK_EQ(s.misses, misses);
    CHECK_EQ(s.count, 100);
    kv_destroy(g_c);
}

/* ---------- mixed stress ---------- */
#define ST_THREADS 6
#define ST_OPS 4000
#define ST_KEYS 200
#define ST_CAP 2000
static atomic_ulong st_cb_capacity, st_cb_other, st_lookups;

static void st_cb(void *ud, const void *key, size_t klen, const void *val, size_t vlen,
                  kv_evict_reason reason)
{
    (void)ud;
    char k[16];
    CHECK(klen > 1 && klen < sizeof k);
    memcpy(k, key, klen);
    k[klen] = 0;
    uint32_t id = (uint32_t)strtoul(k + 1, NULL, 10);
    CHECK(ht_check_val(val, vlen, id));
    if (reason == KV_EVICT_CAPACITY)
        atomic_fetch_add(&st_cb_capacity, 1);
    else
        atomic_fetch_add(&st_cb_other, 1);
}

static void *st_worker(void *arg)
{
    uint64_t s = (uint64_t)(uintptr_t)arg * 7919 + 11;
    kv_handle *held[4] = {0};
    uint32_t held_k[4] = {0};
    unsigned char v[40];
    unsigned long lookups = 0;
    for (int i = 0; i < ST_OPS; i++) {
        uint32_t k = ht_rand(&s) % ST_KEYS;
        char key[16];
        snprintf(key, sizeof key, "s%u", k);
        uint32_t op = ht_rand(&s) % 100;
        if (op < 35) {
            size_t len = ht_make_val(v, k, ht_rand(&s), 8 + ht_rand(&s) % 33);
            CHECK_EQ(kv_put(g_c, key, strlen(key), v, len), KV_OK);
        } else if (op < 65) {
            void *out;
            size_t n;
            int rc = kv_get(g_c, key, strlen(key), &out, &n);
            lookups++;
            if (rc == KV_OK) {
                CHECK(ht_check_val(out, n, k));
                free(out);
            } else {
                CHECK_EQ(rc, KV_NOTFOUND);
            }
        } else if (op < 85) {
            int slot = (int)(ht_rand(&s) % 4);
            if (held[slot]) {
                size_t n;
                const void *hv = kv_handle_value(held[slot], &n);
                CHECK(ht_check_val(hv, n, held_k[slot]));
                kv_release(g_c, held[slot]);
                held[slot] = NULL;
            }
            held[slot] = kv_acquire(g_c, key, strlen(key));
            held_k[slot] = k;
            lookups++;
        } else if (op < 95) {
            int rc = kv_delete(g_c, key, strlen(key));
            CHECK(rc == KV_OK || rc == KV_NOTFOUND);
        } else {
            kv_stats st;
            kv_stats_get(g_c, &st);
            CHECK(st.bytes <= ST_CAP);
        }
        /* re-check a held value now and then */
        if ((i & 63) == 0) {
            for (int j = 0; j < 4; j++) {
                if (held[j]) {
                    size_t n;
                    const void *hv = kv_handle_value(held[j], &n);
                    CHECK(ht_check_val(hv, n, held_k[j]));
                }
            }
        }
    }
    for (int j = 0; j < 4; j++)
        if (held[j])
            kv_release(g_c, held[j]);
    atomic_fetch_add(&st_lookups, lookups);
    return NULL;
}

static void t_stress(void)
{
    g_c = kv_create(ST_CAP);
    kv_set_evict_callback(g_c, st_cb, NULL);
    pthread_t t[ST_THREADS];
    for (uintptr_t i = 0; i < ST_THREADS; i++)
        pthread_create(&t[i], NULL, st_worker, (void *)i);
    for (int i = 0; i < ST_THREADS; i++)
        pthread_join(t[i], NULL);
    kv_stats s;
    kv_stats_get(g_c, &s);
    CHECK_EQ(s.evictions, atomic_load(&st_cb_capacity));
    CHECK_EQ(atomic_load(&st_cb_other), 0);
    CHECK(s.evictions > 0);
    CHECK_EQ(s.hits + s.misses, atomic_load(&st_lookups));
    CHECK(s.bytes <= ST_CAP);
    /* scan: count and bytes must match the stored entries */
    size_t count = 0, bytes = 0;
    for (uint32_t k = 0; k < ST_KEYS; k++) {
        char key[16];
        snprintf(key, sizeof key, "s%u", k);
        kv_handle *h = kv_acquire(g_c, key, strlen(key));
        if (h) {
            size_t n;
            const void *hv = kv_handle_value(h, &n);
            CHECK(ht_check_val(hv, n, k));
            count++;
            bytes += strlen(key) + n;
            kv_release(g_c, h);
        }
    }
    CHECK_EQ(s.count, count);
    CHECK_EQ(s.bytes, bytes);
    kv_destroy(g_c);
}

static const ht_test TESTS[] = {
    {"handle_after_evict", t_handle_after_evict},
    {"handle_after_delete_overwrite", t_handle_after_delete_overwrite},
    {"exact_capacity", t_exact_capacity},
    {"exact_capacity2", t_exact_capacity2},
    {"no_leaks", t_no_leaks},
    {"empty_value", t_empty_value},
    {"callback_reentrant", t_callback_reentrant},
    {"stats_exact", t_stats_exact},
    {"stats_vs_eviction", t_stats_vs_eviction},
    {"counter_race", t_counter_race},
    {"stress", t_stress},
    {NULL, NULL},
};

int main(int argc, char **argv)
{
    return ht_main(TESTS, argc, argv);
}
