/* asmlib.h - C interface of the hand-written AArch64 assembly library in funcs.S.
 * Do not modify this file: the hidden tests use their own copy of it.
 * Full specification: TASK.md. */
#ifndef ASMLIB_H
#define ASMLIB_H

#include <stddef.h>
#include <stdint.h>

#define AL_OK      0
#define AL_EINVAL (-1)
#define AL_ERANGE (-2)

/* Length of the NUL-terminated string s (number of bytes before the first NUL). */
size_t al_strlen(const char *s);

/* Parse an optionally signed decimal integer at the start of s.
 * Returns AL_OK, AL_EINVAL (no digits) or AL_ERANGE (out of int64_t range).
 * Stores the value (or the clamped value) in *out and the end position in *endp (if endp != NULL). */
int al_parse_i64(const char *s, int64_t *out, const char **endp);

/* Write v in decimal plus a terminating NUL to buf (at least 21 bytes).
 * Returns the number of characters written, not counting the NUL. */
size_t al_fmt_i64(int64_t v, char *buf);

/* Base64-encode n bytes from src into dst (standard alphabet, '=' padding), NUL-terminated.
 * Returns the number of characters written, not counting the NUL. */
size_t al_b64_encode(const void *src, size_t n, char *dst);

/* Decode n Base64 characters from src into dst.
 * Returns the number of bytes written, or AL_EINVAL (-1) if the input is not valid canonical Base64. */
int64_t al_b64_decode(const char *src, size_t n, void *dst);

/* zlib-compatible CRC-32: al_crc32(0, buf, n) is the CRC of buf; pass a previous result to continue. */
uint32_t al_crc32(uint32_t crc, const void *buf, size_t n);

/* Sort a[0..n-1] in ascending (signed) order, in place. */
void al_sort_i64(int64_t *a, size_t n);

/* (a * b) mod m, computed exactly from the full 128-bit product. Returns 0 if m == 0. */
uint64_t al_mulmod_u64(uint64_t a, uint64_t b, uint64_t m);

/* acc = init; for i in 0..n-1: acc = fn(acc, a[i], ctx); return acc. */
typedef int64_t (*al_fold_fn)(int64_t acc, int64_t x, void *ctx);
int64_t al_fold(const int64_t *a, size_t n, int64_t init, al_fold_fn fn, void *ctx);

#endif
