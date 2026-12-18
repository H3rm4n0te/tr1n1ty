// Hidden-test harness: each test is run as its own process: `./binary <test_name>`.
// A test passes if the process exits 0 and prints "PASS <test_name>".
#pragma once

#include <unistd.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <string>
#include <vector>

#define CHECK(cond)                                                                       \
    do {                                                                                  \
        if (!(cond)) {                                                                    \
            std::fprintf(stderr, "CHECK failed %s:%d: %s\n", __FILE__, __LINE__, #cond);  \
            std::fflush(stderr);                                                          \
            std::_Exit(1);                                                                \
        }                                                                                 \
    } while (0)

#define CHECK_THROWS(expr, exc)                                                           \
    do {                                                                                  \
        bool thrown_ = false;                                                             \
        try {                                                                             \
            (void)(expr);                                                                 \
        } catch (const exc&) {                                                            \
            thrown_ = true;                                                               \
        }                                                                                 \
        if (!thrown_) {                                                                   \
            std::fprintf(stderr, "CHECK failed %s:%d: expected %s from %s\n", __FILE__,   \
                         __LINE__, #exc, #expr);                                          \
            std::fflush(stderr);                                                          \
            std::_Exit(1);                                                                \
        }                                                                                 \
    } while (0)

namespace hidden {
struct TestCase {
    const char* name;
    void (*fn)();
};
inline std::vector<TestCase>& registry() {
    static std::vector<TestCase> r;
    return r;
}
struct Registrar {
    Registrar(const char* n, void (*f)()) { registry().push_back({n, f}); }
};
}  // namespace hidden

#define TEST(name)                                                  \
    static void test_##name();                                      \
    static hidden::Registrar reg_##name(#name, &test_##name);       \
    static void test_##name()

int main(int argc, char** argv) {
    if (argc < 2) {
        for (auto& t : hidden::registry()) std::printf("%s\n", t.name);
        return 0;
    }
    unsigned secs = argc > 2 ? static_cast<unsigned>(std::atoi(argv[2])) : 20;
    alarm(secs);
    for (auto& t : hidden::registry()) {
        if (std::strcmp(t.name, argv[1]) == 0) {
            try {
                t.fn();
            } catch (const std::exception& e) {
                std::fprintf(stderr, "uncaught exception: %s\n", e.what());
                return 1;
            } catch (...) {
                std::fprintf(stderr, "uncaught non-std exception\n");
                return 1;
            }
            std::printf("PASS %s\n", t.name);
            std::fflush(stdout);
            return 0;
        }
    }
    std::fprintf(stderr, "unknown test %s\n", argv[1]);
    return 2;
}
