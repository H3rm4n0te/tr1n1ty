/* Weak fallbacks so the hidden tests still link when funcs.S lacks some functions.
 * A real definition in funcs.o always wins; a missing function aborts the test that calls it. */
#include <stdlib.h>
#include "asmlib.h"
#define W __attribute__((weak))
W size_t al_strlen(const char *s) { (void)s; abort(); }
W int al_parse_i64(const char *s, int64_t *o, const char **e) { (void)s; (void)o; (void)e; abort(); }
W size_t al_fmt_i64(int64_t v, char *b) { (void)v; (void)b; abort(); }
W size_t al_b64_encode(const void *s, size_t n, char *d) { (void)s; (void)n; (void)d; abort(); }
W int64_t al_b64_decode(const char *s, size_t n, void *d) { (void)s; (void)n; (void)d; abort(); }
W uint32_t al_crc32(uint32_t c, const void *b, size_t n) { (void)c; (void)b; (void)n; abort(); }
W void al_sort_i64(int64_t *a, size_t n) { (void)a; (void)n; abort(); }
W uint64_t al_mulmod_u64(uint64_t a, uint64_t b, uint64_t m) { (void)a; (void)b; (void)m; abort(); }
W int64_t al_fold(const int64_t *a, size_t n, int64_t i, al_fold_fn f, void *c) { (void)a; (void)n; (void)i; (void)f; (void)c; abort(); }
