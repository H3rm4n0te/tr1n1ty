/* rt.c - see rt.h. Built freestanding: clang --target=x86_64-linux-gnu -ffreestanding -nostdlib -static */
#include "rt.h"

int rt_failures;

__asm__(".text\n"
        ".globl _start\n"
        "_start:\n"
        "  xor %ebp, %ebp\n"
        "  mov (%rsp), %rdi\n"          /* argc */
        "  lea 8(%rsp), %rsi\n"         /* argv */
        "  and $-16, %rsp\n"            /* 16-byte aligned before the call */
        "  call test_main\n"
        "  mov %eax, %edi\n"
        "  mov $60, %eax\n"             /* exit */
        "  syscall\n"
        "  hlt\n");

static long sys6(long nr, long a, long b, long c, long d, long e, long f) {
    long r;
    register long r10 __asm__("r10") = d;
    register long r8 __asm__("r8") = e;
    register long r9 __asm__("r9") = f;
    __asm__ volatile("syscall" : "=a"(r) : "a"(nr), "D"(a), "S"(b), "d"(c), "r"(r10), "r"(r8), "r"(r9)
                     : "rcx", "r11", "memory");
    return r;
}

void rt_exit(int code) {
    sys6(60, code, 0, 0, 0, 0, 0);
    for (;;) {}
}

long rt_write(int fd, const void *buf, size_t n) { return sys6(1, fd, (long)buf, (long)n, 0, 0, 0); }

size_t rt_strlen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }

int rt_streq(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return *a == *b;
}

void rt_puts(const char *s) { rt_write(1, s, rt_strlen(s)); }

void rt_putu(uint64_t v) {
    char b[24]; int i = 23; b[i] = 0;
    do { b[--i] = (char)('0' + v % 10); v /= 10; } while (v);
    rt_puts(b + i);
}

void rt_putx(uint64_t v) {
    char b[20]; int i = 19; b[i] = 0;
    do { b[--i] = "0123456789abcdef"[v & 15]; v >>= 4; } while (v);
    b[--i] = 'x'; b[--i] = '0';
    rt_puts(b + i);
}

void rt_putbytes(const void *p, size_t n) {
    const uint8_t *s = p;
    for (size_t i = 0; i < n; i++) {
        char t[4] = {"0123456789abcdef"[s[i] >> 4], "0123456789abcdef"[s[i] & 15], i + 1 < n ? ' ' : 0, 0};
        rt_puts(t);
    }
}

#define GUARD 65536UL   /* generous: works whatever the host page size is */

uint8_t *rt_guarded(size_t n, int at_end) {
    static long region[2];   /* one [guard][data][guard] mapping per kind, reused by every call */
    if (n > 60000) { rt_puts("rt_guarded: too big\n"); rt_exit(3); }
    int k = at_end ? 1 : 0;
    if (!region[k]) {
        long base = sys6(9, 0, 3 * GUARD, 3 /*RW*/, 0x22 /*PRIVATE|ANON*/, -1, 0);
        if (base < 0 && base > -4096) { rt_puts("rt_guarded: mmap failed\n"); rt_exit(3); }
        sys6(10, base, GUARD, 0 /*PROT_NONE*/, 0, 0, 0);
        sys6(10, base + 2 * GUARD, GUARD, 0, 0, 0, 0);
        region[k] = base;
    }
    uint8_t *data = (uint8_t *)(region[k] + GUARD);
    uint8_t *p = at_end ? data + GUARD - n : data;
    memset(p, 0, n);
    return p;
}

uint64_t rt_rand(uint64_t *s) {
    uint64_t x = *s;
    x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
    *s = x;
    return x * 0x2545F4914F6CDD1DULL;
}

/* volatile pointers keep the compiler from turning these loops into calls to themselves */
void *memcpy(void *d, const void *s, size_t n) {
    volatile uint8_t *dd = d; const volatile uint8_t *ss = s;
    for (size_t i = 0; i < n; i++) dd[i] = ss[i];
    return d;
}

void *memset(void *d, int c, size_t n) {
    volatile uint8_t *dd = d;
    for (size_t i = 0; i < n; i++) dd[i] = (uint8_t)c;
    return d;
}

void *memmove(void *d, const void *s, size_t n) {
    volatile uint8_t *dd = d; const volatile uint8_t *ss = s;
    if (dd < ss) for (size_t i = 0; i < n; i++) dd[i] = ss[i];
    else for (size_t i = n; i-- > 0;) dd[i] = ss[i];
    return d;
}

int memcmp(const void *a, const void *b, size_t n) {
    const volatile uint8_t *x = a, *y = b;
    for (size_t i = 0; i < n; i++) if (x[i] != y[i]) return x[i] < y[i] ? -1 : 1;
    return 0;
}
