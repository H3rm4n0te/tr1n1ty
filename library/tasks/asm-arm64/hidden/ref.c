/* Reference implementations in C, used for differential testing. */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

int ref_parse_i64(const char *s, int64_t *out, const char **endp) {
    const char *p = s;
    int neg = 0;
    if (*p == '-') { neg = 1; p++; }
    else if (*p == '+') p++;
    const char *d = p;
    uint64_t mag = 0;
    int ovf = 0;
    while (*p >= '0' && *p <= '9') {
        unsigned dig = (unsigned)(*p - '0');
        if (!ovf) {
            if (mag > (UINT64_MAX - dig) / 10) ovf = 1;
            else mag = mag * 10 + dig;
        }
        p++;
    }
    if (p == d) {
        *out = 0;
        if (endp) *endp = s;
        return -1;
    }
    if (endp) *endp = p;
    uint64_t lim = neg ? (1ull << 63) : (1ull << 63) - 1;
    if (ovf || mag > lim) {
        *out = neg ? INT64_MIN : INT64_MAX;
        return -2;
    }
    *out = neg ? (int64_t)(0 - mag) : (int64_t)mag;
    return 0;
}

static const char A[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

size_t ref_b64_encode(const void *src, size_t n, char *dst) {
    const unsigned char *s = src;
    char *o = dst;
    size_t i = 0;
    for (; i + 3 <= n; i += 3) {
        uint32_t v = (uint32_t)s[i] << 16 | (uint32_t)s[i + 1] << 8 | s[i + 2];
        *o++ = A[v >> 18]; *o++ = A[v >> 12 & 63]; *o++ = A[v >> 6 & 63]; *o++ = A[v & 63];
    }
    if (n - i == 1) {
        uint32_t v = (uint32_t)s[i] << 16;
        *o++ = A[v >> 18]; *o++ = A[v >> 12 & 63]; *o++ = '='; *o++ = '=';
    } else if (n - i == 2) {
        uint32_t v = (uint32_t)s[i] << 16 | (uint32_t)s[i + 1] << 8;
        *o++ = A[v >> 18]; *o++ = A[v >> 12 & 63]; *o++ = A[v >> 6 & 63]; *o++ = '=';
    }
    *o = 0;
    return (size_t)(o - dst);
}

static int val(unsigned char c) {
    const char *p = c ? memchr(A, c, 64) : NULL;
    return p ? (int)(p - A) : -1;
}

int64_t ref_b64_decode(const char *src, size_t n, void *dst) {
    const unsigned char *s = (const unsigned char *)src;
    unsigned char *o = dst;
    if (n % 4) return -1;
    for (size_t i = 0; i < n; i += 4) {
        int last = i + 4 == n;
        int a = val(s[i]), b = val(s[i + 1]), c = val(s[i + 2]), d = val(s[i + 3]);
        if (a < 0 || b < 0) return -1;
        if (last && s[i + 2] == '=' && s[i + 3] == '=') {
            if (b & 15) return -1;
            *o++ = (unsigned char)(a << 2 | b >> 4);
        } else if (last && s[i + 3] == '=') {
            if (c < 0 || (c & 3)) return -1;
            uint32_t v = (uint32_t)a << 18 | (uint32_t)b << 12 | (uint32_t)c << 6;
            *o++ = (unsigned char)(v >> 16); *o++ = (unsigned char)(v >> 8);
        } else {
            if (c < 0 || d < 0) return -1;
            uint32_t v = (uint32_t)a << 18 | (uint32_t)b << 12 | (uint32_t)c << 6 | (uint32_t)d;
            *o++ = (unsigned char)(v >> 16); *o++ = (unsigned char)(v >> 8); *o++ = (unsigned char)v;
        }
    }
    return (int64_t)(o - (unsigned char *)dst);
}

uint32_t ref_crc32(uint32_t crc, const void *buf, size_t n) {
    static uint32_t T[256];
    if (!T[1])
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t c = i;
            for (int k = 0; k < 8; k++) c = c & 1 ? (c >> 1) ^ 0xEDB88320u : c >> 1;
            T[i] = c;
        }
    const unsigned char *p = buf;
    crc = ~crc;
    while (n--) crc = T[(crc ^ *p++) & 255] ^ (crc >> 8);
    return ~crc;
}

uint64_t ref_mulmod(uint64_t a, uint64_t b, uint64_t m) {
    if (!m) return 0;
    return (uint64_t)((unsigned __int128)a * b % m);
}
