// chk.S - ABI-checking trampoline and a hostile callback for the hidden tests.
//
// uint64_t chk_call(void *fn, const uint64_t args[8])
//   Loads canaries into x19-x29 and d8-d15, calls fn(args[0..7]), then compares the
//   registers and sp with their values before the call. Differences are OR-ed into
//   the global bit mask chk_fail: bit 0-9 = x19-x28, bit 10 = x29, bit 11-18 = d8-d15,
//   bit 19 = sp. Returns fn's x0.
//
// int64_t chk_cb_clobber(int64_t acc, int64_t x, void *ctx)
//   Returns acc * 31 + x; increments *(int64_t *)ctx if ctx != NULL; sets bit 0 of
//   chk_cb_misaligned if sp is not 16-byte aligned on entry. Destroys every register
//   a callee may destroy: x1-x18, the NZCV flags and all of v0-v31.

	.text
	.global chk_call
	.type chk_call, %function
	.p2align 2
chk_call:
	stp	x29, x30, [sp, #-176]!
	mov	x29, sp
	stp	x19, x20, [sp, #16]
	stp	x21, x22, [sp, #32]
	stp	x23, x24, [sp, #48]
	stp	x25, x26, [sp, #64]
	stp	x27, x28, [sp, #80]
	stp	d8, d9, [sp, #96]
	stp	d10, d11, [sp, #112]
	stp	d12, d13, [sp, #128]
	stp	d14, d15, [sp, #144]
	adrp	x9, chk_saved_sp
	add	x9, x9, :lo12:chk_saved_sp
	mov	x10, sp
	str	x10, [x9]
	mov	x16, x0
	mov	x17, x1
	adrp	x9, chk_canary
	add	x9, x9, :lo12:chk_canary
	ldp	x19, x20, [x9]
	ldp	x21, x22, [x9, #16]
	ldp	x23, x24, [x9, #32]
	ldp	x25, x26, [x9, #48]
	ldp	x27, x28, [x9, #64]
	ldr	x29, [x9, #80]
	ldp	d8, d9, [x9, #88]
	ldp	d10, d11, [x9, #104]
	ldp	d12, d13, [x9, #120]
	ldp	d14, d15, [x9, #136]
	ldp	x0, x1, [x17]
	ldp	x2, x3, [x17, #16]
	ldp	x4, x5, [x17, #32]
	ldp	x6, x7, [x17, #48]
	movi	v16.16b, #0xa5		// junk in some scratch registers
	mov	x9, #0x5a5a
	blr	x16
	// x0 = result; check registers using x9-x17
	adrp	x9, chk_canary
	add	x9, x9, :lo12:chk_canary
	mov	x17, #0
	.macro CHKX reg, off, bit
	ldr	x10, [x9, #\off]
	cmp	\reg, x10
	cset	x11, ne
	orr	x17, x17, x11, lsl #\bit
	.endm
	.macro CHKD reg, off, bit
	ldr	x10, [x9, #\off]
	fmov	x12, \reg
	cmp	x12, x10
	cset	x11, ne
	orr	x17, x17, x11, lsl #\bit
	.endm
	CHKX	x19, 0, 0
	CHKX	x20, 8, 1
	CHKX	x21, 16, 2
	CHKX	x22, 24, 3
	CHKX	x23, 32, 4
	CHKX	x24, 40, 5
	CHKX	x25, 48, 6
	CHKX	x26, 56, 7
	CHKX	x27, 64, 8
	CHKX	x28, 72, 9
	CHKX	x29, 80, 10
	CHKD	d8, 88, 11
	CHKD	d9, 96, 12
	CHKD	d10, 104, 13
	CHKD	d11, 112, 14
	CHKD	d12, 120, 15
	CHKD	d13, 128, 16
	CHKD	d14, 136, 17
	CHKD	d15, 144, 18
	adrp	x9, chk_saved_sp
	add	x9, x9, :lo12:chk_saved_sp
	ldr	x10, [x9]
	mov	x12, sp
	cmp	x12, x10
	cset	x11, ne
	orr	x17, x17, x11, lsl #19
	mov	sp, x10			// recover our frame even if sp was damaged
	adrp	x9, chk_fail
	add	x9, x9, :lo12:chk_fail
	ldr	x10, [x9]
	orr	x10, x10, x17
	str	x10, [x9]
	ldp	x19, x20, [sp, #16]
	ldp	x21, x22, [sp, #32]
	ldp	x23, x24, [sp, #48]
	ldp	x25, x26, [sp, #64]
	ldp	x27, x28, [sp, #80]
	ldp	d8, d9, [sp, #96]
	ldp	d10, d11, [sp, #112]
	ldp	d12, d13, [sp, #128]
	ldp	d14, d15, [sp, #144]
	ldp	x29, x30, [sp], #176
	ret
	.size chk_call, . - chk_call

	.global chk_cb_clobber
	.type chk_cb_clobber, %function
	.p2align 2
chk_cb_clobber:
	mov	x9, sp
	tst	x9, #15
	b.eq	1f
	adrp	x9, chk_cb_misaligned
	add	x9, x9, :lo12:chk_cb_misaligned
	mov	x10, #1
	str	x10, [x9]
1:	mov	x10, #31
	madd	x0, x0, x10, x1
	cbz	x2, 2f
	ldr	x10, [x2]
	add	x10, x10, #1
	str	x10, [x2]
2:	mov	x1, #0x1111
	mov	x2, #0x2222
	mov	x3, #0x3333
	mov	x4, #0x4444
	mov	x5, #0x5555
	mov	x6, #0x6666
	mov	x7, #0x7777
	mov	x8, #0x8888
	mov	x9, #0x9999
	mov	x10, #0xaaaa
	mov	x11, #0xbbbb
	mov	x12, #0xcccc
	mov	x13, #0xdddd
	mov	x14, #0xeeee
	mov	x15, #0xffff
	mov	x16, #0x1616
	mov	x17, #0x1717
	mov	x18, #0x1818
	movi	v0.16b, #0xde
	movi	v1.16b, #0xad
	movi	v2.16b, #0xbe
	movi	v3.16b, #0xef
	movi	v4.16b, #0xde
	movi	v5.16b, #0xad
	movi	v6.16b, #0xbe
	movi	v7.16b, #0xef
	movi	v16.16b, #0x16
	movi	v17.16b, #0x17
	movi	v18.16b, #0x18
	movi	v19.16b, #0x19
	movi	v20.16b, #0x20
	movi	v21.16b, #0x21
	movi	v22.16b, #0x22
	movi	v23.16b, #0x23
	movi	v24.16b, #0x24
	movi	v25.16b, #0x25
	movi	v26.16b, #0x26
	movi	v27.16b, #0x27
	movi	v28.16b, #0x28
	movi	v29.16b, #0x29
	movi	v30.16b, #0x30
	movi	v31.16b, #0x31
	mov	v8.d[1], x8		// the upper halves of v8-v15 are not preserved either
	mov	v9.d[1], x9
	mov	v10.d[1], x10
	mov	v11.d[1], x11
	mov	v12.d[1], x12
	mov	v13.d[1], x13
	mov	v14.d[1], x14
	mov	v15.d[1], x15
	cmn	x1, #1			// flags
	ret
	.size chk_cb_clobber, . - chk_cb_clobber

	.data
	.p2align 3
	.global chk_fail
chk_fail:	.quad 0
	.global chk_cb_misaligned
chk_cb_misaligned:	.quad 0
chk_saved_sp:	.quad 0
	.section .rodata
	.p2align 3
chk_canary:
	.quad 0x1919191919191901, 0x2020202020202002, 0x2121212121212103, 0x2222222222222204
	.quad 0x2323232323232305, 0x2424242424242406, 0x2525252525252507, 0x2626262626262608
	.quad 0x2727272727272709, 0x282828282828280a, 0x292929292929290b
	.quad 0x0808080808080811, 0x0909090909090912, 0x1010101010101013, 0x1111111111111114
	.quad 0x1212121212121215, 0x1313131313131316, 0x1414141414141417, 0x1515151515151518
	.section .note.GNU-stack,"",%progbits
