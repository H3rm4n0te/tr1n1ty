/* asmlib.h - contract for the hand-written x86-64 assembly library in asmlib.s
 *
 * Target: x86-64 Linux, System V AMD64 ABI. All functions are implemented in asmlib.s
 * (GNU assembler). This header is what C callers (the tests) include.
 *
 * Rules that apply to EVERY function below
 *  - Follow the System V AMD64 calling convention: arguments in rdi, rsi, rdx, rcx, r8;
 *    result in rax. Preserve rbx, rbp, r12, r13, r14, r15 and rsp. The direction flag
 *    must be clear on return. Do not write to the caller's stack frame (anything at or above
 *    your return address); leaf functions may use the 128-byte red zone below rsp.
 *  - Memory: never WRITE outside the output ranges a function documents. Never READ outside
 *    the input ranges, with one exception: a read may touch bytes outside the range only if
 *    they lie in an aligned 16-byte block (address multiple of 16) that also contains at
 *    least one byte inside the range (such a block can never cross a page boundary).
 *    Hidden tests put buffers right next to unmapped pages, so any other out-of-range access
 *    crashes the test.
 *  - When a length n is 0 the pointer for that range may be NULL and must not be accessed.
 *  - No global or static mutable state; functions must be safe to call from several threads.
 */
#ifndef ASMLIB_H
#define ASMLIB_H

#include <stddef.h>
#include <stdint.h>

/* 1. Strict UTF-8 validation + code point count.
 *
 * Validates s[0..n) as UTF-8 per Unicode Table 3-7 (well-formed byte sequences):
 *
 *     code points         byte 1   byte 2   byte 3   byte 4
 *     U+0000..U+007F      00..7F
 *     U+0080..U+07FF      C2..DF   80..BF
 *     U+0800..U+0FFF      E0       A0..BF   80..BF
 *     U+1000..U+CFFF      E1..EC   80..BF   80..BF
 *     U+D000..U+D7FF      ED       80..9F   80..BF
 *     U+E000..U+FFFF      EE..EF   80..BF   80..BF
 *     U+10000..U+3FFFF    F0       90..BF   80..BF   80..BF
 *     U+40000..U+FFFFF    F1..F3   80..BF   80..BF   80..BF
 *     U+100000..U+10FFFF  F4       80..8F   80..BF   80..BF
 *
 * (So overlong forms, surrogates D800..DFFF, values above 10FFFF and the bytes C0, C1,
 * F5..FF are all invalid. A 00 byte is a valid code point, not a terminator.)
 *
 * Returns the number of code points if all n bytes are valid (0 when n == 0); *err_off is
 * then left unchanged. Otherwise returns SIZE_MAX and, if err_off != NULL, stores in
 * *err_off the offset of the LEAD byte of the first ill-formed sequence: decoding goes left
 * to right; a byte that cannot start a sequence (80..BF, C0, C1, F5..FF) is reported at its
 * own offset; a sequence with a wrong continuation byte, or one cut off by the end of the
 * input, is reported at the offset of its lead byte.
 * Examples: "a\xC3" -> SIZE_MAX, off 1.  "ab\xE2\x82\x28" -> SIZE_MAX, off 2.
 *           "\xED\xA0\x80" -> SIZE_MAX, off 0.  "\xF0\x9F\x98\x80x" -> 2.
 */
size_t utf8_count(const uint8_t *s, size_t n, size_t *err_off);

/* 2. 64-bit hash: FNV-1a followed by a finalizer. Exactly:
 *
 *     h = 0xcbf29ce484222325 ^ seed
 *     for each byte b of p[0..n): h ^= b; h *= 0x00000100000001b3   (mod 2^64)
 *     h ^= n
 *     h ^= h >> 33; h *= 0xff51afd7ed558ccd
 *     h ^= h >> 33; h *= 0xc4ceb9fe1a85ec53
 *     h ^= h >> 33
 *     return h
 */
uint64_t hash64(const void *p, size_t n, uint64_t seed);

/* 3. Unsigned LEB128.
 *
 * uleb_encode: writes the SHORTEST unsigned LEB128 encoding of v to out (7 bits per byte,
 * least significant group first, bit 7 set on every byte except the last) and returns the
 * number of bytes written (1..10). Writes exactly that many bytes, nothing more.
 * Examples: 0 -> 00; 127 -> 7F; 128 -> 80 01; 624485 -> E5 8E 26;
 *           UINT64_MAX -> FF FF FF FF FF FF FF FF FF 01.
 *
 * uleb_decode: decodes one value from in[0..n). Bytes are examined in order i = 0, 1, ...;
 * for each i the FIRST rule that applies decides:
 *   a. i == n                                   -> return ULEB_TRUNCATED  (also when n == 0)
 *   b. i == 9 and (in[9] has bit 7 set or in[9] > 1)
 *                                               -> return ULEB_OVERFLOW   (value needs > 64 bits)
 *   c. in[i] has bit 7 set                      -> continue with i + 1
 *   d. i > 0 and in[i] == 0                     -> return ULEB_NONCANONICAL (not the shortest form)
 *   e. otherwise                                -> success: *value = decoded value,
 *                                                  *used = i + 1, return ULEB_OK
 * So at most 10 bytes are read and never more than n. On any error *value and *used are
 * left unchanged. value and used are never NULL.
 * Examples: (80 80, n=2) -> TRUNCATED; (80 00) -> NONCANONICAL; (00) -> OK 0 used 1;
 *           (FF x9, 01) -> OK UINT64_MAX used 10; (FF x9, 02) -> OVERFLOW;
 *           (E5 8E 26 FF, n=4) -> OK 624485 used 3.
 */
#define ULEB_OK            0
#define ULEB_TRUNCATED   (-1)
#define ULEB_OVERFLOW    (-2)
#define ULEB_NONCANONICAL (-3)
size_t uleb_encode(uint64_t v, uint8_t *out);
int uleb_decode(const uint8_t *in, size_t n, uint64_t *value, size_t *used);

/* 4. memmove: copies n bytes from src to dst; the ranges may overlap in any way.
 * Afterwards dst[0..n) holds what src[0..n) held before the call. Returns dst.
 * Writes only dst[0..n).
 */
void *mem_move(void *dst, const void *src, size_t n);

/* 5. Find a byte: returns the index of the first byte in p[0..n) equal to (uint8_t)c,
 * or n if there is none. Only the low 8 bits of c matter (c = 0x141 searches for 0x41).
 * MUST use SSE2 (or newer) to compare 16 bytes per step (e.g. pcmpeqb + pmovmskb, or
 * SSE4.2 pcmpestri); the grader checks that find_byte contains such an instruction.
 * Remember the memory rule above: an unaligned 16-byte load that runs past the end of the
 * buffer can cross into an unmapped page.
 */
size_t find_byte(const void *p, size_t n, int c);

/* 6. 64x64/64 multiply-divide with a 128-bit intermediate.
 *
 * Computes q = floor(a * b / d) and r = (a * b) mod d exactly (a * b is a full 128-bit
 * product). On success returns q and, if rem != NULL, stores r in *rem.
 * Errors: if d == 0, or q does not fit in 64 bits, returns UINT64_MAX and, if rem != NULL,
 * stores UINT64_MAX in *rem (a real remainder is always < d, so it can never be UINT64_MAX).
 * The function must never fault (no #DE / SIGFPE), whatever the inputs.
 * Examples: (6, 7, 4) -> 10 rem 2; (2^63, 4, 2) -> 2^64 does not fit -> error;
 *           (UINT64_MAX, UINT64_MAX, UINT64_MAX) -> UINT64_MAX rem 0 (a success).
 */
uint64_t muldiv_u64(uint64_t a, uint64_t b, uint64_t d, uint64_t *rem);

/* 7. Stable in-place filter with a callback.
 *
 * Calls keep(a[i], ctx) exactly once for each i = 0 .. n-1, in increasing order, passing
 * the element's original value and ctx unchanged. Moves the elements for which keep
 * returned nonzero to the front of a, preserving their relative order, and returns how
 * many were kept. a[count..n) are unspecified afterwards. Writes only a[0..n).
 *
 * keep is an ordinary C function under the System V ABI, so:
 *  - rsp must be a multiple of 16 at the call instruction;
 *  - keep may change ALL caller-saved registers: rax, rcx, rdx, rsi, rdi, r8-r11 and
 *    xmm0-xmm15 (the hidden test's callback does exactly that);
 *  - keep returns an int: only eax is meaningful, the upper 32 bits of rax are garbage
 *    (the hidden callback sets them to nonzero junk).
 */
size_t filter_u32(uint32_t *a, size_t n, int (*keep)(uint32_t x, void *ctx), void *ctx);

#endif
