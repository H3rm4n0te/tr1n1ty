/* rt.h - tiny freestanding runtime for x86-64 test programs (there is no x86-64 libc here).
 * rt.c provides _start (calls test_main(argc, argv) and exits with its return value),
 * raw Linux syscalls, a few string helpers and printing. */
#ifndef RT_H
#define RT_H
#include <stddef.h>
#include <stdint.h>

int test_main(int argc, char **argv);          /* you write this */

void rt_exit(int code) __attribute__((noreturn));
long rt_write(int fd, const void *buf, size_t n);
size_t rt_strlen(const char *s);
int rt_streq(const char *a, const char *b);
void rt_puts(const char *s);                   /* to stdout, no newline added */
void rt_putu(uint64_t v);                      /* decimal */
void rt_putx(uint64_t v);                      /* 0x... hex */
void rt_putbytes(const void *p, size_t n);     /* hex bytes separated by spaces */

/* Returns a pointer to n bytes (n <= 60000) of zeroed read/write memory.
 * at_end != 0: the bytes END exactly at an unmapped (PROT_NONE) page.
 * at_end == 0: the bytes START exactly after an unmapped page.
 * Use it to catch out-of-bounds reads/writes (they crash with SIGSEGV).
 * There is one such region per at_end value: the next call with the same at_end reuses it
 * (and so invalidates the previous pointer of that kind). */
uint8_t *rt_guarded(size_t n, int at_end);

/* xorshift64* pseudo random numbers */
uint64_t rt_rand(uint64_t *state);

/* the compiler may emit calls to these */
void *memcpy(void *d, const void *s, size_t n);
void *memset(void *d, int c, size_t n);
void *memmove(void *d, const void *s, size_t n);
int memcmp(const void *a, const void *b, size_t n);

/* minimal test helpers */
extern int rt_failures;
#define CHECK(cond, what) do { if (!(cond)) { rt_failures++; rt_puts("  FAIL: "); rt_puts(what); \
    rt_puts(" (" __FILE__ ":"); rt_putu(__LINE__); rt_puts(")\n"); } } while (0)
#endif
