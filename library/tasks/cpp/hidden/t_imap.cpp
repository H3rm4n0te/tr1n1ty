// Hidden tests for IntervalMap (ASan + UBSan, g++ and clang++).
#include <chrono>
#include <cstdint>
#include <functional>
#include <string>
#include <utility>
#include <vector>

#include "harness.hpp"
#include "orbit/interval_map.hpp"

using namespace orbit;

template <class M>
static auto boundaries(const M& m) {
    std::vector<std::pair<int, char>> out;
    m.for_each([&](const int& k, const char& v) { out.emplace_back(k, v); });
    return out;
}

using B = std::vector<std::pair<int, char>>;

TEST(imap_basic) {
    IntervalMap<int, char> m('A');
    CHECK(m['\0'] == 'A' && m[-1000000] == 'A' && m[1000000] == 'A');
    CHECK(m.size() == 0 && m.initial() == 'A');
    m.assign(1, 5, 'B');
    CHECK(m[0] == 'A' && m[1] == 'B' && m[4] == 'B' && m[5] == 'A');
    m.assign(3, 3, 'C');  // empty interval
    m.assign(5, 1, 'C');  // reversed interval
    CHECK(m[3] == 'B' && m[2] == 'B');
    m.assign(3, 8, 'C');
    CHECK(m[2] == 'B' && m[3] == 'C' && m[7] == 'C' && m[8] == 'A');
    m.assign(-10, -5, 'D');
    CHECK(m[-11] == 'A' && m[-10] == 'D' && m[-6] == 'D' && m[-5] == 'A');
    m.assign(-20, 20, 'E');
    CHECK(m[-20] == 'E' && m[19] == 'E' && m[20] == 'A' && m[-21] == 'A' && m[3] == 'E');
    m.assign(0, 1, 'F');
    CHECK(m[-1] == 'E' && m[0] == 'F' && m[1] == 'E');
    const auto& cm = m;
    const char& r = cm[0];
    CHECK(r == 'F');
    m.clear();
    CHECK(m.size() == 0 && m[0] == 'A');
}

TEST(imap_canonical) {
    IntervalMap<int, char> m('A');
    m.assign(0, 10, 'A');
    CHECK(m.size() == 0);
    m.assign(0, 10, 'B');
    CHECK((boundaries(m) == B{{0, 'B'}, {10, 'A'}}));
    m.assign(10, 20, 'B');
    CHECK((boundaries(m) == B{{0, 'B'}, {20, 'A'}}));
    m.assign(-5, 0, 'B');
    CHECK((boundaries(m) == B{{-5, 'B'}, {20, 'A'}}));
    m.assign(5, 15, 'A');
    CHECK((boundaries(m) == B{{-5, 'B'}, {5, 'A'}, {15, 'B'}, {20, 'A'}}));
    m.assign(5, 15, 'B');
    CHECK((boundaries(m) == B{{-5, 'B'}, {20, 'A'}}));
    m.assign(-5, 20, 'A');
    CHECK(m.size() == 0);
    m.assign(0, 10, 'C');
    m.assign(10, 20, 'D');
    m.assign(20, 30, 'C');
    CHECK((boundaries(m) == B{{0, 'C'}, {10, 'D'}, {20, 'C'}, {30, 'A'}}));
    m.assign(10, 20, 'C');
    CHECK((boundaries(m) == B{{0, 'C'}, {30, 'A'}}));
    m.assign(-100, 100, 'Z');
    CHECK((boundaries(m) == B{{-100, 'Z'}, {100, 'A'}}));
    m.assign(-100, 100, 'A');
    CHECK(m.size() == 0);
    // boundary keys that coincide with existing boundaries
    m.assign(0, 10, 'C');
    m.assign(10, 20, 'C');
    CHECK((boundaries(m) == B{{0, 'C'}, {20, 'A'}}));
    m.assign(0, 20, 'D');
    CHECK((boundaries(m) == B{{0, 'D'}, {20, 'A'}}));
    m.assign(0, 5, 'A');
    m.assign(15, 20, 'A');
    CHECK((boundaries(m) == B{{5, 'D'}, {15, 'A'}}));
}

// Model check over keys [lo_key, hi_key) against a brute-force array.
template <class Cmp>
static void random_vs_model(Cmp cmp, std::uint32_t seed, int steps) {
    constexpr int LO = -40, HI = 40, W = HI - LO;
    IntervalMap<int, char, Cmp> m('a', cmp);
    char model[W];
    for (auto& c : model) c = 'a';
    std::uint32_t x = seed;
    auto rnd = [&x](std::uint32_t n) {
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;
        return x % n;
    };
    for (int step = 0; step < steps; ++step) {
        int a = LO + static_cast<int>(rnd(W)), b = LO + static_cast<int>(rnd(W));
        char v = static_cast<char>('a' + rnd(4));
        m.assign(a, b, v);
        for (int k = LO; k < HI; ++k)
            if (!cmp(k, a) && cmp(k, b)) model[k - LO] = v;
        if (step % 7 == 0 || step == steps - 1) {
            for (int k = LO; k < HI; ++k) CHECK(m[k] == model[k - LO]);
            // keys outside the range keep their values implied by the ends
            // canonical form
            std::vector<std::pair<int, char>> bs;
            m.for_each([&](const int& k, const char& v2) { bs.emplace_back(k, v2); });
            CHECK(bs.size() == m.size());
            char prev = 'a';
            for (std::size_t i = 0; i < bs.size(); ++i) {
                CHECK(!(bs[i].second == prev));
                if (i > 0) CHECK(cmp(bs[i - 1].first, bs[i].first));
                prev = bs[i].second;
            }
            // boundaries must be exactly the places where the model value changes
            std::size_t changes = 0;
            if (Cmp{}(0, 1)) {
                char p = 'a';
                for (int k = LO; k < HI; ++k) { if (model[k - LO] != p) ++changes; p = model[k - LO]; }
                if (p != 'a') ++changes;  // value returns to 'a' at HI
            } else {
                char p = 'a';
                for (int k = HI - 1; k >= LO; --k) { if (model[k - LO] != p) ++changes; p = model[k - LO]; }
                if (p != 'a') ++changes;
            }
            CHECK(changes == bs.size());
        }
    }
}

TEST(imap_random) {
    random_vs_model(std::less<int>{}, 12345u, 3000);
    random_vs_model(std::less<int>{}, 987654321u, 3000);
    random_vs_model(std::greater<int>{}, 4242u, 3000);
}

TEST(imap_perf) {
    // 200k assignments + 200k lookups; needs O(log n) per operation.
    IntervalMap<std::int64_t, int> m(0);
    std::uint64_t x = 88172645463325252ull;
    auto rnd = [&x]() { x ^= x << 13; x ^= x >> 7; x ^= x << 17; return x; };
    auto t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < 200000; ++i) {
        std::int64_t a = static_cast<std::int64_t>(rnd() % 2000000);
        std::int64_t len = (i % 1000 == 999) ? 50000 : static_cast<std::int64_t>(rnd() % 20 + 1);
        m.assign(a, a + len, static_cast<int>(rnd() % 1000) + 1);
    }
    long long acc = 0;
    for (int i = 0; i < 200000; ++i) acc += m[static_cast<std::int64_t>(rnd() % 2000000)];
    CHECK(acc > 0);
    CHECK(m.size() > 50000);
    double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::fprintf(stderr, "imap_perf: %.2f s, %zu boundaries\n", secs, m.size());
}
