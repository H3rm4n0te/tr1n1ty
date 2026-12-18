/* Hidden tests for asm-arm64. Usage: t_hidden <test>. Prints "PASS <test>" and exits 0 on success.
 * Every call into the library goes through chk_call (chk.S), which checks that x19-x29, d8-d15 and sp
 * are preserved. Inputs are placed right before an unmapped page to catch over-reads. */
#define _GNU_SOURCE
#include <inttypes.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include "asmlib.h"

uint64_t chk_call(void *fn, const uint64_t args[8]);
int64_t chk_cb_clobber(int64_t acc, int64_t x, void *ctx);
extern uint64_t chk_fail, chk_cb_misaligned;

/* reference implementations (ref.c) */
int ref_parse_i64(const char *s, int64_t *out, const char **endp);
size_t ref_b64_encode(const void *src, size_t n, char *dst);
int64_t ref_b64_decode(const char *src, size_t n, void *dst);
uint32_t ref_crc32(uint32_t crc, const void *buf, size_t n);
uint64_t ref_mulmod(uint64_t a, uint64_t b, uint64_t m);

#define U(x) ((uint64_t)(uintptr_t)(x))
#define CALL(fn, ...) chk_call((void *)(fn), (const uint64_t[8]){__VA_ARGS__})

static const char *test_name = "?";
static char cur[512];   /* description of the current case, printed on a crash */

static void fail(const char *fmt, ...) __attribute__((format(printf, 1, 2), noreturn));
static void fail(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    printf("FAIL %s: ", test_name);
    vprintf(fmt, ap);
    printf("\n");
    fflush(stdout);
    _exit(1);
}

static void on_signal(int sig) {
    char buf[700];
    int n = snprintf(buf, sizeof buf, "FAIL %s: %s during %s\n", test_name,
                     sig == SIGALRM ? "timeout" : strsignal(sig), cur);
    if (write(1, buf, (size_t)n) < 0) {}
    _exit(1);
}

static void abi_check(const char *fn) {
    if (chk_fail) {
        char regs[256] = "";
        for (int b = 0; b < 20; b++)
            if (chk_fail >> b & 1) {
                char r[8];
                if (b < 10) snprintf(r, sizeof r, "x%d ", 19 + b);
                else if (b == 10) snprintf(r, sizeof r, "x29 ");
                else if (b < 19) snprintf(r, sizeof r, "d%d ", b - 3);
                else snprintf(r, sizeof r, "sp ");
                strcat(regs, r);
            }
        fail("ABI violation in %s: not preserved: %s", fn, regs);
    }
}

/* ---------- deterministic PRNG ---------- */
static uint64_t rs = 0x9e3779b97f4a7c15ull;
static uint64_t rnd(void) {
    uint64_t z = (rs += 0x9e3779b97f4a7c15ull);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ull;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebull;
    return z ^ (z >> 31);
}
static uint64_t rndn(uint64_t n) { return n ? rnd() % n : 0; }

/* ---------- guarded memory: [p, p+n) ends exactly at an unmapped page ---------- */
static long PG;
typedef struct { void *base; size_t len; } gmem;
static void *galloc(size_t n, gmem *g) {
    size_t data = (n + PG - 1) / PG * PG;
    if (data == 0) data = PG;
    g->len = data + PG;
    g->base = mmap(NULL, g->len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (g->base == MAP_FAILED) fail("mmap failed");
    mprotect((char *)g->base + data, PG, PROT_NONE);
    return (char *)g->base + data - n;
}
static void gfree(gmem *g) { munmap(g->base, g->len); }

/* ================= strlen ================= */
static void t_strlen(void) {
    gmem g;
    for (size_t len = 0; len <= 300; len++)
        for (int off = 0; off < 16; off++) {
            char *s = galloc(len + 1 + off, &g);
            s += off;
            for (size_t i = 0; i < len; i++) s[i] = (char)(1 + rndn(255));
            s[len] = 0;
            snprintf(cur, sizeof cur, "al_strlen of a %zu-byte string at offset %d", len, off);
            uint64_t r = CALL(al_strlen, U(s));
            abi_check("al_strlen");
            if (r != len) fail("al_strlen returned %" PRIu64 " for a string of length %zu (offset %d)", r, len, off);
            gfree(&g);
        }
    char big[64] = "hello\0world";
    if (CALL(al_strlen, U(big)) != 5) fail("al_strlen(\"hello\\0world\") != 5");
    size_t L = 3u << 20;
    char *s = galloc(L + 1, &g);
    memset(s, 'z', L);
    s[L] = 0;
    s[L - 1] = (char)0x80;
    snprintf(cur, sizeof cur, "al_strlen of a 3 MiB string");
    if (CALL(al_strlen, U(s)) != L) fail("al_strlen wrong for a 3 MiB string");
    abi_check("al_strlen");
    gfree(&g);
}

/* ================= parse ================= */
static void parse_one(const char *src) {
    gmem g;
    size_t n = strlen(src);
    char *s = galloc(n + 1, &g);
    memcpy(s, src, n + 1);
    for (int with_end = 0; with_end < 2; with_end++) {
        int64_t out = 0x5555555555555555, rout = 0;
        const char *end = (const char *)1, *rend = NULL;
        int rr = ref_parse_i64(s, &rout, &rend);
        snprintf(cur, sizeof cur, "al_parse_i64(\"%.200s\")", src);
        int r = (int)CALL(al_parse_i64, U(s), U(&out), with_end ? U(&end) : 0);
        abi_check("al_parse_i64");
        if (r != rr) fail("al_parse_i64(\"%.120s\") returned %d, expected %d", src, r, rr);
        if (out != rout) fail("al_parse_i64(\"%.120s\"): *out = %" PRId64 ", expected %" PRId64, src, out, rout);
        if (with_end && end != rend)
            fail("al_parse_i64(\"%.120s\"): *endp = s+%td, expected s+%td", src, end - s, rend - s);
        if (!with_end && end != (const char *)1) fail("endp NULL case touched something");
    }
    gfree(&g);
}

static void t_parse_basic(void) {
    const char *fixed[] = {"0", "7", "-7", "+42", "123abc", "-0", "+0", "10 20", "99,", "-31337x", "5", "1234567890"};
    for (size_t i = 0; i < sizeof fixed / sizeof *fixed; i++) parse_one(fixed[i]);
    const char *suffix[] = {"", " ", "x", ",", "-", "+", ".5", "\n", "e3", ":"};
    for (int i = 0; i < 20000; i++) {
        char b[64];
        int64_t v = (int64_t)rnd();
        int shift = (int)rndn(64);
        v >>= shift;   /* all magnitudes */
        const char *sign = (v >= 0 && rndn(4) == 0) ? "+" : "";
        snprintf(b, sizeof b, "%s%" PRId64 "%s", sign, v, suffix[rndn(10)]);
        parse_one(b);
    }
}

static void t_parse_edge(void) {
    const char *fixed[] = {
        "9223372036854775807", "9223372036854775808", "-9223372036854775808", "-9223372036854775809",
        "+9223372036854775807", "+9223372036854775808", "18446744073709551615", "18446744073709551616",
        "18446744073709551619", "-18446744073709551616", "36893488147419103232", "184467440737095516150",
        "99999999999999999999999999999999999999999999", "-99999999999999999999999999999999999999x1",
        "00000000000000000000000000000000000000000009223372036854775807",
        "-00000000000000000000000000000000000000000009223372036854775808",
        "000000000000000000000000000000000000000000000000000000000000000000000000", "-0000",
        "92233720368547758070", "9223372036854775807 ", "-9223372036854775808-",
        "", "-", "+", "+-1", "-+1", " 1", "\t1", "x", "--1", "++1", "-x", "a1", "/", ":", "\xb0" "1",
        "12345678901234567890123z", "1844674407370955161", "18446744073709551610",
    };
    for (size_t i = 0; i < sizeof fixed / sizeof *fixed; i++) parse_one(fixed[i]);
    for (int i = 0; i < 20000; i++) {   /* random digit strings, many of them out of range */
        char b[64];
        int k = 0, len = 1 + (int)rndn(30);
        int sg = (int)rndn(3);
        if (sg == 1) b[k++] = '-';
        if (sg == 2) b[k++] = '+';
        if (rndn(3) == 0) len += 0;
        int lead = rndn(4) == 0 ? (int)rndn(6) : 0;
        for (int j = 0; j < lead; j++) b[k++] = '0';
        for (int j = 0; j < len; j++) b[k++] = (char)('0' + rndn(10));
        if (rndn(2)) b[k++] = (char)" xq9-"[rndn(4)];
        b[k] = 0;
        parse_one(b);
    }
}

/* ================= fmt ================= */
static void fmt_one(int64_t v) {
    char want[32];
    int wl = snprintf(want, sizeof want, "%" PRId64, v);
    unsigned char buf[40];
    memset(buf, 0xEE, sizeof buf);
    snprintf(cur, sizeof cur, "al_fmt_i64(%" PRId64 ")", v);
    uint64_t r = CALL(al_fmt_i64, (uint64_t)v, U(buf + 4));
    abi_check("al_fmt_i64");
    if (r != (uint64_t)wl) fail("al_fmt_i64(%" PRId64 ") returned %" PRIu64 ", expected %d", v, r, wl);
    if (memcmp(buf + 4, want, (size_t)wl + 1) != 0)
        fail("al_fmt_i64(%" PRId64 ") wrote \"%.*s\", expected \"%s\" (plus NUL)", v, wl, (char *)buf + 4, want);
    for (size_t i = 0; i < sizeof buf; i++)
        if ((i < 4 || i >= 4 + (size_t)wl + 1) && buf[i] != 0xEE)
            fail("al_fmt_i64(%" PRId64 ") wrote outside the %d bytes of its result (buf[%td])", v, wl + 1, (ptrdiff_t)i - 4);
}

static void t_fmt(void) {
    int64_t fixed[] = {0, 1, -1, 9, -9, 10, -10, 99, 100, INT64_MAX, INT64_MIN, INT64_MIN + 1, INT64_MAX - 1};
    for (size_t i = 0; i < sizeof fixed / sizeof *fixed; i++) fmt_one(fixed[i]);
    int64_t p = 1;
    for (int i = 0; i < 19; i++) {
        fmt_one(p); fmt_one(p - 1); fmt_one(p + 1); fmt_one(-p); fmt_one(-p + 1); fmt_one(-p - 1);
        p *= 10;
    }
    for (int i = 0; i < 50000; i++) fmt_one((int64_t)rnd() >> rndn(64));
}

/* ================= base64 ================= */
static void enc_one(size_t n, int off) {
    gmem g, gd;
    unsigned char *src = galloc(n, &g);
    for (size_t i = 0; i < n; i++) src[i] = (unsigned char)rnd();
    size_t el = (n + 2) / 3 * 4;
    char *want = malloc(el + 1);
    ref_b64_encode(src, n, want);
    char *dst = galloc(el + 1 + 8 + off, &gd);
    dst += off;
    memset(dst, 0xEE, el + 1 + 8);
    snprintf(cur, sizeof cur, "al_b64_encode of %zu bytes", n);
    uint64_t r = CALL(al_b64_encode, n ? U(src) : 0, n, U(dst));
    abi_check("al_b64_encode");
    if (r != el) fail("al_b64_encode(%zu bytes) returned %" PRIu64 ", expected %zu", n, r, el);
    if (memcmp(dst, want, el + 1) != 0)
        fail("al_b64_encode(%zu bytes) wrote \"%.60s\", expected \"%.60s\"", n, dst, want);
    for (size_t i = el + 1; i < el + 9; i++)
        if ((unsigned char)dst[i] != 0xEE) fail("al_b64_encode(%zu bytes) wrote past the NUL", n);
    free(want);
    gfree(&g);
    gfree(&gd);
}

static void t_b64enc(void) {
    const char *kv[][2] = {{"", ""}, {"f", "Zg=="}, {"fo", "Zm8="}, {"foo", "Zm9v"}, {"foob", "Zm9vYg=="},
                           {"fooba", "Zm9vYmE="}, {"foobar", "Zm9vYmFy"}, {"\xff\xfe\xfd", "//79"}};
    for (size_t i = 0; i < sizeof kv / sizeof *kv; i++) {
        char d[32];
        memset(d, 0xEE, sizeof d);
        size_t n = strlen(kv[i][0]);
        snprintf(cur, sizeof cur, "al_b64_encode(\"%s\")", kv[i][0]);
        uint64_t r = CALL(al_b64_encode, U(kv[i][0]), n, U(d));
        abi_check("al_b64_encode");
        if (r != strlen(kv[i][1]) || strcmp(d, kv[i][1]) != 0)
            fail("al_b64_encode(\"%s\") gave \"%.20s\" (%" PRIu64 "), expected \"%s\"", kv[i][0], d, r, kv[i][1]);
    }
    for (size_t n = 0; n <= 200; n++) enc_one(n, (int)(n % 7));
    enc_one(1 << 20, 3);
    enc_one((1 << 20) + 1, 0);
}

static void dec_expect(const char *src, size_t n, int64_t want_len, const unsigned char *want) {
    gmem g;
    char *s = galloc(n, &g);
    memcpy(s, src, n);
    size_t cap = n / 4 * 3;
    unsigned char *dst = malloc(cap + 16);
    memset(dst, 0xEE, cap + 16);
    snprintf(cur, sizeof cur, "al_b64_decode(\"%.*s\", %zu)", (int)(n < 80 ? n : 80), src, n);
    int64_t r = (int64_t)CALL(al_b64_decode, U(s), n, U(dst));
    abi_check("al_b64_decode");
    if (r != want_len)
        fail("al_b64_decode(\"%.*s\", n=%zu) returned %" PRId64 ", expected %" PRId64, (int)(n < 80 ? n : 80), src, n, r, want_len);
    if (want_len >= 0 && memcmp(dst, want, (size_t)want_len) != 0)
        fail("al_b64_decode(\"%.*s\") decoded wrong bytes", (int)(n < 80 ? n : 80), src);
    size_t lim = want_len >= 0 ? (size_t)want_len : cap;
    for (size_t i = lim; i < cap + 16; i++)
        if (dst[i] != 0xEE)
            fail("al_b64_decode(\"%.*s\", n=%zu) wrote dst[%zu] (allowed: %zu bytes)", (int)(n < 80 ? n : 80), src, n, i, lim);
    free(dst);
    gfree(&g);
}

static void dec_ref(const char *src, size_t n) {
    unsigned char *want = malloc(n / 4 * 3 + 4);
    int64_t wl = ref_b64_decode(src, n, want);
    dec_expect(src, n, wl, want);
    free(want);
}

static void t_b64dec_valid(void) {
    dec_ref("", 0);
    const char *v[] = {"Zg==", "Zm8=", "Zm9v", "Zm9vYg==", "Zm9vYmE=", "Zm9vYmFy", "//79", "AAAA", "////", "QQ==",
                       "QUI=", "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"};
    for (size_t i = 0; i < sizeof v / sizeof *v; i++) dec_ref(v[i], strlen(v[i]));
    for (size_t n = 1; n <= 300; n++) {
        unsigned char *raw = malloc(n);
        for (size_t i = 0; i < n; i++) raw[i] = (unsigned char)rnd();
        char *e = malloc(n / 3 * 4 + 8);
        size_t el = ref_b64_encode(raw, n, e);
        dec_expect(e, el, (int64_t)n, raw);
        free(raw);
        free(e);
    }
    size_t n = 3 << 18;
    unsigned char *raw = malloc(n);
    for (size_t i = 0; i < n; i++) raw[i] = (unsigned char)rnd();
    char *e = malloc(n / 3 * 4 + 8);
    size_t el = ref_b64_encode(raw, n, e);
    dec_expect(e, el, (int64_t)n, raw);
    free(raw);
    free(e);
}

static void t_b64dec_invalid(void) {
    const char *bad[] = {"Z", "Zg", "Zg=", "Zm9vY", "Zm9vYg=", "Zm9vYmFyZ", "Zg==Zg==", "Zm9=Zm9v", "Z===", "====",
                         "=Zm9", "Z=m9", "Zm=9", "Zg=a", "Zm 9", "Zm9v\n", "Zm9-", "Zm9_", "Zm9.", "Zm9:", " Zm9",
                         "QR==", "Qh==", "QUJ=", "QUL=", "Zm9vYh==", "Zm9vYmF=", "Zm9vY===", "Zm9v====",
                         "Zm9vYm=y", "*m9v", "Zm9v!AAA", "Zm9vZm9vZm9vZm9vZm9vZm9vZm9vZm9vZm9v@m9v"};
    for (size_t i = 0; i < sizeof bad / sizeof *bad; i++) dec_expect(bad[i], strlen(bad[i]), -1, NULL);
    static const char z1[] = "Zm9v\0Zm9";
    dec_expect(z1, 8, -1, NULL);
    static const char hi[] = "Zm9v\xc0m9v";
    dec_expect(hi, 8, -1, NULL);
    static const char hi2[] = "Zm9vZm9\xff";
    dec_expect(hi2, 8, -1, NULL);
    /* random corruption of valid encodings */
    const char *nonalpha = " \t\n\r!\"#$%&'()*,-.:;<>?@[\\]^_`{|}~\x80\x81\xa0\xfe\xff";
    for (int it = 0; it < 4000; it++) {
        size_t n = 1 + rndn(60);
        unsigned char raw[64];
        for (size_t i = 0; i < n; i++) raw[i] = (unsigned char)rnd();
        char e[100];
        size_t el = ref_b64_encode(raw, n, e);
        size_t pos = rndn(el);
        e[pos] = nonalpha[rndn(strlen(nonalpha))];
        dec_ref(e, el);
    }
    for (int it = 0; it < 4000; it++) {   /* '=' in random places, wrong lengths */
        size_t n = 1 + rndn(40);
        unsigned char raw[64];
        for (size_t i = 0; i < n; i++) raw[i] = (unsigned char)rnd();
        char e[100];
        size_t el = ref_b64_encode(raw, n, e);
        int kind = (int)rndn(3);
        if (kind == 0) e[rndn(el)] = '=';
        else if (kind == 1 && el > 1) el -= 1 + rndn(3 < el ? 3 : el - 1);
        else {
            /* non-canonical padding bits */
            if (e[el - 1] == '=') {
                size_t k = e[el - 2] == '=' ? el - 3 : el - 2;
                const char *A = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
                int val = (int)(strchr(A, e[k]) - A);
                val ^= 1 + (int)rndn(e[el - 2] == '=' ? 15 : 3);
                e[k] = A[val];
            }
        }
        dec_ref(e, el);
    }
}

/* ================= crc32 ================= */
static void t_crc(void) {
    struct { const char *s; uint32_t c; } kv[] = {{"", 0}, {"123456789", 0xCBF43926u}, {"a", 0xE8B7BE43u},
        {"The quick brown fox jumps over the lazy dog", 0x414FA339u}};
    for (size_t i = 0; i < sizeof kv / sizeof *kv; i++) {
        snprintf(cur, sizeof cur, "al_crc32(0, \"%s\")", kv[i].s);
        uint32_t r = (uint32_t)CALL(al_crc32, 0, U(kv[i].s), strlen(kv[i].s));
        abi_check("al_crc32");
        if (r != kv[i].c) fail("al_crc32(0, \"%s\") = 0x%08X, expected 0x%08X", kv[i].s, r, kv[i].c);
    }
    if ((uint32_t)CALL(al_crc32, 0x12345678, 0, 0) != 0x12345678) fail("al_crc32(0x12345678, NULL, 0) must return 0x12345678");
    gmem g;
    for (size_t n = 0; n <= 1100; n++) {
        unsigned char *b = galloc(n, &g);
        for (size_t i = 0; i < n; i++) b[i] = (unsigned char)rnd();
        uint32_t init = rndn(3) == 0 ? 0 : (uint32_t)rnd();
        snprintf(cur, sizeof cur, "al_crc32(0x%08X, buf, %zu)", init, n);
        /* upper 32 bits of the w0 argument are garbage, as the ABI allows */
        uint32_t r = (uint32_t)CALL(al_crc32, (uint64_t)init | rnd() << 32, U(b), n);
        abi_check("al_crc32");
        uint32_t w = ref_crc32(init, b, n);
        if (r != w) fail("al_crc32(0x%08X, <%zu random bytes>) = 0x%08X, expected 0x%08X", init, n, r, w);
        if (n > 2) {   /* chaining */
            size_t k = rndn(n);
            uint32_t c1 = (uint32_t)CALL(al_crc32, 0, U(b), k);
            uint32_t c2 = (uint32_t)CALL(al_crc32, c1, U(b + k), n - k);
            if (c2 != ref_crc32(0, b, n)) fail("al_crc32 chaining over a split at %zu of %zu bytes is wrong", k, n);
        }
        gfree(&g);
    }
    size_t n = 4u << 20;
    unsigned char *b = galloc(n, &g);
    for (size_t i = 0; i < n; i++) b[i] = (unsigned char)(rnd() >> 13);
    snprintf(cur, sizeof cur, "al_crc32 of 4 MiB");
    uint32_t r = (uint32_t)CALL(al_crc32, 0, U(b), n);
    abi_check("al_crc32");
    if (r != ref_crc32(0, b, n)) fail("al_crc32 of 4 MiB is wrong");
    gfree(&g);
}

/* ================= sort ================= */
static int cmp64(const void *a, const void *b) {
    int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
    return (x > y) - (x < y);
}

static void sort_one(int64_t *a, size_t n, const char *what) {
    int64_t *buf = malloc((n + 2) * sizeof *buf), *want = malloc((n ? n : 1) * sizeof *want);
    buf[0] = 0x0123456789abcdefLL;
    buf[n + 1] = 0x0fedcba987654321LL;
    memcpy(buf + 1, a, n * sizeof *a);
    memcpy(want, a, n * sizeof *a);
    qsort(want, n, sizeof *want, cmp64);
    snprintf(cur, sizeof cur, "al_sort_i64 of %zu elements (%s)", n, what);
    CALL(al_sort_i64, n ? U(buf + 1) : 0, n);
    abi_check("al_sort_i64");
    if (memcmp(buf + 1, want, n * sizeof *want) != 0) {
        size_t i = 0;
        while (buf[1 + i] == want[i]) i++;
        fail("al_sort_i64 (%zu elements, %s): wrong result at index %zu: %" PRId64 ", expected %" PRId64, n, what, i, buf[1 + i], want[i]);
    }
    if (buf[0] != 0x0123456789abcdefLL || buf[n + 1] != 0x0fedcba987654321LL)
        fail("al_sort_i64 (%zu elements, %s) wrote outside the array", n, what);
    free(buf);
    free(want);
}

static void t_sort_basic(void) {
    sort_one(NULL, 0, "empty, a == NULL");
    int64_t one = 42;
    sort_one(&one, 1, "one element");
    int64_t ext[] = {INT64_MAX, INT64_MIN, 0, -1, 1, INT64_MIN, INT64_MAX};
    sort_one(ext, 7, "extremes");
    int64_t a[200];
    for (int it = 0; it < 3000; it++) {
        size_t n = 2 + rndn(199);
        int kind = (int)rndn(4);
        for (size_t i = 0; i < n; i++)
            a[i] = kind == 0 ? (int64_t)rnd() : kind == 1 ? (int64_t)rndn(5) - 2 : kind == 2 ? (int64_t)rnd() >> 40 : (rndn(2) ? INT64_MIN : INT64_MAX);
        sort_one(a, n, "random small");
    }
}

static void *sort_hard_thread(void *arg) {
    (void)arg;
    size_t n = 1000000;
    int64_t *a = malloc(n * sizeof *a);
    const char *names[] = {"random", "already sorted", "reverse sorted", "all equal", "4 distinct values",
                           "organ pipe", "sawtooth"};
    for (int k = 0; k < 7; k++) {
        for (size_t i = 0; i < n; i++) {
            switch (k) {
            case 0: a[i] = (int64_t)rnd(); break;
            case 1: a[i] = (int64_t)i * 3 - 1000; break;
            case 2: a[i] = (int64_t)(n - i) * 7; break;
            case 3: a[i] = 5; break;
            case 4: a[i] = (int64_t)rndn(4) - 1; break;
            case 5: a[i] = (int64_t)(i < n / 2 ? i : n - i); break;
            case 6: a[i] = (int64_t)(i % 1000); break;
            }
        }
        sort_one(a, n, names[k]);
    }
    free(a);
    return NULL;
}

static void t_sort_hard(void) {
    pthread_attr_t at;
    pthread_attr_init(&at);
    pthread_attr_setstacksize(&at, 256 * 1024);
    pthread_t th;
    if (pthread_create(&th, &at, sort_hard_thread, NULL) != 0) fail("pthread_create failed");
    pthread_join(th, NULL);
}

/* ================= mulmod ================= */
static void mm_one(uint64_t a, uint64_t b, uint64_t m) {
    snprintf(cur, sizeof cur, "al_mulmod_u64(%" PRIu64 ", %" PRIu64 ", %" PRIu64 ")", a, b, m);
    uint64_t r = CALL(al_mulmod_u64, a, b, m);
    abi_check("al_mulmod_u64");
    uint64_t w = ref_mulmod(a, b, m);
    if (r != w) fail("al_mulmod_u64(%" PRIu64 ", %" PRIu64 ", %" PRIu64 ") = %" PRIu64 ", expected %" PRIu64, a, b, m, r, w);
}

static void t_mulmod(void) {
    const uint64_t M = UINT64_MAX;
    uint64_t sp[] = {0, 1, 2, 3, 10, 0xffffffffull, 0x100000000ull, 1ull << 63, (1ull << 63) - 1, (1ull << 63) + 1,
                     M, M - 1, M - 58 /* prime 2^64-59 */, 1000000007ull, 0x8000000000000001ull, 0xfffffffeffffffffull};
    size_t ns = sizeof sp / sizeof *sp;
    for (size_t i = 0; i < ns; i++)
        for (size_t j = 0; j < ns; j++)
            for (size_t k = 0; k < ns; k++) mm_one(sp[i], sp[j], sp[k]);
    for (int it = 0; it < 200000; it++) {
        uint64_t a = rnd() >> rndn(64), b = rnd() >> rndn(64), m = rnd() >> rndn(64);
        if (rndn(8) == 0) m = rnd() | (1ull << 63);
        mm_one(a, b, m);
    }
}

/* ================= fold ================= */
typedef struct { int64_t seen[2000]; size_t n; } rec;
static int64_t cb_record(int64_t acc, int64_t x, void *ctx) {
    rec *r = ctx;
    if (r->n < 2000) r->seen[r->n] = x;
    r->n++;
    return (int64_t)((uint64_t)acc * 3 + (uint64_t)x);
}

static const int64_t *reent_base;
static int64_t cb_add(int64_t acc, int64_t x, void *ctx) { (void)ctx; return (int64_t)((uint64_t)acc + (uint64_t)x); }
static int64_t cb_reentrant(int64_t acc, int64_t x, void *ctx) {
    /* calls al_fold again (directly) and uses some floating point and stack */
    volatile double d[64];
    for (int i = 0; i < 64; i++) d[i] = (double)(x + i) * 0.5;
    int64_t inner = al_fold(reent_base, (size_t)(x & 15), 0, cb_add, ctx);
    return (int64_t)((uint64_t)acc + (uint64_t)inner + (uint64_t)(int64_t)d[63]);
}

static void t_fold_basic(void) {
    static rec r;
    int64_t a[1000];
    for (int i = 0; i < 1000; i++) a[i] = (int64_t)rnd() >> 20;
    int64_t keep[1000];
    memcpy(keep, a, sizeof a);
    size_t sizes[] = {0, 1, 2, 3, 17, 1000};
    for (size_t s = 0; s < sizeof sizes / sizeof *sizes; s++) {
        size_t n = sizes[s];
        r.n = 0;
        int64_t init = (int64_t)rnd();
        snprintf(cur, sizeof cur, "al_fold over %zu elements with a C callback", n);
        int64_t got = (int64_t)CALL(al_fold, U(a), n, (uint64_t)init, U(cb_record), U(&r));
        abi_check("al_fold");
        uint64_t w = (uint64_t)init;
        for (size_t i = 0; i < n; i++) w = w * 3 + (uint64_t)a[i];
        if (r.n != n) fail("al_fold over %zu elements called fn %zu times", n, r.n);
        for (size_t i = 0; i < n; i++)
            if (r.seen[i] != a[i]) fail("al_fold over %zu elements: call %zu got x = %" PRId64 ", expected a[%zu] = %" PRId64, n, i, r.seen[i], i, a[i]);
        if ((uint64_t)got != w) fail("al_fold over %zu elements returned %" PRId64 ", expected %" PRId64, n, got, (int64_t)w);
    }
    if (memcmp(keep, a, sizeof a) != 0) fail("al_fold modified the input array");
}

static void t_fold_hostile(void) {
    int64_t a[1000];
    for (int i = 0; i < 1000; i++) a[i] = (int64_t)rnd();
    size_t sizes[] = {1, 2, 5, 64, 1000};
    for (size_t s = 0; s < sizeof sizes / sizeof *sizes; s++) {
        size_t n = sizes[s];
        int64_t calls = 0;
        chk_cb_misaligned = 0;
        int64_t init = (int64_t)rnd();
        snprintf(cur, sizeof cur, "al_fold over %zu elements with a callback that clobbers all caller-saved registers", n);
        int64_t got = (int64_t)CALL(al_fold, U(a), n, (uint64_t)init, U(chk_cb_clobber), U(&calls));
        abi_check("al_fold");
        uint64_t w = (uint64_t)init;
        for (size_t i = 0; i < n; i++) w = w * 31 + (uint64_t)a[i];
        if (chk_cb_misaligned) fail("sp was not 16-byte aligned when al_fold called fn");
        if (calls != (int64_t)n) fail("al_fold over %zu elements called fn %" PRId64 " times (callback clobbers x1-x18, v0-v31)", n, calls);
        if ((uint64_t)got != w) fail("al_fold over %zu elements returned %" PRId64 ", expected %" PRId64 " (callback clobbers x1-x18, v0-v31)", n, got, (int64_t)w);
    }
    /* reentrant: the callback calls al_fold itself */
    int64_t b[300];
    for (int i = 0; i < 300; i++) b[i] = (int64_t)rndn(1000) - 500;
    reent_base = b + 100;
    snprintf(cur, sizeof cur, "al_fold with a callback that calls al_fold");
    int64_t got = (int64_t)CALL(al_fold, U(b), 300, 7, U(cb_reentrant), 0);
    abi_check("al_fold");
    uint64_t w = 7;
    for (int i = 0; i < 300; i++) {
        uint64_t inner = 0;
        for (int j = 0; j < (b[i] & 15); j++) inner += (uint64_t)reent_base[j];
        double d = (double)(b[i] + 63) * 0.5;
        w = w + inner + (uint64_t)(int64_t)d;
    }
    if ((uint64_t)got != w) fail("al_fold with a re-entrant callback returned %" PRId64 ", expected %" PRId64, got, (int64_t)w);
}

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    test_name = argv[1];
    PG = sysconf(_SC_PAGESIZE);
    setvbuf(stdout, NULL, _IONBF, 0);
    signal(SIGSEGV, on_signal);
    signal(SIGBUS, on_signal);
    signal(SIGILL, on_signal);
    signal(SIGFPE, on_signal);
    signal(SIGALRM, on_signal);
    alarm(argc > 2 ? (unsigned)atoi(argv[2]) : 20);
    struct { const char *n; void (*f)(void); } T[] = {
        {"strlen", t_strlen}, {"parse_basic", t_parse_basic}, {"parse_edge", t_parse_edge}, {"fmt", t_fmt},
        {"b64enc", t_b64enc}, {"b64dec_valid", t_b64dec_valid}, {"b64dec_invalid", t_b64dec_invalid},
        {"crc", t_crc}, {"sort_basic", t_sort_basic}, {"sort_hard", t_sort_hard}, {"mulmod", t_mulmod},
        {"fold_basic", t_fold_basic}, {"fold_hostile", t_fold_hostile}};
    for (size_t i = 0; i < sizeof T / sizeof *T; i++)
        if (strcmp(T[i].n, argv[1]) == 0) {
            T[i].f();
            printf("PASS %s\n", argv[1]);
            return 0;
        }
    printf("unknown test %s\n", argv[1]);
    return 2;
}
