// funcs.S - hand-written AArch64 assembly (GNU as syntax, Linux, AAPCS64) for asmlib.h.
// Every function below is a stub that returns 0. Replace each body with a real implementation.
// Specification: TASK.md.

	.text

	.global al_strlen
	.type al_strlen, %function
	.p2align 2
al_strlen:			// size_t al_strlen(const char *s)
	mov	x0, #0
	ret
	.size al_strlen, . - al_strlen

	.global al_parse_i64
	.type al_parse_i64, %function
	.p2align 2
al_parse_i64:			// int al_parse_i64(const char *s, int64_t *out, const char **endp)
	mov	w0, #0
	ret
	.size al_parse_i64, . - al_parse_i64

	.global al_fmt_i64
	.type al_fmt_i64, %function
	.p2align 2
al_fmt_i64:			// size_t al_fmt_i64(int64_t v, char *buf)
	mov	x0, #0
	ret
	.size al_fmt_i64, . - al_fmt_i64

	.global al_b64_encode
	.type al_b64_encode, %function
	.p2align 2
al_b64_encode:			// size_t al_b64_encode(const void *src, size_t n, char *dst)
	mov	x0, #0
	ret
	.size al_b64_encode, . - al_b64_encode

	.global al_b64_decode
	.type al_b64_decode, %function
	.p2align 2
al_b64_decode:			// int64_t al_b64_decode(const char *src, size_t n, void *dst)
	mov	x0, #0
	ret
	.size al_b64_decode, . - al_b64_decode

	.global al_crc32
	.type al_crc32, %function
	.p2align 2
al_crc32:			// uint32_t al_crc32(uint32_t crc, const void *buf, size_t n)
	mov	w0, #0
	ret
	.size al_crc32, . - al_crc32

	.global al_sort_i64
	.type al_sort_i64, %function
	.p2align 2
al_sort_i64:			// void al_sort_i64(int64_t *a, size_t n)
	ret
	.size al_sort_i64, . - al_sort_i64

	.global al_mulmod_u64
	.type al_mulmod_u64, %function
	.p2align 2
al_mulmod_u64:			// uint64_t al_mulmod_u64(uint64_t a, uint64_t b, uint64_t m)
	mov	x0, #0
	ret
	.size al_mulmod_u64, . - al_mulmod_u64

	.global al_fold
	.type al_fold, %function
	.p2align 2
al_fold:			// int64_t al_fold(const int64_t *a, size_t n, int64_t init, al_fold_fn fn, void *ctx)
	mov	x0, #0
	ret
	.size al_fold, . - al_fold

	// Mark the stack as non-executable (keep this line at the end of the file).
	.section .note.GNU-stack,"",%progbits
