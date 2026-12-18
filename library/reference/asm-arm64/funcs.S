// funcs.S - AArch64 (GNU as, Linux, AAPCS64) implementation of asmlib.h

	.text

// size_t al_strlen(const char *s)
	.global al_strlen
	.type al_strlen, %function
	.p2align 2
al_strlen:
	mov	x1, x0
1:	ldrb	w2, [x1], #1
	cbnz	w2, 1b
	sub	x0, x1, x0
	sub	x0, x0, #1
	ret
	.size al_strlen, . - al_strlen

// int al_parse_i64(const char *s, int64_t *out, const char **endp)
	.global al_parse_i64
	.type al_parse_i64, %function
	.p2align 2
al_parse_i64:
	mov	x3, x0			// p
	mov	x4, #0			// negative?
	ldrb	w5, [x3]
	cmp	w5, #'-'
	b.ne	1f
	mov	x4, #1
	add	x3, x3, #1
	b	2f
1:	cmp	w5, #'+'
	b.ne	2f
	add	x3, x3, #1
2:	mov	x6, #0			// magnitude
	mov	w7, #0			// overflowed?
	mov	x8, x3			// first digit position
	mov	x10, #10
3:	ldrb	w5, [x3]
	sub	w5, w5, #'0'
	cmp	w5, #9
	b.hi	4f
	add	x3, x3, #1
	cbnz	w7, 3b
	umulh	x9, x6, x10
	cbnz	x9, 5f
	mul	x6, x6, x10
	adds	x6, x6, x5
	b.cs	5f
	b	3b
5:	mov	w7, #1
	b	3b
4:	cmp	x3, x8
	b.eq	6f
	mov	x9, #0x7fffffffffffffff
	add	x9, x9, x4		// limit: 2^63-1, or 2^63 if negative
	cbnz	w7, 7f
	cmp	x6, x9
	b.hi	7f
	cbz	x4, 8f
	neg	x6, x6
8:	str	x6, [x1]
	mov	w0, #0
	b	9f
7:	str	x9, [x1]		// INT64_MAX or INT64_MIN
	mov	w0, #-2
	b	9f
6:	str	xzr, [x1]
	mov	x3, x0
	mov	w0, #-1
9:	cbz	x2, 10f
	str	x3, [x2]
10:	ret
	.size al_parse_i64, . - al_parse_i64

// size_t al_fmt_i64(int64_t v, char *buf)
	.global al_fmt_i64
	.type al_fmt_i64, %function
	.p2align 2
al_fmt_i64:
	sub	sp, sp, #32
	mov	x2, x1
	mov	x3, x0
	cmp	x0, #0
	b.ge	1f
	mov	w4, #'-'
	strb	w4, [x2], #1
	neg	x3, x0
1:	add	x5, sp, #32
	mov	x6, #10
2:	udiv	x7, x3, x6
	msub	x8, x7, x6, x3
	add	w8, w8, #'0'
	strb	w8, [x5, #-1]!
	mov	x3, x7
	cbnz	x3, 2b
	add	x9, sp, #32
3:	ldrb	w8, [x5], #1
	strb	w8, [x2], #1
	cmp	x5, x9
	b.ne	3b
	strb	wzr, [x2]
	sub	x0, x2, x1
	add	sp, sp, #32
	ret
	.size al_fmt_i64, . - al_fmt_i64

// size_t al_b64_encode(const void *src, size_t n, char *dst)
	.global al_b64_encode
	.type al_b64_encode, %function
	.p2align 2
al_b64_encode:
	adrp	x9, b64_enc
	add	x9, x9, :lo12:b64_enc
	mov	x3, x2
1:	cmp	x1, #3
	b.lo	2f
	ldrb	w4, [x0]
	ldrb	w5, [x0, #1]
	ldrb	w6, [x0, #2]
	add	x0, x0, #3
	sub	x1, x1, #3
	lsl	w7, w4, #16
	orr	w7, w7, w5, lsl #8
	orr	w7, w7, w6
	ubfx	w8, w7, #18, #6
	ldrb	w8, [x9, x8]
	strb	w8, [x3]
	ubfx	w8, w7, #12, #6
	ldrb	w8, [x9, x8]
	strb	w8, [x3, #1]
	ubfx	w8, w7, #6, #6
	ldrb	w8, [x9, x8]
	strb	w8, [x3, #2]
	and	w8, w7, #63
	ldrb	w8, [x9, x8]
	strb	w8, [x3, #3]
	add	x3, x3, #4
	b	1b
2:	cbz	x1, 3f
	mov	w10, #'='
	ldrb	w4, [x0]
	lsl	w7, w4, #16
	cmp	x1, #2
	b.ne	4f
	ldrb	w5, [x0, #1]
	orr	w7, w7, w5, lsl #8
4:	ubfx	w8, w7, #18, #6
	ldrb	w8, [x9, x8]
	strb	w8, [x3]
	ubfx	w8, w7, #12, #6
	ldrb	w8, [x9, x8]
	strb	w8, [x3, #1]
	cmp	x1, #2
	b.ne	5f
	ubfx	w8, w7, #6, #6
	ldrb	w8, [x9, x8]
	strb	w8, [x3, #2]
	b	6f
5:	strb	w10, [x3, #2]
6:	strb	w10, [x3, #3]
	add	x3, x3, #4
3:	strb	wzr, [x3]
	sub	x0, x3, x2
	ret
	.size al_b64_encode, . - al_b64_encode

// int64_t al_b64_decode(const char *src, size_t n, void *dst)
	.global al_b64_decode
	.type al_b64_decode, %function
	.p2align 2
al_b64_decode:
	tst	x1, #3
	b.ne	.Lbad
	mov	x3, x2
	cbz	x1, .Ldone
	adrp	x9, b64_dec
	add	x9, x9, :lo12:b64_dec
	add	x11, x0, x1
	sub	x11, x11, #4		// start of the last group
1:	cmp	x0, x11
	b.eq	2f
	ldrb	w4, [x0]
	ldrb	w5, [x0, #1]
	ldrb	w6, [x0, #2]
	ldrb	w7, [x0, #3]
	add	x0, x0, #4
	ldrb	w4, [x9, x4]
	ldrb	w5, [x9, x5]
	ldrb	w6, [x9, x6]
	ldrb	w7, [x9, x7]
	orr	w12, w4, w5
	orr	w12, w12, w6
	orr	w12, w12, w7
	tst	w12, #0xc0
	b.ne	.Lbad
	lsl	w12, w4, #18
	orr	w12, w12, w5, lsl #12
	orr	w12, w12, w6, lsl #6
	orr	w12, w12, w7
	lsr	w13, w12, #16
	strb	w13, [x3]
	lsr	w13, w12, #8
	strb	w13, [x3, #1]
	strb	w12, [x3, #2]
	add	x3, x3, #3
	b	1b
2:	ldrb	w4, [x0]
	ldrb	w5, [x0, #1]
	ldrb	w6, [x0, #2]
	ldrb	w7, [x0, #3]
	ldrb	w4, [x9, x4]
	ldrb	w5, [x9, x5]
	orr	w12, w4, w5
	tst	w12, #0xc0
	b.ne	.Lbad
	lsl	w12, w4, #18
	orr	w12, w12, w5, lsl #12
	cmp	w7, #'='
	b.ne	4f
	cmp	w6, #'='
	b.ne	3f
	tst	w5, #15			// "xx==": 1 byte, 4 unused bits must be 0
	b.ne	.Lbad
	lsr	w13, w12, #16
	strb	w13, [x3], #1
	b	.Ldone
3:	ldrb	w6, [x9, x6]		// "xxx=": 2 bytes, 2 unused bits must be 0
	tst	w6, #0xc0
	b.ne	.Lbad
	tst	w6, #3
	b.ne	.Lbad
	orr	w12, w12, w6, lsl #6
	lsr	w13, w12, #16
	strb	w13, [x3]
	lsr	w13, w12, #8
	strb	w13, [x3, #1]
	add	x3, x3, #2
	b	.Ldone
4:	ldrb	w6, [x9, x6]
	ldrb	w7, [x9, x7]
	orr	w13, w6, w7
	tst	w13, #0xc0
	b.ne	.Lbad
	orr	w12, w12, w6, lsl #6
	orr	w12, w12, w7
	lsr	w13, w12, #16
	strb	w13, [x3]
	lsr	w13, w12, #8
	strb	w13, [x3, #1]
	strb	w12, [x3, #2]
	add	x3, x3, #3
.Ldone:	sub	x0, x3, x2
	ret
.Lbad:	mov	x0, #-1
	ret
	.size al_b64_decode, . - al_b64_decode

// uint32_t al_crc32(uint32_t crc, const void *buf, size_t n)   (bitwise, reflected 0xEDB88320)
	.global al_crc32
	.type al_crc32, %function
	.p2align 2
al_crc32:
	mvn	w0, w0
	mov	w3, #0x8320
	movk	w3, #0xedb8, lsl #16
	cbz	x2, 9f
1:	ldrb	w4, [x1], #1
	eor	w0, w0, w4
	mov	w5, #8
2:	and	w6, w0, #1
	lsr	w0, w0, #1
	neg	w6, w6
	and	w6, w6, w3
	eor	w0, w0, w6
	subs	w5, w5, #1
	b.ne	2b
	subs	x2, x2, #1
	b.ne	1b
9:	mvn	w0, w0
	ret
	.size al_crc32, . - al_crc32

// void al_sort_i64(int64_t *a, size_t n)   (heapsort: O(n log n), O(1) stack)
	.global al_sort_i64
	.type al_sort_i64, %function
	.p2align 2
al_sort_i64:
	cmp	x1, #2
	b.lo	9f
	stp	x29, x30, [sp, #-16]!
	mov	x29, sp
	lsr	x2, x1, #1
1:	cbz	x2, 2f
	sub	x2, x2, #1
	mov	x3, x2
	mov	x4, x1
	bl	.Lsift
	b	1b
2:	mov	x4, x1
3:	sub	x4, x4, #1
	cbz	x4, 4f
	ldr	x7, [x0]
	ldr	x8, [x0, x4, lsl #3]
	str	x8, [x0]
	str	x7, [x0, x4, lsl #3]
	mov	x3, #0
	bl	.Lsift
	b	3b
4:	ldp	x29, x30, [sp], #16
9:	ret
// sift a[x3] down in the heap a[0..x4-1]; uses x3, x5-x9
.Lsift:
	ldr	x9, [x0, x3, lsl #3]
1:	lsl	x5, x3, #1
	add	x5, x5, #1
	cmp	x5, x4
	b.hs	3f
	add	x6, x5, #1
	cmp	x6, x4
	b.hs	2f
	ldr	x7, [x0, x5, lsl #3]
	ldr	x8, [x0, x6, lsl #3]
	cmp	x8, x7
	csel	x5, x6, x5, gt
2:	ldr	x7, [x0, x5, lsl #3]
	cmp	x7, x9
	b.le	3f
	str	x7, [x0, x3, lsl #3]
	mov	x3, x5
	b	1b
3:	str	x9, [x0, x3, lsl #3]
	ret
	.size al_sort_i64, . - al_sort_i64

// uint64_t al_mulmod_u64(uint64_t a, uint64_t b, uint64_t m)
	.global al_mulmod_u64
	.type al_mulmod_u64, %function
	.p2align 2
al_mulmod_u64:
	cbz	x2, 3f
	mul	x3, x0, x1		// low half
	umulh	x4, x0, x1		// high half
	udiv	x5, x4, x2
	msub	x4, x5, x2, x4		// r = hi mod m
	mov	x6, #64
1:	adds	x4, x4, x4		// r = 2r + next bit of low half (carry = bit 64)
	cset	x7, cs
	lsr	x8, x3, #63
	orr	x4, x4, x8
	lsl	x3, x3, #1
	cmp	x4, x2
	cset	x8, hs
	orr	x7, x7, x8
	cbz	x7, 2f
	sub	x4, x4, x2
2:	subs	x6, x6, #1
	b.ne	1b
	mov	x0, x4
	ret
3:	mov	x0, #0
	ret
	.size al_mulmod_u64, . - al_mulmod_u64

// int64_t al_fold(const int64_t *a, size_t n, int64_t init, al_fold_fn fn, void *ctx)
	.global al_fold
	.type al_fold, %function
	.p2align 2
al_fold:
	stp	x29, x30, [sp, #-64]!
	mov	x29, sp
	stp	x19, x20, [sp, #16]
	stp	x21, x22, [sp, #32]
	str	x23, [sp, #48]
	mov	x19, x0
	mov	x20, x1
	mov	x21, x2
	mov	x22, x3
	mov	x23, x4
1:	cbz	x20, 2f
	mov	x0, x21
	ldr	x1, [x19], #8
	mov	x2, x23
	blr	x22
	mov	x21, x0
	sub	x20, x20, #1
	b	1b
2:	mov	x0, x21
	ldp	x19, x20, [sp, #16]
	ldp	x21, x22, [sp, #32]
	ldr	x23, [sp, #48]
	ldp	x29, x30, [sp], #64
	ret
	.size al_fold, . - al_fold

	.section .rodata
b64_enc:
	.ascii "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
b64_dec:
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x3e, 0xff, 0xff, 0xff, 0x3f
	.byte 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3a, 0x3b, 0x3c, 0x3d, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e
	.byte 0x0f, 0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e, 0x1f, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28
	.byte 0x29, 0x2a, 0x2b, 0x2c, 0x2d, 0x2e, 0x2f, 0x30, 0x31, 0x32, 0x33, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff
	.byte 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff

	.section .note.GNU-stack,"",%progbits
