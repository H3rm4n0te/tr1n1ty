/* test_visible.c - a few basic checks (the examples from asmlib.h). `make test` runs it.
 * The hidden tests are much more thorough (see TASK.md). */
#include "rt.h"
#include "asmlib.h"

static int keep_odd(uint32_t x, void *ctx) { (void)ctx; return (int)(x & 1); }

int test_main(int argc, char **argv) {
    (void)argc; (void)argv;
    size_t off = 12345;

    /* utf8_count */
    CHECK(utf8_count((const uint8_t *)"hello", 5, &off) == 5, "utf8 ascii");
    CHECK(utf8_count((const uint8_t *)"\xF0\x9F\x98\x80x", 5, &off) == 2, "utf8 4-byte + ascii");
    CHECK(off == 12345, "utf8 err_off untouched on success");
    CHECK(utf8_count((const uint8_t *)"a\xC3", 2, &off) == SIZE_MAX && off == 1, "utf8 truncated");
    CHECK(utf8_count((const uint8_t *)"ab\xE2\x82\x28", 5, &off) == SIZE_MAX && off == 2, "utf8 bad continuation");
    CHECK(utf8_count((const uint8_t *)"\xED\xA0\x80", 3, &off) == SIZE_MAX && off == 0, "utf8 surrogate");

    /* hash64 */
    CHECK(hash64("", 0, 0) == 0xefd01f60ba992926ULL, "hash64 empty");
    CHECK(hash64("hello", 5, 42) == 0x571fe7b17f6e36e5ULL, "hash64 hello seed 42");

    /* LEB128 */
    uint8_t buf[16];
    CHECK(uleb_encode(0, buf) == 1 && buf[0] == 0, "uleb 0");
    CHECK(uleb_encode(624485, buf) == 3 && memcmp(buf, "\xE5\x8E\x26", 3) == 0, "uleb 624485");
    uint64_t v = 7; size_t used = 7;
    CHECK(uleb_decode((const uint8_t *)"\xE5\x8E\x26\xFF", 4, &v, &used) == ULEB_OK && v == 624485 && used == 3,
          "uleb decode 624485");
    CHECK(uleb_decode((const uint8_t *)"\x80\x80", 2, &v, &used) == ULEB_TRUNCATED, "uleb truncated");
    CHECK(uleb_decode((const uint8_t *)"\x80\x00", 2, &v, &used) == ULEB_NONCANONICAL, "uleb noncanonical");

    /* mem_move */
    char m[16] = "abcdefghij";
    CHECK(mem_move(m + 2, m, 5) == m + 2 && memcmp(m, "ababcdehij", 10) == 0, "mem_move forward overlap");
    CHECK(mem_move(m, m + 3, 4) == m && memcmp(m, "bcdecdehij", 10) == 0, "mem_move backward overlap");

    /* find_byte */
    const char *s = "the quick brown fox jumps over the lazy dog";
    CHECK(find_byte(s, 43, 'q') == 4, "find_byte q");
    CHECK(find_byte(s, 43, 'z') == 37, "find_byte z");
    CHECK(find_byte(s, 43, '!') == 43, "find_byte missing");
    CHECK(find_byte(s, 43, 0x100 + 'x') == 18, "find_byte uses low 8 bits of c");

    /* muldiv_u64 */
    uint64_t r = 0;
    CHECK(muldiv_u64(6, 7, 4, &r) == 10 && r == 2, "muldiv 6*7/4");
    CHECK(muldiv_u64(1ULL << 63, 4, 2, &r) == UINT64_MAX && r == UINT64_MAX, "muldiv overflow");
    CHECK(muldiv_u64(UINT64_MAX, UINT64_MAX, UINT64_MAX, &r) == UINT64_MAX && r == 0, "muldiv max/max");

    /* filter_u32 */
    uint32_t a[6] = {1, 2, 3, 4, 5, 7};
    CHECK(filter_u32(a, 6, keep_odd, 0) == 4 && a[0] == 1 && a[1] == 3 && a[2] == 5 && a[3] == 7, "filter odd");

    if (rt_failures) { rt_puts("visible tests: "); rt_putu((uint64_t)rt_failures); rt_puts(" FAILED\n"); return 1; }
    rt_puts("visible tests: all passed\n");
    return 0;
}
