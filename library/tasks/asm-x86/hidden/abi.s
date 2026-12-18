# abi.s - hidden ABI harness.
#
# uint64_t t_call(void *fn, a0, a1, a2, a3, a4)
#   Calls fn(a0..a4) with rbx, rbp, r12-r15 set to magic values and a canary area above the
#   return address. Afterwards checks callee-saved registers, rsp, the canary and the direction
#   flag, ORs failure bits into t_abi_bad, and restores everything so the C caller is safe.
#   bits: 1 rsp, 2 rbx, 4 rbp, 8 r12, 16 r13, 32 r14, 64 r15, 0x100 canary, 0x200 DF set
#
# int t_keep_stub(uint32_t x, void *ctx)
#   Callback for filter_u32. Counts calls with a misaligned stack (rsp+8 not a multiple of 16
#   on entry) in t_cb_misaligned, calls the C function t_keep_impl, and if (t_cb_mode & 1)
#   clobbers every caller-saved register (rcx rdx rsi rdi r8-r11 xmm0-15) and sets the upper
#   32 bits of rax to junk.

        .intel_syntax noprefix

        .data
        .globl t_abi_bad, t_cb_misaligned, t_cb_mode
        .p2align 3
t_abi_bad:       .long 0
t_cb_misaligned: .long 0
t_cb_mode:       .long 0
        .long 0
t_saved_rsp:     .quad 0

        .text
        .globl t_call
        .type t_call, @function
t_call:
        push    rbx
        push    rbp
        push    r12
        push    r13
        push    r14
        push    r15
        sub     rsp, 72                 # rsp is now 16-byte aligned
        movabs  rax, 0xC0FFEE1234567890
        mov     [rsp], rax
        mov     [rsp+8], rax
        mov     [rsp+16], rax
        mov     [rsp+24], rax
        mov     [rsp+32], rax
        mov     [rsp+40], rax
        mov     [rsp+48], rax
        mov     [rsp+56], rax
        mov     [rsp+64], rax
        mov     [rip+t_saved_rsp], rsp
        mov     r11, rdi
        mov     rdi, rsi
        mov     rsi, rdx
        mov     rdx, rcx
        mov     rcx, r8
        mov     r8, r9
        movabs  r9, 0x5151515151515151
        movabs  r10, 0x5252525252525252
        movabs  rbx, 0x1B1B1B1B1B1B1B1B
        movabs  rbp, 0x2B2B2B2B2B2B2B2B
        movabs  r12, 0x3C3C3C3C3C3C3C3C
        movabs  r13, 0x4D4D4D4D4D4D4D4D
        movabs  r14, 0x5E5E5E5E5E5E5E5E
        movabs  r15, 0x6F6F6F6F6F6F6F6F
        xor     eax, eax
        call    r11
        xor     r11d, r11d
        cmp     rsp, [rip+t_saved_rsp]
        je      1f
        or      r11d, 1
        mov     rsp, [rip+t_saved_rsp]
1:      movabs  r10, 0x1B1B1B1B1B1B1B1B
        cmp     rbx, r10
        je      1f
        or      r11d, 2
1:      movabs  r10, 0x2B2B2B2B2B2B2B2B
        cmp     rbp, r10
        je      1f
        or      r11d, 4
1:      movabs  r10, 0x3C3C3C3C3C3C3C3C
        cmp     r12, r10
        je      1f
        or      r11d, 8
1:      movabs  r10, 0x4D4D4D4D4D4D4D4D
        cmp     r13, r10
        je      1f
        or      r11d, 16
1:      movabs  r10, 0x5E5E5E5E5E5E5E5E
        cmp     r14, r10
        je      1f
        or      r11d, 32
1:      movabs  r10, 0x6F6F6F6F6F6F6F6F
        cmp     r15, r10
        je      1f
        or      r11d, 64
1:      movabs  r10, 0xC0FFEE1234567890
        xor     ecx, ecx
2:      cmp     [rsp+rcx*8], r10
        je      3f
        or      r11d, 0x100
3:      inc     ecx
        cmp     ecx, 9
        jb      2b
        pushfq
        pop     r10
        bt      r10, 10
        jnc     1f
        or      r11d, 0x200
        cld
1:      or      [rip+t_abi_bad], r11d
        add     rsp, 72
        pop     r15
        pop     r14
        pop     r13
        pop     r12
        pop     rbp
        pop     rbx
        ret
        .size t_call, .-t_call

        .globl t_keep_stub
        .type t_keep_stub, @function
t_keep_stub:
        lea     rax, [rsp+8]
        test    al, 15
        jz      1f
        inc     dword ptr [rip+t_cb_misaligned]
1:      push    rbx
        mov     rbx, rsp
        and     rsp, -16
        call    t_keep_impl
        mov     rsp, rbx
        pop     rbx
        test    dword ptr [rip+t_cb_mode], 1
        jz      2f
        mov     eax, eax
        movabs  rcx, 0x7EADBEEF00000000
        or      rax, rcx
        movabs  rcx, 0x0BADC0DE0BADC0DE
        mov     rdx, rcx
        mov     rsi, rcx
        mov     rdi, rcx
        mov     r8, rcx
        mov     r9, rcx
        mov     r10, rcx
        mov     r11, rcx
        pcmpeqb xmm0, xmm0
        pcmpeqb xmm1, xmm1
        pcmpeqb xmm2, xmm2
        pcmpeqb xmm3, xmm3
        pcmpeqb xmm4, xmm4
        pcmpeqb xmm5, xmm5
        pcmpeqb xmm6, xmm6
        pcmpeqb xmm7, xmm7
        pcmpeqb xmm8, xmm8
        pcmpeqb xmm9, xmm9
        pcmpeqb xmm10, xmm10
        pcmpeqb xmm11, xmm11
        pcmpeqb xmm12, xmm12
        pcmpeqb xmm13, xmm13
        pcmpeqb xmm14, xmm14
        pcmpeqb xmm15, xmm15
2:      ret
        .size t_keep_stub, .-t_keep_stub

        .section .note.GNU-stack,"",@progbits
