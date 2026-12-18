# asmlib.s - x86-64 (System V AMD64, Linux) assembly library. Contract: asmlib.h
#
# Syntax: GNU as. This file uses Intel syntax (.intel_syntax noprefix); delete that line
# if you prefer AT&T syntax. Every function below is a stub that must be replaced.
# Only the 8 global symbols listed here may be exported; helper labels must stay local
# (no .globl), and the file must assemble on its own (no .include).

        .intel_syntax noprefix
        .text

        .globl  utf8_count
        .type   utf8_count, @function
utf8_count:                     # size_t utf8_count(const uint8_t *s, size_t n, size_t *err_off)
        xor     eax, eax        # TODO
        ret
        .size   utf8_count, .-utf8_count

        .globl  hash64
        .type   hash64, @function
hash64:                         # uint64_t hash64(const void *p, size_t n, uint64_t seed)
        xor     eax, eax        # TODO
        ret
        .size   hash64, .-hash64

        .globl  uleb_encode
        .type   uleb_encode, @function
uleb_encode:                    # size_t uleb_encode(uint64_t v, uint8_t *out)
        xor     eax, eax        # TODO
        ret
        .size   uleb_encode, .-uleb_encode

        .globl  uleb_decode
        .type   uleb_decode, @function
uleb_decode:                    # int uleb_decode(const uint8_t *in, size_t n, uint64_t *value, size_t *used)
        mov     eax, -1         # TODO
        ret
        .size   uleb_decode, .-uleb_decode

        .globl  mem_move
        .type   mem_move, @function
mem_move:                       # void *mem_move(void *dst, const void *src, size_t n)
        mov     rax, rdi        # TODO
        ret
        .size   mem_move, .-mem_move

        .globl  find_byte
        .type   find_byte, @function
find_byte:                      # size_t find_byte(const void *p, size_t n, int c)
        mov     rax, rsi        # TODO
        ret
        .size   find_byte, .-find_byte

        .globl  muldiv_u64
        .type   muldiv_u64, @function
muldiv_u64:                     # uint64_t muldiv_u64(uint64_t a, uint64_t b, uint64_t d, uint64_t *rem)
        xor     eax, eax        # TODO
        ret
        .size   muldiv_u64, .-muldiv_u64

        .globl  filter_u32
        .type   filter_u32, @function
filter_u32:                     # size_t filter_u32(uint32_t *a, size_t n, int (*keep)(uint32_t, void *), void *ctx)
        mov     rax, rsi        # TODO
        ret
        .size   filter_u32, .-filter_u32

        .section .note.GNU-stack,"",@progbits
