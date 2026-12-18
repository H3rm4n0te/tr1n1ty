/* Tiny test helpers. */
#ifndef MINITEST_H
#define MINITEST_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int mt_failures;

#define CHECK(cond)                                                              \
    do {                                                                         \
        if (!(cond)) {                                                           \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond); \
            mt_failures++;                                                       \
        }                                                                        \
    } while (0)

#define CHECK_EQ_INT(a, b)                                                       \
    do {                                                                         \
        long long mt_a = (long long)(a), mt_b = (long long)(b);                  \
        if (mt_a != mt_b) {                                                      \
            fprintf(stderr, "%s:%d: %s == %lld, expected %lld\n", __FILE__,      \
                    __LINE__, #a, mt_a, mt_b);                                   \
            mt_failures++;                                                       \
        }                                                                        \
    } while (0)

#define RUN(test)                                                                \
    do {                                                                         \
        int mt_before = mt_failures;                                             \
        test();                                                                  \
        printf("%s %s\n", mt_failures == mt_before ? "ok  " : "FAIL", #test);    \
    } while (0)

#endif
