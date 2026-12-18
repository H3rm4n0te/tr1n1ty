/* t_hidden.c - hidden tests for asmlib. Usage: t_hidden <test-name>
 * Prints "PASS <name>" and exits 0, or prints failure details and exits 1.
 * Every call into asmlib goes through t_call (abi.s), which shields this C code from ABI
 * violations, so functional tests and ABI tests score independently. */
#include "rt.h"
#include "asmlib.h"

uint64_t t_call(const void *fn, uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3, uint64_t a4);
extern uint32_t t_abi_bad, t_cb_misaligned, t_cb_mode;
int t_keep_stub(uint32_t x, void *ctx);

size_t ref_utf8_count(const uint8_t *s, size_t n, size_t *err_off);
uint64_t ref_hash64(const void *p, size_t n, uint64_t seed);
size_t ref_uleb_encode(uint64_t v, uint8_t *out);
int ref_uleb_decode(const uint8_t *in, size_t n, uint64_t *value, size_t *used);
uint64_t ref_muldiv_u64(uint64_t a, uint64_t b, uint64_t d, uint64_t *rem);

#define U(x) ((uint64_t)(uintptr_t)(x))
#define A_UTF8(s, n, e)   ((size_t)t_call((const void *)utf8_count, U(s), (n), U(e), 0, 0))
#define A_HASH(p, n, sd)  (t_call((const void *)hash64, U(p), (n), (sd), 0, 0))
#define A_ENC(v, o)       ((size_t)t_call((const void *)uleb_encode, (v), U(o), 0, 0, 0))
#define A_DEC(i, n, v, u) ((int)(uint32_t)t_call((const void *)uleb_decode, U(i), (n), U(v), U(u), 0))
#define A_MOVE(d, s, n)   ((void *)(uintptr_t)t_call((const void *)mem_move, U(d), U(s), (n), 0, 0))
#define A_FIND(p, n, c)   ((size_t)t_call((const void *)find_byte, U(p), (n), (uint64_t)(int64_t)(c), 0, 0))
#define A_MULDIV(a, b, d, r) (t_call((const void *)muldiv_u64, (a), (b), (d), U(r), 0))
#define A_FILTER(a, n, k, c) ((size_t)t_call((const void *)filter_u32, U(a), (n), U(k), U(c), 0))

static int fails;
static const char *cur;

static void fail_head(void) {
    if (fails++ < 8) { rt_puts("  "); rt_puts(cur); rt_puts(": "); }
}
#define FAILF(...) do { fail_head(); if (fails <= 8) { __VA_ARGS__; rt_puts("\n"); } } while (0)

static uint64_t seed = 0x9E3779B97F4A7C15ULL;
static uint64_t rnd(void) { return rt_rand(&seed); }
static uint64_t rbits(void) { int k = (int)(rnd() % 65); return k == 64 ? rnd() : rnd() & ((1ULL << k) - 1); }

/* ------------------------------------------------------------------ utf8 */
static int utf8_one(const uint8_t *s, size_t n, const char *what) {
    size_t eo1 = 0xABCDEF, eo2 = 0xABCDEF;
    size_t want = ref_utf8_count(s, n, &eo1);
    size_t got = A_UTF8(s, n, &eo2);
    if (got != want || eo1 != eo2) {
        FAILF(rt_puts(what); rt_puts(" input ["); rt_putbytes(s, n > 24 ? 24 : n); rt_puts(n > 24 ? " ...]" : "]");
              rt_puts(" n="); rt_putu(n); rt_puts(" want "); rt_putx(want); rt_puts(" off "); rt_putx(eo1);
              rt_puts(" got "); rt_putx(got); rt_puts(" off "); rt_putx(eo2));
        return 0;
    }
    return 1;
}

static const char *utf8_cases[] = {
    "", "\x00", "a", "\x7F", "\xC2\x80", "\xC1\xBF", "\xC0\x80", "\xDF\xBF", "\xE0\xA0\x80", "\xE0\x9F\xBF",
    "\xE1\x80\x80", "\xEC\xBF\xBF", "\xED\x9F\xBF", "\xED\xA0\x80", "\xED\xBF\xBF", "\xEE\x80\x80", "\xEF\xBF\xBF",
    "\xF0\x90\x80\x80", "\xF0\x8F\xBF\xBF", "\xF1\x80\x80\x80", "\xF3\xBF\xBF\xBF", "\xF4\x8F\xBF\xBF",
    "\xF4\x90\x80\x80", "\xF5\x80\x80\x80", "\xF8\x88\x80\x80\x80", "\xFF", "\xFE", "\x80", "\xBF",
    "abc\xE2\x82", "ab\xF0\x9F\x98", "\xE2\x28\xA1", "\xE2\x82\xC0", "\xF0\x9F\x98\x28", "\xF0\x28\x8C\xBC",
    "x\xC3\xA9y\xE2\x82\xACz\xF0\x9F\x98\x80", "\xC3\xA9\xC3", "\xC3\xA9\x80", "a\xC2", "\xE0\x80\xAF",
    "\xF0\x80\x80\xAF", "hello, \xE4\xB8\x96\xE7\x95\x8C!", "\xEF\xBB\xBF" "bom", "\xC2\xC2\x80",
};
static const size_t utf8_lens[] = {0, 1};   /* the first two cases have explicit lengths */

static int t_utf8_edge(void) {
    for (size_t i = 0; i < sizeof utf8_cases / sizeof *utf8_cases; i++) {
        const char *c = utf8_cases[i];
        size_t n = i < 2 ? utf8_lens[i] : rt_strlen(c);
        uint8_t buf[64];
        memcpy(buf, c, n);
        utf8_one(buf, n, "case");
        /* same bytes ending exactly at an unmapped page, and after a prefix of ascii */
        uint8_t *g = rt_guarded(n, 1);
        memcpy(g, c, n);
        utf8_one(g, n, "case at page end");
        uint8_t *g2 = rt_guarded(n + 37, 1);
        memset(g2, 'k', 37);
        memcpy(g2 + 37, c, n);
        utf8_one(g2, n + 37, "case after 37 ascii, page end");
    }
    /* n == 0 with NULL pointer */
    size_t eo = 77;
    if (A_UTF8(0, 0, &eo) != 0 || eo != 77) FAILF(rt_puts("n=0 with NULL s"));
    /* err_off NULL must not be written */
    if (A_UTF8((const uint8_t *)"\xC0\x80", 2, 0) != SIZE_MAX) FAILF(rt_puts("invalid input with err_off NULL"));
    if (A_UTF8((const uint8_t *)"ok", 2, 0) != 2) FAILF(rt_puts("valid input with err_off NULL"));
    /* long inputs: error far into the buffer, zero bytes are code points */
    uint8_t *big = rt_guarded(5000, 1);
    for (int i = 0; i < 5000; i++) big[i] = (uint8_t)(i % 3 == 0 ? 0 : 'a' + i % 26);
    utf8_one(big, 5000, "5000 ascii incl. NUL");
    big[4321] = 0xE9;
    utf8_one(big, 5000, "lone E9 at 4321");
    big[4321] = 0xC3; big[4322] = 0xA9;
    utf8_one(big, 5000, "valid C3 A9 at 4321");
    big[4998] = 0xF0;
    utf8_one(big, 5000, "truncated F0 at 4998");
    return fails == 0;
}

static size_t put_cp(uint8_t *o, uint32_t cp) {
    if (cp < 0x80) { o[0] = (uint8_t)cp; return 1; }
    if (cp < 0x800) { o[0] = (uint8_t)(0xC0 | cp >> 6); o[1] = (uint8_t)(0x80 | (cp & 63)); return 2; }
    if (cp < 0x10000) { o[0] = (uint8_t)(0xE0 | cp >> 12); o[1] = (uint8_t)(0x80 | (cp >> 6 & 63));
                        o[2] = (uint8_t)(0x80 | (cp & 63)); return 3; }
    o[0] = (uint8_t)(0xF0 | cp >> 18); o[1] = (uint8_t)(0x80 | (cp >> 12 & 63));
    o[2] = (uint8_t)(0x80 | (cp >> 6 & 63)); o[3] = (uint8_t)(0x80 | (cp & 63)); return 4;
}

static int t_utf8_random(void) {
    static uint8_t buf[1200];
    for (int it = 0; it < 4000 && fails == 0; it++) {
        size_t n = 0, target = rnd() % (it < 2000 ? 40 : 300);
        while (n < target) {
            uint64_t r = rnd() % 100;
            uint32_t cp;
            if (r < 40) cp = (uint32_t)(rnd() % 0x80);
            else if (r < 60) cp = 0x80 + (uint32_t)(rnd() % 0x780);
            else if (r < 75) cp = 0x800 + (uint32_t)(rnd() % 0xF800);
            else if (r < 90) cp = 0x10000 + (uint32_t)(rnd() % 0x100000);
            else { /* boundary code points (may produce surrogates = invalid) */
                static const uint32_t bd[] = {0x7F, 0x80, 0x7FF, 0x800, 0xFFF, 0x1000, 0xCFFF, 0xD000, 0xD7FF,
                                              0xD800, 0xDBFF, 0xDC00, 0xDFFF, 0xE000, 0xFFFF, 0x10000, 0x3FFFF,
                                              0x40000, 0xFFFFF, 0x100000, 0x10FFFF};
                cp = bd[rnd() % (sizeof bd / sizeof *bd)];
            }
            n += put_cp(buf + n, cp);
        }
        int mode = (int)(rnd() % 4);   /* 0: as is, 1: one random byte, 2: truncate, 3: several */
        if (mode == 1 && n) buf[rnd() % n] = (uint8_t)rnd();
        if (mode == 2 && n) n -= 1 + rnd() % (n < 3 ? n : 3);
        if (mode == 3 && n) for (int k = 0; k < 3; k++) buf[rnd() % n] = (uint8_t)(0x80 + rnd() % 0x80);
        uint8_t *g = rt_guarded(n, (int)(it & 1));
        memcpy(g, buf, n);
        if (!utf8_one(g, n, "random")) break;
    }
    return fails == 0;
}

/* ------------------------------------------------------------------ hash */
static int t_hash(void) {
    if (A_HASH(0, 0, 0) != ref_hash64("", 0, 0)) FAILF(rt_puts("n=0 NULL seed 0"));
    if (A_HASH(0, 0, UINT64_MAX) != ref_hash64("", 0, UINT64_MAX)) FAILF(rt_puts("n=0 NULL seed -1"));
    static uint8_t buf[700];
    for (int i = 0; i < 700; i++) buf[i] = (uint8_t)rnd();
    for (size_t n = 0; n <= 700 && fails == 0; n += (n < 80 ? 1 : 37)) {
        uint64_t sd = n % 3 == 0 ? 0 : n % 3 == 1 ? UINT64_MAX : rnd();
        uint8_t *g = rt_guarded(n, (int)(n & 1));
        memcpy(g, buf, n);
        uint64_t want = ref_hash64(g, n, sd), got = A_HASH(g, n, sd);
        if (got != want) FAILF(rt_puts("n="); rt_putu(n); rt_puts(" seed "); rt_putx(sd); rt_puts(" want ");
                               rt_putx(want); rt_puts(" got "); rt_putx(got));
    }
    return fails == 0;
}

/* ------------------------------------------------------------------ LEB128 */
static int enc_one(uint64_t v) {
    uint8_t want[16], got[32];
    memset(got, 0xAA, sizeof got);
    size_t wn = ref_uleb_encode(v, want);
    size_t gn = A_ENC(v, got + 8);
    int ok = gn == wn && memcmp(got + 8, want, wn) == 0;
    for (int i = 0; i < 8; i++) ok &= got[i] == 0xAA;
    for (size_t i = 8 + wn; i < sizeof got; i++) ok &= got[i] == 0xAA;
    if (ok) {   /* exactly-sized output at the end of a page */
        uint8_t *g = rt_guarded(wn, 1);
        ok = A_ENC(v, g) == wn && memcmp(g, want, wn) == 0;
    }
    if (!ok) FAILF(rt_puts("encode "); rt_putx(v); rt_puts(" want ["); rt_putbytes(want, wn); rt_puts("] got len ");
                   rt_putu(gn); rt_puts(" buf ["); rt_putbytes(got, 8 + wn + 2); rt_puts("] (8 guard bytes AA first)"));
    return ok;
}

static int t_leb_encode(void) {
    enc_one(0); enc_one(1); enc_one(127); enc_one(128); enc_one(255); enc_one(300); enc_one(16383); enc_one(16384);
    enc_one(624485); enc_one(UINT64_MAX); enc_one(UINT64_MAX >> 1); enc_one(1ULL << 63);
    for (int k = 1; k < 64; k++) { enc_one((1ULL << k) - 1); enc_one(1ULL << k); }
    for (int i = 0; i < 3000 && fails == 0; i++) enc_one(rbits());
    return fails == 0;
}

static int dec_one(const uint8_t *in, size_t n, const char *what) {
    uint64_t v1 = 0x1111, v2 = 0x1111; size_t u1 = 0x2222, u2 = 0x2222;
    int want = ref_uleb_decode(in, n, &v1, &u1);
    int got = A_DEC(in, n, &v2, &u2);
    if (got != want || v1 != v2 || u1 != u2) {
        FAILF(rt_puts(what); rt_puts(" ["); rt_putbytes(in, n > 12 ? 12 : n); rt_puts("] n="); rt_putu(n);
              rt_puts(" want rc "); rt_putu((uint64_t)(uint32_t)want); rt_puts(" value "); rt_putx(v1); rt_puts(" used ");
              rt_putx(u1); rt_puts(" got rc "); rt_putu((uint64_t)(uint32_t)got); rt_puts(" value "); rt_putx(v2);
              rt_puts(" used "); rt_putx(u2));
        return 0;
    }
    return 1;
}

static int dec_at_end(const char *bytes, size_t n, const char *what) {
    uint8_t *g = rt_guarded(n, 1);
    memcpy(g, bytes, n);
    return dec_one(g, n, what);
}

static int t_leb_decode(void) {
    uint64_t v = 5; size_t u = 6;
    if (A_DEC(0, 0, &v, &u) != ULEB_TRUNCATED || v != 5 || u != 6) FAILF(rt_puts("n=0 NULL input"));
    dec_at_end("\x00", 1, "zero");
    dec_at_end("\x7F", 1, "7F");
    dec_at_end("\x80\x01", 2, "128");
    dec_at_end("\xE5\x8E\x26\xFF", 4, "trailing byte");
    dec_at_end("\x80\x80", 2, "truncated");
    dec_at_end("\x80", 1, "truncated 1");
    dec_at_end("\x80\x00", 2, "noncanonical");
    dec_at_end("\x81\x00", 2, "noncanonical 81 00");
    dec_at_end("\x80\x80\x00", 3, "noncanonical 3");
    dec_at_end("\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\x01", 10, "max");
    dec_at_end("\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\x02", 10, "overflow 02");
    dec_at_end("\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\x81", 10, "overflow 81");
    dec_at_end("\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\x80", 10, "overflow 80");
    dec_at_end("\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\x01", 11, "overflow 11 bytes");
    dec_at_end("\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF", 9, "truncated 9");
    dec_at_end("\x80\x80\x80\x80\x80\x80\x80\x80\x80\x00", 10, "noncanonical 10th byte 00");
    dec_at_end("\x80\x80\x80\x80\x80\x80\x80\x80\x80\x01", 10, "2^63");
    dec_at_end("\x80\x80\x80\x80\x80\x80\x80\x80\x80\x01\x05", 11, "2^63 + trailing");
    dec_at_end("\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\x7F", 9, "2^63-1");
    dec_at_end("\x00\x80", 2, "zero then junk");
    return fails == 0;
}

static int t_leb_roundtrip(void) {
    for (int i = 0; i < 3000 && fails == 0; i++) {
        uint64_t v = rbits();
        uint8_t buf[16];
        size_t n = ref_uleb_encode(v, buf);
        uint8_t *g = rt_guarded(n, 1);
        memcpy(g, buf, n);
        dec_one(g, n, "roundtrip");
    }
    for (int i = 0; i < 6000 && fails == 0; i++) {   /* random byte strings, biased to continuation bytes */
        uint8_t buf[14];
        size_t n = rnd() % 14;
        for (size_t k = 0; k < n; k++) {
            uint64_t r = rnd() % 10;
            buf[k] = r < 6 ? (uint8_t)(0x80 | rnd()) : r < 8 ? (uint8_t)(rnd() % 3) : (uint8_t)rnd();
        }
        uint8_t *g = rt_guarded(n, 1);
        memcpy(g, buf, n);
        dec_one(g, n, "random bytes");
    }
    return fails == 0;
}

/* ------------------------------------------------------------------ mem_move */
static int t_move_overlap(void) {
    static uint8_t a[1400], b[1400];
    static const size_t lens[] = {100, 127, 128, 129, 255, 256, 257, 300, 511, 1000};
    for (int li = 0; li < 81 + 10 && fails == 0; li++) {
        size_t n = li <= 80 ? (size_t)li : lens[li - 81];
        for (int delta = -40; delta <= 40 && fails == 0; delta++) {
            size_t base = 200 + (size_t)(rnd() % 32);
            for (int i = 0; i < 1400; i++) a[i] = b[i] = (uint8_t)rnd();
            uint8_t *src = a + base, *dst = a + base + delta;
            memmove(b + base + delta, b + base, n);
            void *r = A_MOVE(dst, src, n);
            if (r != dst || memcmp(a, b, sizeof a) != 0) {
                size_t first = 0;
                while (first < sizeof a && a[first] == b[first]) first++;
                FAILF(rt_puts("n="); rt_putu(n); rt_puts(" dst-src="); rt_puts(delta < 0 ? "-" : "");
                      rt_putu((uint64_t)(delta < 0 ? -delta : delta));
                      rt_puts(r != dst ? " wrong return value" : " first wrong byte at dst offset ");
                      if (r == dst) { if (first < (size_t)(base + delta)) rt_puts("-"); }
                      if (r == dst) rt_putu(first >= (size_t)(base + delta) ? first - (size_t)(base + delta)
                                                                          : (size_t)(base + delta) - first));
            }
        }
    }
    void *r = A_MOVE(0, 0, 0);
    if (r != 0) FAILF(rt_puts("n=0 NULL must return dst"));
    return fails == 0;
}

static int t_move_guard(void) {
    static uint8_t ref[4200];
    for (size_t n = 0; n <= 300 && fails == 0; n += (n < 70 ? 1 : 23)) {
        for (int k = 0; k < 4 && fails == 0; k++) {
            /* k0: src at page end, dst at page start; k1: dst at page end, src at page start;
               k2: overlapping, both inside a region that ends at a page (dst > src);
               k3: overlapping, region starts right after a page (dst < src) */
            uint8_t *src, *dst, *reg = 0;
            size_t shift = 1 + (size_t)(rnd() % 20), rlen = n + shift;
            if (k == 0) { src = rt_guarded(n, 1); dst = rt_guarded(n, 0); }
            else if (k == 1) { dst = rt_guarded(n, 1); src = rt_guarded(n, 0); }
            else if (k == 2) { reg = rt_guarded(rlen, 1); src = reg; dst = reg + shift; }
            else { reg = rt_guarded(rlen, 0); dst = reg; src = reg + shift; }
            for (size_t i = 0; i < n; i++) src[i] = (uint8_t)rnd();
            if (reg) { for (size_t i = 0; i < rlen; i++) reg[i] = (uint8_t)rnd(); memcpy(ref, reg, rlen);
                       memmove(ref + (dst - reg), ref + (src - reg), n); }
            else memcpy(ref, src, n);
            A_MOVE(dst, src, n);
            int ok = reg ? memcmp(reg, ref, rlen) == 0 : memcmp(dst, ref, n) == 0;
            if (!ok) FAILF(rt_puts("guarded case "); rt_putu((uint64_t)k); rt_puts(" n="); rt_putu(n);
                           rt_puts(" wrong bytes"));
        }
    }
    return fails == 0;
}

/* ------------------------------------------------------------------ find_byte */
static size_t naive_find(const uint8_t *p, size_t n, int c) {
    for (size_t i = 0; i < n; i++) if (p[i] == (uint8_t)c) return i;
    return n;
}

static int find_check(const uint8_t *p, size_t n, int c, const char *what) {
    size_t want = naive_find(p, n, c), got = A_FIND(p, n, c);
    if (got != want) {
        FAILF(rt_puts(what); rt_puts(" n="); rt_putu(n); rt_puts(" addr%16="); rt_putu(U(p) & 15);
              rt_puts(" c="); rt_putx((uint64_t)(uint32_t)c); rt_puts(" want "); rt_putu(want); rt_puts(" got ");
              rt_putu(got));
        return 0;
    }
    return 1;
}

static int t_find_basic(void) {
    static uint8_t buf[400];
    for (size_t n = 0; n <= 100 && fails == 0; n++) {
        for (int al = 0; al < 32 && fails == 0; al++) {
            uint8_t *p = buf + 64 + al;
            uint8_t t = (uint8_t)(rnd() | 1);
            for (int i = 0; i < 400; i++) { buf[i] = (uint8_t)rnd(); if (buf[i] == t) buf[i] ^= 1; }
            buf[63 + al] = t;                 /* just before the buffer: must be ignored */
            if (n < 300) p[n] = t;            /* just after */
            find_check(p, n, t, "absent");
            if (n) {
                size_t pos = (size_t)(rnd() % n);
                p[pos] = t;
                if (pos + 3 < n) p[pos + 3] = t;
                find_check(p, n, t, "present");
                find_check(p, n, (int)(0x100 | t), "c with high bits");
                find_check(p, n, (int)(t | 0xFFFFFF00u), "negative c");
                p[pos] ^= 1;
            }
        }
    }
    /* zero byte and 0xFF, long buffer, NULL with n=0 */
    static uint8_t big[20000];
    memset(big, 0x55, sizeof big);
    find_check(big, sizeof big, 0, "long absent");
    big[19999] = 0; find_check(big, sizeof big, 0, "long zero at end");
    big[12345] = 0xFF; find_check(big, sizeof big, -1, "long 0xFF via c=-1");
    if (A_FIND(0, 0, 'a') != 0) FAILF(rt_puts("n=0 NULL"));
    return fails == 0;
}

static int t_find_guard(void) {
    for (size_t n = 0; n <= 90 && fails == 0; n++) {
        for (int k = 0; k < 2; k++) {
            uint8_t *p = rt_guarded(n, k == 0);
            for (size_t i = 0; i < n; i++) p[i] = (uint8_t)('a' + i % 20);
            find_check(p, n, '#', k ? "guard start, absent" : "guard end, absent");
            if (n) {
                size_t pos = (size_t)(rnd() % n);
                p[pos] = '#';
                find_check(p, n, '#', k ? "guard start, present" : "guard end, present");
                p[n - 1] = '%';
                find_check(p, n, '%', "last byte");
            }
        }
        /* unaligned start just after a guard page (page start + 1..15) */
        size_t off = 1 + n % 15;
        uint8_t *q = rt_guarded(n + off, 0) + off;
        for (size_t i = 0; i < n; i++) q[i] = 'z';
        find_check(q, n, 'y', "unaligned start after guard");
    }
    return fails == 0;
}

/* ------------------------------------------------------------------ muldiv */
static int md_one(uint64_t a, uint64_t b, uint64_t d, int use_rem) {
    uint64_t r1 = 0x3333, r2 = 0x3333;
    uint64_t want = ref_muldiv_u64(a, b, d, &r1);
    uint64_t got = A_MULDIV(a, b, d, use_rem ? &r2 : 0);
    if (!use_rem) r2 = r1;
    if (got != want || r1 != r2) {
        FAILF(rt_puts("a="); rt_putx(a); rt_puts(" b="); rt_putx(b); rt_puts(" d="); rt_putx(d);
              rt_puts(use_rem ? "" : " (rem NULL)"); rt_puts(" want q "); rt_putx(want); rt_puts(" r "); rt_putx(r1);
              rt_puts(" got q "); rt_putx(got); rt_puts(" r "); rt_putx(r2));
        return 0;
    }
    return 1;
}

static int t_muldiv_edge(void) {
    const uint64_t M = UINT64_MAX;
    uint64_t cases[][3] = {
        {6, 7, 4}, {0, 5, 3}, {5, 0, 3}, {0, 0, 1}, {1, 1, 0}, {0, 0, 0}, {M, M, 0}, {M, 1, 1}, {M, M, M},
        {1ULL << 63, 4, 2}, {1ULL << 63, 2, 2}, {1ULL << 63, 2, 1}, {M, 2, 2}, {M, 2, 1}, {M, M, M - 1},
        {1ULL << 32, 1ULL << 32, 1}, {1ULL << 32, 1ULL << 32, 2}, {(1ULL << 32) - 1, (1ULL << 32) + 1, 1},
        {M, M - 1, M}, {M - 1, M - 1, M}, {123456789, 987654321, 1000003}, {M, 3, 5}, {M, 5, 3},
        {1, 1, M}, {M, M, 1}, {0x8000000000000001ULL, 0x8000000000000001ULL, 0x4000000000000001ULL},
    };
    for (size_t i = 0; i < sizeof cases / sizeof *cases; i++) {
        md_one(cases[i][0], cases[i][1], cases[i][2], 1);
        md_one(cases[i][0], cases[i][1], cases[i][2], 0);
    }
    /* the exact fit boundary: high half of a*b == d-1 fits, == d does not */
    for (int i = 0; i < 300 && fails == 0; i++) {
        uint64_t d = rnd() | 1, a = d, b = M;               /* a*b = d*2^64 - d -> q = 2^64-1 */
        md_one(a, b, d, 1);
        md_one(a + (rnd() % 3), b, d, 1);
        md_one(a, b - (rnd() % 3), d, 1);
    }
    return fails == 0;
}

static int t_muldiv_random(void) {
    for (int i = 0; i < 20000 && fails == 0; i++) {
        uint64_t a = rbits(), b = rbits(), d = rbits();
        if (i % 4 == 0) d = rnd() % 1000;
        md_one(a, b, d, (int)(i & 1));
    }
    return fails == 0;
}

/* ------------------------------------------------------------------ filter */
struct kctx { uint32_t magic, kind, thr, pad; uint32_t log[4096]; size_t nlog; };
static int badctx_calls;

int t_keep_impl(uint32_t x, void *vctx) {
    struct kctx *c = vctx;
    if (!c || c->magic != 0xC7C7C7C7u) { /* a wrong ctx is recorded by the caller's static */
        badctx_calls++;
        return 0;
    }
    if (c->nlog < 4096) c->log[c->nlog] = x;
    c->nlog++;
    switch (c->kind) {
    case 0: return (int)(x & 1);
    case 1: return x < c->thr;
    case 2: return (int)((x & 3) << 8);            /* nonzero values with a zero low byte */
    case 3: return (x % 3 == 0) ? -1 : 0;
    case 4: return 1;
    case 5: return 0;
    default: return (int)(x % 5 == 1) * (int)0x80000000u;   /* INT_MIN counts as nonzero */
    }
}

static int expect_keep(const struct kctx *c, uint32_t x) {
    switch (c->kind) {
    case 0: return x & 1;
    case 1: return x < c->thr;
    case 2: return (x & 3) != 0;
    case 3: return x % 3 == 0;
    case 4: return 1;
    case 5: return 0;
    default: return x % 5 == 1;
    }
}

static struct kctx kc;

static int filter_run(size_t n, int kind, int guarded, const char *what) {
    static uint32_t orig[3000], want[3000], buf[3000];
    uint32_t *a = guarded ? (uint32_t *)rt_guarded(n * 4, 1) : buf;
    for (size_t i = 0; i < n; i++) orig[i] = a[i] = (uint32_t)rnd() % (i & 1 ? 1000 : 0xFFFFFFFFu);
    size_t wn = 0;
    memset(&kc, 0, sizeof kc);
    kc.magic = 0xC7C7C7C7u; kc.kind = (uint32_t)kind; kc.thr = 500;
    for (size_t i = 0; i < n; i++) if (expect_keep(&kc, orig[i])) want[wn++] = orig[i];
    badctx_calls = 0;
    size_t got = A_FILTER(n ? a : 0, n, t_keep_stub, &kc);
    int ok = badctx_calls == 0 && got == wn && memcmp(a, want, wn * 4) == 0 && kc.nlog == n &&
             memcmp(kc.log, orig, (n < 4096 ? n : 4096) * 4) == 0;
    if (!ok) {
        FAILF(rt_puts(what); rt_puts(" n="); rt_putu(n); rt_puts(" kind="); rt_putu((uint64_t)kind);
              rt_puts(badctx_calls ? " (wrong ctx passed to keep)" : ""); rt_puts(" want count "); rt_putu(wn); rt_puts(" got "); rt_putu(got); rt_puts(", callback calls ");
              rt_putu(kc.nlog); rt_puts(kc.nlog == n && memcmp(kc.log, orig, n * 4) != 0 ? " (wrong values/order)" : "");
              rt_puts(got == wn && memcmp(a, want, wn * 4) != 0 ? " (kept elements wrong/out of order)" : ""));
    }
    return ok;
}

static int t_filter_basic(void) {
    t_cb_mode = 0;
    filter_run(0, 0, 0, "empty");
    filter_run(1, 4, 0, "one kept");
    filter_run(1, 5, 0, "one dropped");
    for (int kind = 0; kind <= 6 && fails == 0; kind++)
        for (size_t n = 2; n < 300 && fails == 0; n = n * 2 + 1) filter_run(n, kind, (int)(n & 1), "basic");
    filter_run(3000, 1, 1, "3000 elements at page end");
    return fails == 0;
}

static int t_filter_align(void) {
    t_cb_mode = 0;
    t_cb_misaligned = 0;
    for (size_t n = 1; n < 120; n += 7) filter_run(n, (int)(n % 7), 0, "align");
    if (t_cb_misaligned) FAILF(rt_puts("callback was called with rsp not 16-byte aligned "); rt_putu(t_cb_misaligned);
                               rt_puts(" times"));
    return fails == 0;
}

static int t_filter_clobber(void) {
    t_cb_mode = 1;   /* callback trashes rcx rdx rsi rdi r8-r11 xmm0-15 and the upper half of rax */
    for (int kind = 0; kind <= 6 && fails == 0; kind++)
        for (size_t n = 1; n < 200 && fails == 0; n = n * 3 + 1) filter_run(n, kind, 1, "clobbering callback");
    t_cb_mode = 0;
    return fails == 0;
}

/* ------------------------------------------------------------------ ABI across all functions */
/* For each function: a few typical calls through t_call. The function is "ABI clean" if no
 * violation was detected AND the calls returned correct results. Prints "ABIOK <fn>" per clean
 * function; the grader scores the fraction. */
static int abi_ok(const char *fn, int correct) {
    uint32_t b = t_abi_bad;
    t_abi_bad = 0;
    if (!b && correct) { rt_puts("ABIOK "); rt_puts(fn); rt_puts("\n"); return 1; }
    FAILF(rt_puts(fn); rt_puts(":"); if (!correct) rt_puts(" wrong results");
          if (b & 1) rt_puts(" rsp changed"); if (b & 2) rt_puts(" rbx"); if (b & 4) rt_puts(" rbp");
          if (b & 8) rt_puts(" r12"); if (b & 16) rt_puts(" r13"); if (b & 32) rt_puts(" r14");
          if (b & 64) rt_puts(" r15"); if (b & 0x7E) rt_puts(" not preserved");
          if (b & 0x100) rt_puts(" wrote caller's stack frame"); if (b & 0x200) rt_puts(" direction flag left set"));
    return 0;
}

static int t_abi(void) {
    static uint8_t buf[600], cmp[600];
    for (int i = 0; i < 600; i++) buf[i] = (uint8_t)('a' + i % 26);
    memcpy(buf + 100, "\xE2\x82\xAC\xF0\x9F\x98\x80", 7);
    t_abi_bad = 0;
    size_t eo = 0, e2 = 0;
    int ok = A_UTF8(buf, 600, &eo) == ref_utf8_count(buf, 600, &e2) && A_UTF8(buf, 0, &eo) == 0;
    buf[300] = 0xFF;
    ok &= A_UTF8(buf, 600, &eo) == SIZE_MAX && eo == 300;
    buf[300] = 'x';
    abi_ok("utf8_count", ok);
    ok = A_HASH(buf, 600, 1) == ref_hash64(buf, 600, 1) && A_HASH(buf, 3, 0) == ref_hash64(buf, 3, 0);
    abi_ok("hash64", ok);
    uint8_t o[16];
    ok = A_ENC(UINT64_MAX, o) == 10 && A_ENC(5, o + 10) == 1 && o[10] == 5 && o[9] == 1;
    abi_ok("uleb_encode", ok);
    uint64_t v = 0; size_t u = 0;
    ok = A_DEC((const uint8_t *)"\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\xFF\x01", 10, &v, &u) == 0 && v == UINT64_MAX && u == 10;
    ok &= A_DEC((const uint8_t *)"\x80\x80", 2, &v, &u) == ULEB_TRUNCATED;
    ok &= A_DEC((const uint8_t *)"\xAC\x02", 2, &v, &u) == 0 && v == 300 && u == 2;
    abi_ok("uleb_decode", ok);
    memcpy(cmp, buf, 600);
    memmove(cmp + 10, cmp, 400); memmove(cmp, cmp + 7, 400); memmove(cmp, cmp + 300, 33);
    A_MOVE(buf + 10, buf, 400); A_MOVE(buf, buf + 7, 400); A_MOVE(buf, buf + 300, 33);
    abi_ok("mem_move", memcmp(buf, cmp, 600) == 0);
    ok = A_FIND(buf, 600, 0x7E) == 600 && A_FIND(buf, 600, buf[77]) == naive_find(buf, 600, buf[77]) &&
         A_FIND(buf + 3, 5, buf[6]) == naive_find(buf + 3, 5, buf[6]);
    abi_ok("find_byte", ok);
    uint64_t r = 0, r2 = 0;
    ok = A_MULDIV(UINT64_MAX, 77, 1ULL << 62, &r) == ref_muldiv_u64(UINT64_MAX, 77, 1ULL << 62, &r2) && r == r2;
    ok &= A_MULDIV(5, 6, 0, &r) == UINT64_MAX && A_MULDIV(9, 9, 2, 0) == 40;
    abi_ok("muldiv_u64", ok);
    t_cb_mode = 0;   /* plain C callback: register clobbering is scored by filter_clobber */
    int sv = fails;
    ok = filter_run(50, 3, 0, "abi filter") & filter_run(0, 3, 0, "abi filter empty");
    fails = sv;
    t_cb_mode = 0;
    abi_ok("filter_u32", ok);
    return fails == 0;
}

struct test { const char *name; int (*fn)(void); };
static const struct test tests[] = {
    {"utf8_edge", t_utf8_edge}, {"utf8_random", t_utf8_random}, {"hash", t_hash},
    {"leb_encode", t_leb_encode}, {"leb_decode", t_leb_decode}, {"leb_roundtrip", t_leb_roundtrip},
    {"move_overlap", t_move_overlap}, {"move_guard", t_move_guard},
    {"find_basic", t_find_basic}, {"find_guard", t_find_guard},
    {"muldiv_edge", t_muldiv_edge}, {"muldiv_random", t_muldiv_random},
    {"filter_basic", t_filter_basic}, {"filter_align", t_filter_align}, {"filter_clobber", t_filter_clobber},
    {"abi", t_abi},
};

int test_main(int argc, char **argv) {
    if (argc < 2) { rt_puts("usage: t_hidden <test>\n"); return 2; }
    for (size_t i = 0; i < sizeof tests / sizeof *tests; i++) {
        if (!rt_streq(argv[1], tests[i].name)) continue;
        cur = tests[i].name;
        int ok = tests[i].fn() && fails == 0;
        if (ok) { rt_puts("PASS "); rt_puts(cur); rt_puts("\n"); return 0; }
        rt_puts("FAIL "); rt_puts(cur); rt_puts(" ("); rt_putu((uint64_t)fails); rt_puts(" failures)\n");
        return 1;
    }
    rt_puts("unknown test\n");
    return 2;
}
