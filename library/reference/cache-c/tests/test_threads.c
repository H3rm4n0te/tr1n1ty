/* Multi-threaded smoke test: concurrent puts/gets must always see consistent values. */
#include <pthread.h>

#include "../src/kvcache.h"
#include "minitest.h"

#define NTHREADS 4
#define NOPS 20000
#define NKEYS 64

static kv_cache *cache;

/* value for key k: 16 bytes "k=<k padded>....", always derivable from the key */
static void make_val(unsigned k, char out[16])
{
    snprintf(out, 16, "k=%05u-value", k);
}

static void *worker(void *arg)
{
    unsigned seed = (unsigned)(size_t)arg * 7919u + 1;
    for (int i = 0; i < NOPS; i++) {
        seed = seed * 1103515245u + 12345u;
        unsigned k = (seed >> 8) % NKEYS;
        char key[16], val[16];
        snprintf(key, sizeof key, "key%u", k);
        if ((seed >> 4) % 3 == 0) {
            make_val(k, val);
            CHECK_EQ_INT(kv_put(cache, key, strlen(key), val, sizeof val), KV_OK);
        } else {
            void *v;
            size_t n;
            int rc = kv_get(cache, key, strlen(key), &v, &n);
            if (rc == KV_OK) {
                make_val(k, val);
                CHECK_EQ_INT(n, sizeof val);
                CHECK(memcmp(v, val, sizeof val) == 0);
                free(v);
            } else {
                CHECK_EQ_INT(rc, KV_NOTFOUND);
            }
        }
    }
    return NULL;
}

static void test_concurrent_put_get(void)
{
    cache = kv_create(100000); /* large enough: no evictions */
    pthread_t t[NTHREADS];
    for (size_t i = 0; i < NTHREADS; i++)
        pthread_create(&t[i], NULL, worker, (void *)i);
    for (size_t i = 0; i < NTHREADS; i++)
        pthread_join(t[i], NULL);
    kv_stats s;
    kv_stats_get(cache, &s);
    CHECK(s.count <= NKEYS);
    CHECK(s.bytes <= s.capacity);
    kv_destroy(cache);
}

int main(void)
{
    RUN(test_concurrent_put_get);
    if (mt_failures) {
        printf("%d check(s) failed\n", mt_failures);
        return 1;
    }
    printf("all thread tests passed\n");
    return 0;
}
