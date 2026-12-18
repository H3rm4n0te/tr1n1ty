/* Single-threaded tests of the public API. */
#include "../src/kvcache.h"
#include "minitest.h"

static int get_str(kv_cache *c, const char *k, char *buf, size_t bufsz)
{
    void *v;
    size_t n;
    int rc = kv_get(c, k, strlen(k), &v, &n);
    if (rc != KV_OK)
        return rc;
    if (n >= bufsz)
        n = bufsz - 1;
    memcpy(buf, v, n);
    buf[n] = 0;
    free(v);
    return KV_OK;
}

static int put_str(kv_cache *c, const char *k, const char *v)
{
    return kv_put(c, k, strlen(k), v, strlen(v));
}

static void test_create(void)
{
    CHECK(kv_create(0) == NULL);
    kv_cache *c = kv_create(100);
    CHECK(c != NULL);
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ_INT(s.capacity, 100);
    CHECK_EQ_INT(s.count, 0);
    CHECK_EQ_INT(s.bytes, 0);
    kv_destroy(c);
}

static void test_put_get(void)
{
    kv_cache *c = kv_create(1000);
    char buf[64];
    CHECK_EQ_INT(put_str(c, "alpha", "one"), KV_OK);
    CHECK_EQ_INT(put_str(c, "beta", "two"), KV_OK);
    CHECK_EQ_INT(get_str(c, "alpha", buf, sizeof buf), KV_OK);
    CHECK(strcmp(buf, "one") == 0);
    CHECK_EQ_INT(get_str(c, "beta", buf, sizeof buf), KV_OK);
    CHECK(strcmp(buf, "two") == 0);
    CHECK_EQ_INT(get_str(c, "gamma", buf, sizeof buf), KV_NOTFOUND);

    /* binary keys and values with NUL bytes */
    const unsigned char k[] = {0, 1, 0, 2};
    const unsigned char v[] = {9, 0, 9};
    CHECK_EQ_INT(kv_put(c, k, sizeof k, v, sizeof v), KV_OK);
    void *out;
    size_t n;
    CHECK_EQ_INT(kv_get(c, k, sizeof k, &out, &n), KV_OK);
    CHECK_EQ_INT(n, 3);
    CHECK(memcmp(out, v, 3) == 0);
    free(out);
    kv_destroy(c);
}

static void test_overwrite(void)
{
    kv_cache *c = kv_create(1000);
    char buf[64];
    put_str(c, "k", "first");
    put_str(c, "k", "second value");
    CHECK_EQ_INT(get_str(c, "k", buf, sizeof buf), KV_OK);
    CHECK(strcmp(buf, "second value") == 0);
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ_INT(s.count, 1);
    CHECK_EQ_INT(s.bytes, 1 + 12);
    kv_destroy(c);
}

static void test_delete(void)
{
    kv_cache *c = kv_create(1000);
    put_str(c, "a", "1");
    put_str(c, "b", "2");
    CHECK_EQ_INT(kv_delete(c, "a", 1), KV_OK);
    CHECK_EQ_INT(kv_delete(c, "a", 1), KV_NOTFOUND);
    char buf[8];
    CHECK_EQ_INT(get_str(c, "a", buf, sizeof buf), KV_NOTFOUND);
    CHECK_EQ_INT(get_str(c, "b", buf, sizeof buf), KV_OK);
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ_INT(s.count, 1);
    CHECK_EQ_INT(s.bytes, 2);
    kv_destroy(c);
}

static void test_invalid_args(void)
{
    kv_cache *c = kv_create(100);
    void *v;
    size_t n;
    CHECK_EQ_INT(kv_put(NULL, "a", 1, "b", 1), KV_INVAL);
    CHECK_EQ_INT(kv_put(c, NULL, 1, "b", 1), KV_INVAL);
    CHECK_EQ_INT(kv_put(c, "a", 0, "b", 1), KV_INVAL);
    CHECK_EQ_INT(kv_put(c, "a", 1, NULL, 1), KV_INVAL);
    CHECK_EQ_INT(kv_get(c, "a", 0, &v, &n), KV_INVAL);
    CHECK_EQ_INT(kv_delete(c, NULL, 1), KV_INVAL);
    CHECK(kv_acquire(c, "a", 0) == NULL);
    kv_destroy(c);
}

static int evicted;
static char last_evicted[32];
static void on_evict(void *ud, const void *key, size_t klen, const void *val, size_t vlen,
                     kv_evict_reason reason)
{
    (void)val;
    (void)vlen;
    CHECK(ud == &evicted);
    CHECK_EQ_INT(reason, KV_EVICT_CAPACITY);
    evicted++;
    size_t n = klen < sizeof last_evicted - 1 ? klen : sizeof last_evicted - 1;
    memcpy(last_evicted, key, n);
    last_evicted[n] = 0;
}

static void test_lru_eviction(void)
{
    /* each entry: 2-byte key + 8-byte value = 10 bytes; capacity 35 holds 3 */
    kv_cache *c = kv_create(35);
    kv_set_evict_callback(c, on_evict, &evicted);
    evicted = 0;
    put_str(c, "k1", "vvvvvvvv");
    put_str(c, "k2", "vvvvvvvv");
    put_str(c, "k3", "vvvvvvvv");
    char buf[16];
    CHECK_EQ_INT(get_str(c, "k1", buf, sizeof buf), KV_OK); /* k1 is now most recent */
    put_str(c, "k4", "vvvvvvvv");                           /* evicts k2 */
    CHECK_EQ_INT(evicted, 1);
    CHECK(strcmp(last_evicted, "k2") == 0);
    CHECK_EQ_INT(get_str(c, "k2", buf, sizeof buf), KV_NOTFOUND);
    CHECK_EQ_INT(get_str(c, "k1", buf, sizeof buf), KV_OK);
    CHECK_EQ_INT(get_str(c, "k3", buf, sizeof buf), KV_OK);
    CHECK_EQ_INT(get_str(c, "k4", buf, sizeof buf), KV_OK);
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ_INT(s.evictions, 1);
    CHECK_EQ_INT(s.count, 3);
    CHECK_EQ_INT(s.bytes, 30);
    kv_set_evict_callback(c, NULL, NULL);
    kv_destroy(c);
}

static void test_toobig(void)
{
    kv_cache *c = kv_create(10);
    put_str(c, "a", "1");
    CHECK_EQ_INT(put_str(c, "big", "12345678"), KV_TOOBIG);
    char buf[8];
    CHECK_EQ_INT(get_str(c, "a", buf, sizeof buf), KV_OK);
    kv_destroy(c);
}

static void test_stats_hits(void)
{
    kv_cache *c = kv_create(100);
    char buf[8];
    put_str(c, "a", "1");
    get_str(c, "a", buf, sizeof buf);
    get_str(c, "a", buf, sizeof buf);
    get_str(c, "b", buf, sizeof buf);
    kv_handle *h = kv_acquire(c, "a", 1);
    kv_release(c, h);
    CHECK(kv_acquire(c, "zz", 2) == NULL);
    kv_stats s;
    kv_stats_get(c, &s);
    CHECK_EQ_INT(s.hits, 3);
    CHECK_EQ_INT(s.misses, 2);
    CHECK_EQ_INT(s.expired, 0);
    kv_destroy(c);
}

static void test_handle(void)
{
    kv_cache *c = kv_create(100);
    put_str(c, "key", "value");
    kv_handle *h = kv_acquire(c, "key", 3);
    CHECK(h != NULL);
    size_t n = 0;
    const char *v = kv_handle_value(h, &n);
    CHECK_EQ_INT(n, 5);
    CHECK(memcmp(v, "value", 5) == 0);
    kv_release(c, h);
    kv_release(c, NULL);
    kv_destroy(c);
}

int main(void)
{
    RUN(test_create);
    RUN(test_put_get);
    RUN(test_overwrite);
    RUN(test_delete);
    RUN(test_invalid_args);
    RUN(test_lru_eviction);
    RUN(test_toobig);
    RUN(test_stats_hits);
    RUN(test_handle);
    if (mt_failures) {
        printf("%d check(s) failed\n", mt_failures);
        return 1;
    }
    printf("all basic tests passed\n");
    return 0;
}
