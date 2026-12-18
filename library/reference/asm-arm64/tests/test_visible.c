/* Visible tests: a few basic cases per function. The hidden tests are much more thorough
 * (edge cases, random differential tests, register-preservation checks; see TASK.md). */
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include "asmlib.h"

static int failures = 0;
#define CHECK(cond, ...) do { if (!(cond)) { failures++; printf("FAIL %s:%d: ", __FILE__, __LINE__); \
    printf(__VA_ARGS__); printf("\n"); } } while (0)

static int64_t add_cb(int64_t acc, int64_t x, void *ctx) { (*(int *)ctx)++; return acc + x; }

int main(void) {
    /* al_strlen */
    CHECK(al_strlen("") == 0, "al_strlen(\"\")");
    CHECK(al_strlen("hello") == 5, "al_strlen(\"hello\")");

    /* al_parse_i64 */
    int64_t v = 99;
    const char *end = NULL;
    const char *s = "-123abc";
    CHECK(al_parse_i64(s, &v, &end) == AL_OK && v == -123 && end == s + 4, "parse \"-123abc\": v=%" PRId64, v);
    s = "9223372036854775808";
    CHECK(al_parse_i64(s, &v, &end) == AL_ERANGE && v == INT64_MAX && end == s + 19, "parse 2^63: v=%" PRId64, v);
    s = "abc";
    CHECK(al_parse_i64(s, &v, &end) == AL_EINVAL && v == 0 && end == s, "parse \"abc\"");
    CHECK(al_parse_i64("+7", &v, NULL) == AL_OK && v == 7, "parse \"+7\" with endp == NULL");

    /* al_fmt_i64 */
    char buf[32];
    CHECK(al_fmt_i64(0, buf) == 1 && strcmp(buf, "0") == 0, "fmt 0 -> \"%s\"", buf);
    CHECK(al_fmt_i64(-4567, buf) == 5 && strcmp(buf, "-4567") == 0, "fmt -4567 -> \"%s\"", buf);

    /* al_b64_encode / al_b64_decode */
    char enc[32];
    CHECK(al_b64_encode("foob", 4, enc) == 8 && strcmp(enc, "Zm9vYg==") == 0, "encode \"foob\" -> \"%s\"", enc);
    unsigned char dec[32];
    CHECK(al_b64_decode("Zm9vYmE=", 8, dec) == 5 && memcmp(dec, "fooba", 5) == 0, "decode \"Zm9vYmE=\"");
    CHECK(al_b64_decode("Zm9", 3, dec) == AL_EINVAL, "decode \"Zm9\" (length not a multiple of 4)");

    /* al_crc32 */
    CHECK(al_crc32(0, "123456789", 9) == 0xCBF43926u, "crc32(\"123456789\") = 0x%08X", al_crc32(0, "123456789", 9));
    CHECK(al_crc32(al_crc32(0, "1234", 4), "56789", 5) == 0xCBF43926u, "crc32 chaining");

    /* al_sort_i64 */
    int64_t a[] = {5, -3, 9, INT64_MIN, 0, 9, INT64_MAX, -3};
    int64_t sorted[] = {INT64_MIN, -3, -3, 0, 5, 9, 9, INT64_MAX};
    al_sort_i64(a, 8);
    CHECK(memcmp(a, sorted, sizeof a) == 0, "sort 8 elements");

    /* al_mulmod_u64 */
    CHECK(al_mulmod_u64(7, 8, 5) == 1, "mulmod(7, 8, 5)");
    CHECK(al_mulmod_u64(UINT64_MAX, UINT64_MAX, 1000000007) == 114944269ull, "mulmod(2^64-1, 2^64-1, 1e9+7) = %" PRIu64,
          al_mulmod_u64(UINT64_MAX, UINT64_MAX, 1000000007));
    CHECK(al_mulmod_u64(5, 5, 0) == 0, "mulmod(5, 5, 0)");

    /* al_fold */
    int64_t xs[] = {1, 2, 3, 4};
    int calls = 0;
    CHECK(al_fold(xs, 4, 100, add_cb, &calls) == 110 && calls == 4, "fold sum");

    if (failures) {
        printf("%d visible check(s) failed\n", failures);
        return 1;
    }
    printf("all visible tests passed\n");
    return 0;
}
