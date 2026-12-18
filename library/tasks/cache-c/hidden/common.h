/* Hidden test harness: each test is a named function; `./bin <name>` runs one test. */
#ifndef HT_COMMON_H
#define HT_COMMON_H

#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "kvcache.h"

#define CHECK(cond)                                                                      \
    do {                                                                                 \
        if (!(cond)) {                                                                   \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond);     \
            fflush(stderr);                                                              \
            _exit(1);                                                                    \
        }                                                                                \
    } while (0)

#define CHECK_EQ(a, b)                                                                   \
    do {                                                                                 \
        long long ht_a = (long long)(a), ht_b = (long long)(b);                          \
        if (ht_a != ht_b) {                                                              \
            fprintf(stderr, "%s:%d: %s == %lld, expected %lld\n", __FILE__, __LINE__,    \
                    #a, ht_a, ht_b);                                                     \
            fflush(stderr);                                                              \
            _exit(1);                                                                    \
        }                                                                                \
    } while (0)

typedef struct ht_test {
    const char *name;
    void (*fn)(void);
} ht_test;

static int ht_main(const ht_test *tests, int argc, char **argv)
{
    if (argc != 2) {
        for (const ht_test *t = tests; t->name; t++)
            printf("%s\n", t->name);
        return 0;
    }
    for (const ht_test *t = tests; t->name; t++) {
        if (strcmp(t->name, argv[1]) == 0) {
            alarm(10); /* a deadlock ends the test (SIGALRM) */
            t->fn();
            printf("PASS %s\n", t->name);
            fflush(stdout);
            return 0;
        }
    }
    fprintf(stderr, "unknown test %s\n", argv[1]);
    return 2;
}

/* ---- small helpers ---- */

static int ht_put(kv_cache *c, const char *k, const char *v)
{
    return kv_put(c, k, strlen(k), v, strlen(v));
}

/* Fill `buf` with `n` bytes of character ch (no terminator needed). */
static const char *ht_fill(char *buf, size_t n, char ch)
{
    memset(buf, ch, n);
    buf[n] = 0;
    return buf;
}

/* Returns 1 if key is present with exactly value `want` (NUL-terminated string). */
static int ht_has(kv_cache *c, const char *k, const char *want)
{
    void *v = NULL;
    size_t n = 0;
    int rc = kv_get(c, k, strlen(k), &v, &n);
    if (rc != KV_OK)
        return 0;
    int ok = v != NULL && n == strlen(want) && memcmp(v, want, n) == 0;
    free(v);
    return ok;
}

static int ht_absent(kv_cache *c, const char *k)
{
    void *v = (void *)1;
    size_t n = 7;
    int rc = kv_get(c, k, strlen(k), &v, &n);
    return rc == KV_NOTFOUND && v == NULL && n == 0;
}

/* Eviction log */
#define LOGMAX 256
typedef struct evlog {
    int n;
    char key[LOGMAX][32];
    int reason[LOGMAX];
} evlog;

static void ht_log_cb(void *ud, const void *key, size_t klen, const void *val, size_t vlen,
                      kv_evict_reason reason)
{
    (void)val;
    (void)vlen;
    evlog *l = ud;
    CHECK(l->n < LOGMAX);
    size_t m = klen < 31 ? klen : 31;
    memcpy(l->key[l->n], key, m);
    l->key[l->n][m] = 0;
    l->reason[l->n] = (int)reason;
    l->n++;
}

/* Deterministic per-thread random numbers. */
static uint32_t ht_rand(uint64_t *s)
{
    *s = *s * 6364136223846793005ULL + 1442695040888963407ULL;
    return (uint32_t)(*s >> 33);
}

/*
 * Self-checking values for stress tests: [key id: 4 bytes][len-2 payload bytes...][xor].
 * len in 8..40.
 */
static size_t ht_make_val(unsigned char *v, uint32_t key, uint32_t salt, size_t len)
{
    memcpy(v, &key, 4);
    unsigned char x = 0;
    for (size_t i = 4; i + 1 < len; i++)
        v[i] = (unsigned char)(key * 31u + salt + i);
    for (size_t i = 0; i + 1 < len; i++)
        x ^= v[i];
    v[len - 1] = x;
    return len;
}

static int ht_check_val(const void *pv, size_t len, uint32_t key)
{
    const unsigned char *v = pv;
    if (len < 8 || len > 40)
        return 0;
    uint32_t k;
    memcpy(&k, v, 4);
    if (k != key)
        return 0;
    unsigned char x = 0;
    for (size_t i = 0; i + 1 < len; i++)
        x ^= v[i];
    return x == v[len - 1];
}

#endif
