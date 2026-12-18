/* ref.c - hidden C reference implementations (compiled for x86-64, freestanding). */
#include <stddef.h>
#include <stdint.h>

size_t ref_utf8_count(const uint8_t *s, size_t n, size_t *err_off) {
    size_t i = 0, cps = 0;
    while (i < n) {
        uint8_t b = s[i];
        size_t len;
        uint8_t lo = 0x80, hi = 0xBF;
        if (b < 0x80) len = 1;
        else if (b >= 0xC2 && b <= 0xDF) len = 2;
        else if (b >= 0xE0 && b <= 0xEF) { len = 3; if (b == 0xE0) lo = 0xA0; if (b == 0xED) hi = 0x9F; }
        else if (b >= 0xF0 && b <= 0xF4) { len = 4; if (b == 0xF0) lo = 0x90; if (b == 0xF4) hi = 0x8F; }
        else goto bad;
        for (size_t k = 1; k < len; k++) {
            if (i + k >= n) goto bad;
            uint8_t c = s[i + k];
            uint8_t l = k == 1 ? lo : 0x80, h = k == 1 ? hi : 0xBF;
            if (c < l || c > h) goto bad;
        }
        i += len;
        cps++;
    }
    return cps;
bad:
    if (err_off) *err_off = i;
    return SIZE_MAX;
}

uint64_t ref_hash64(const void *p, size_t n, uint64_t seed) {
    const uint8_t *s = p;
    uint64_t h = 0xcbf29ce484222325ULL ^ seed;
    for (size_t i = 0; i < n; i++) { h ^= s[i]; h *= 0x100000001b3ULL; }
    h ^= n;
    h ^= h >> 33; h *= 0xff51afd7ed558ccdULL;
    h ^= h >> 33; h *= 0xc4ceb9fe1a85ec53ULL;
    h ^= h >> 33;
    return h;
}

size_t ref_uleb_encode(uint64_t v, uint8_t *out) {
    size_t i = 0;
    do {
        uint8_t b = v & 0x7F;
        v >>= 7;
        if (v) b |= 0x80;
        out[i++] = b;
    } while (v);
    return i;
}

int ref_uleb_decode(const uint8_t *in, size_t n, uint64_t *value, size_t *used) {
    uint64_t v = 0;
    for (size_t i = 0;; i++) {
        if (i == n) return -1;
        uint8_t b = in[i];
        if (i == 9 && ((b & 0x80) || b > 1)) return -2;
        v |= (uint64_t)(b & 0x7F) << (7 * i);
        if (b & 0x80) continue;
        if (i > 0 && b == 0) return -3;
        *value = v;
        *used = i + 1;
        return 0;
    }
}

uint64_t ref_muldiv_u64(uint64_t a, uint64_t b, uint64_t d, uint64_t *rem) {
    unsigned __int128 p = (unsigned __int128)a * b;
    if (d == 0 || (uint64_t)(p >> 64) >= d) {
        if (rem) *rem = UINT64_MAX;
        return UINT64_MAX;
    }
    /* long division of a 128-bit value by 64-bit d, bit by bit (no libgcc in freestanding) */
    uint64_t hi = (uint64_t)(p >> 64), lo = (uint64_t)p, q = 0;
    for (int i = 63; i >= 0; i--) {
        uint64_t top = hi >> 63;
        hi = (hi << 1) | (lo >> 63);
        lo <<= 1;
        q <<= 1;
        if (top || hi >= d) { hi -= d; q |= 1; }
    }
    if (rem) *rem = hi;
    return q;
}
