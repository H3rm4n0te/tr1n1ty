// Minimal test helpers for the visible tests.
#pragma once

#include <cstdio>
#include <cstdlib>

#define CHECK(cond)                                                                   \
    do {                                                                              \
        if (!(cond)) {                                                                \
            std::fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond); \
            std::exit(1);                                                             \
        }                                                                             \
    } while (0)

#define CHECK_THROWS(expr, exc)                                                       \
    do {                                                                              \
        bool thrown_ = false;                                                         \
        try {                                                                         \
            (void)(expr);                                                             \
        } catch (const exc&) {                                                        \
            thrown_ = true;                                                           \
        }                                                                             \
        if (!thrown_) {                                                               \
            std::fprintf(stderr, "%s:%d: expected %s from: %s\n", __FILE__, __LINE__, #exc, #expr); \
            std::exit(1);                                                             \
        }                                                                             \
    } while (0)
