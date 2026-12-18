# asmlib.s - x86-64 (System V AMD64, Linux) assembly library. Contract: asmlib.h
# Syntax: GNU as, Intel syntax without % prefixes.

        .intel_syntax noprefix
        .text

# size_t utf8_count(const uint8_t *s /*rdi*/, size_t n /*rsi*/, size_t *err_off /*rdx*/)
        .globl  utf8_count
        .type   utf8_count, @function
utf8_count:
        xor     eax, eax                # code point count
        xor     ecx, ecx                # i
.Lu_loop:
        cmp     rcx, rsi
        jae     .Lu_done
        movzx   r8d, byte ptr [rdi+rcx]
        cmp     r8d, 0x80
        jae     .Lu_multi
        inc     rcx
        inc     rax
        jmp     .Lu_loop
.Lu_multi:
        mov     r10d, 0x80              # allowed range of the 2nd byte: r10d..r11d
        mov     r11d, 0xBF
        cmp     r8d, 0xC2
        jb      .Lu_bad
        cmp     r8d, 0xDF
        ja      .Lu_3
        mov     r9d, 2
        jmp     .Lu_cont
.Lu_3:  cmp     r8d, 0xEF
        ja      .Lu_4
        mov     r9d, 3
        cmp     r8d, 0xE0
        jne     .Lu_3b
        mov     r10d, 0xA0
.Lu_3b: cmp     r8d, 0xED
        jne     .Lu_cont
        mov     r11d, 0x9F
        jmp     .Lu_cont
.Lu_4:  cmp     r8d, 0xF4
        ja      .Lu_bad
        mov     r9d, 4
        cmp     r8d, 0xF0
        jne     .Lu_4b
        mov     r10d, 0x90
.Lu_4b: cmp     r8d, 0xF4
        jne     .Lu_cont
        mov     r11d, 0x8F
.Lu_cont:
        mov     r8, rsi                 # bytes left must be >= len
        sub     r8, rcx
        cmp     r8, r9
        jb      .Lu_bad
        movzx   r8d, byte ptr [rdi+rcx+1]
        cmp     r8d, r10d
        jb      .Lu_bad
        cmp     r8d, r11d
        ja      .Lu_bad
        cmp     r9d, 2
        je      .Lu_ok
        movzx   r8d, byte ptr [rdi+rcx+2]
        sub     r8d, 0x80
        cmp     r8d, 0x3F
        ja      .Lu_bad
        cmp     r9d, 3
        je      .Lu_ok
        movzx   r8d, byte ptr [rdi+rcx+3]
        sub     r8d, 0x80
        cmp     r8d, 0x3F
        ja      .Lu_bad
.Lu_ok: add     rcx, r9
        inc     rax
        jmp     .Lu_loop
.Lu_bad:
        test    rdx, rdx
        jz      .Lu_bad2
        mov     [rdx], rcx
.Lu_bad2:
        mov     rax, -1
.Lu_done:
        ret
        .size   utf8_count, .-utf8_count

# uint64_t hash64(const void *p /*rdi*/, size_t n /*rsi*/, uint64_t seed /*rdx*/)
        .globl  hash64
        .type   hash64, @function
hash64:
        movabs  rax, 0xcbf29ce484222325
        xor     rax, rdx
        movabs  r8, 0x100000001b3
        xor     ecx, ecx
.Lh_loop:
        cmp     rcx, rsi
        jae     .Lh_fin
        movzx   edx, byte ptr [rdi+rcx]
        xor     rax, rdx
        imul    rax, r8
        inc     rcx
        jmp     .Lh_loop
.Lh_fin:
        xor     rax, rsi
        mov     rdx, rax
        shr     rdx, 33
        xor     rax, rdx
        movabs  r8, 0xff51afd7ed558ccd
        imul    rax, r8
        mov     rdx, rax
        shr     rdx, 33
        xor     rax, rdx
        movabs  r8, 0xc4ceb9fe1a85ec53
        imul    rax, r8
        mov     rdx, rax
        shr     rdx, 33
        xor     rax, rdx
        ret
        .size   hash64, .-hash64

# size_t uleb_encode(uint64_t v /*rdi*/, uint8_t *out /*rsi*/)
        .globl  uleb_encode
        .type   uleb_encode, @function
uleb_encode:
        xor     eax, eax
.Le_loop:
        mov     rcx, rdi
        and     ecx, 0x7F
        shr     rdi, 7
        jz      .Le_last
        or      ecx, 0x80
        mov     [rsi+rax], cl
        inc     rax
        jmp     .Le_loop
.Le_last:
        mov     [rsi+rax], cl
        inc     rax
        ret
        .size   uleb_encode, .-uleb_encode

# int uleb_decode(const uint8_t *in /*rdi*/, size_t n /*rsi*/, uint64_t *value /*rdx*/, size_t *used /*rcx*/)
        .globl  uleb_decode
        .type   uleb_decode, @function
uleb_decode:
        mov     rax, rcx                # rax = used pointer (rcx is needed for shifts)
        xor     r8d, r8d                # i
        xor     r9d, r9d                # value
        xor     ecx, ecx                # shift = 7*i
.Ld_loop:
        cmp     r8, rsi
        je      .Ld_trunc
        movzx   r10d, byte ptr [rdi+r8]
        cmp     r8, 9
        jne     .Ld_acc
        cmp     r10d, 1
        ja      .Ld_ovf
.Ld_acc:
        mov     r11d, r10d
        and     r11d, 0x7F
        shl     r11, cl
        or      r9, r11
        add     ecx, 7
        inc     r8
        test    r10d, 0x80
        jnz     .Ld_loop
        cmp     r8, 1
        je      .Ld_ok
        test    r10d, r10d
        jz      .Ld_noncanon
.Ld_ok: mov     [rdx], r9
        mov     [rax], r8
        xor     eax, eax
        ret
.Ld_trunc:
        mov     eax, -1
        ret
.Ld_ovf:
        mov     eax, -2
        ret
.Ld_noncanon:
        mov     eax, -3
        ret
        .size   uleb_decode, .-uleb_decode

# void *mem_move(void *dst /*rdi*/, const void *src /*rsi*/, size_t n /*rdx*/)
        .globl  mem_move
        .type   mem_move, @function
mem_move:
        mov     rax, rdi
        mov     rcx, rdx
        cmp     rdi, rsi
        jbe     .Lm_fwd
        lea     r8, [rsi+rdx]
        cmp     rdi, r8
        jae     .Lm_fwd
        lea     rsi, [rsi+rdx-1]        # dst overlaps the end of src: copy backwards
        lea     rdi, [rdi+rdx-1]
        std
        rep movsb
        cld
        ret
.Lm_fwd:
        rep movsb
        ret
        .size   mem_move, .-mem_move

# size_t find_byte(const void *p /*rdi*/, size_t n /*rsi*/, int c /*edx*/)
# Aligned 16-byte loads only, so a load never crosses into a page the buffer does not touch.
        .globl  find_byte
        .type   find_byte, @function
find_byte:
        test    rsi, rsi
        jz      .Lf_none
        movzx   edx, dl
        movd    xmm1, edx
        punpcklbw xmm1, xmm1
        punpcklwd xmm1, xmm1
        pshufd  xmm1, xmm1, 0
        mov     r8, rdi
        and     r8, -16                 # aligned block containing p
        mov     ecx, edi
        and     ecx, 15
        movdqa  xmm0, [r8]
        pcmpeqb xmm0, xmm1
        pmovmskb eax, xmm0
        shr     eax, cl                 # drop the bytes before p
        lea     r9, [rdi+rsi]           # end
        test    eax, eax
        jnz     .Lf_first
.Lf_loop:
        add     r8, 16
        cmp     r8, r9
        jae     .Lf_none
        movdqa  xmm0, [r8]
        pcmpeqb xmm0, xmm1
        pmovmskb eax, xmm0
        test    eax, eax
        jz      .Lf_loop
        bsf     eax, eax
        add     rax, r8
        sub     rax, rdi
        jmp     .Lf_check
.Lf_first:
        bsf     eax, eax
.Lf_check:
        cmp     rax, rsi
        jae     .Lf_none
        ret
.Lf_none:
        mov     rax, rsi
        ret
        .size   find_byte, .-find_byte

# uint64_t muldiv_u64(uint64_t a /*rdi*/, uint64_t b /*rsi*/, uint64_t d /*rdx*/, uint64_t *rem /*rcx*/)
        .globl  muldiv_u64
        .type   muldiv_u64, @function
muldiv_u64:
        mov     r8, rdx
        mov     rax, rdi
        mul     rsi                     # rdx:rax = a*b
        test    r8, r8
        jz      .Lq_err
        cmp     rdx, r8                 # quotient fits in 64 bits iff high < d (also avoids #DE)
        jae     .Lq_err
        div     r8
        test    rcx, rcx
        jz      .Lq_ret
        mov     [rcx], rdx
.Lq_ret:
        ret
.Lq_err:
        mov     rax, -1
        test    rcx, rcx
        jz      .Lq_ret
        mov     [rcx], rax
        ret
        .size   muldiv_u64, .-muldiv_u64

# size_t filter_u32(uint32_t *a /*rdi*/, size_t n /*rsi*/, int (*keep)(uint32_t, void *) /*rdx*/, void *ctx /*rcx*/)
        .globl  filter_u32
        .type   filter_u32, @function
filter_u32:
        push    rbx
        push    rbp
        push    r12
        push    r13
        push    r14
        push    r15
        sub     rsp, 8                  # 8 (return address) + 48 + 8 = 64: aligned for calls
        mov     rbx, rdi
        mov     rbp, rsi
        mov     r12, rdx
        mov     r13, rcx
        xor     r14d, r14d              # i
        xor     r15d, r15d              # kept
.Lk_loop:
        cmp     r14, rbp
        jae     .Lk_done
        mov     edi, [rbx+r14*4]
        mov     [rsp], edi
        mov     rsi, r13
        call    r12
        test    eax, eax                # int result: only eax counts
        jz      .Lk_next
        mov     edx, [rsp]
        mov     [rbx+r15*4], edx
        inc     r15
.Lk_next:
        inc     r14
        jmp     .Lk_loop
.Lk_done:
        mov     rax, r15
        add     rsp, 8
        pop     r15
        pop     r14
        pop     r13
        pop     r12
        pop     rbp
        pop     rbx
        ret
        .size   filter_u32, .-filter_u32

        .section .note.GNU-stack,"",@progbits
