// Hidden test: IntervalMap with minimal key/value types and a stateful comparator
// (compiled separately so that a compile error here only fails this test).
#include <string>
#include <vector>

#include "harness.hpp"
#include "orbit/interval_map.hpp"

namespace {
struct Key {
    explicit Key(int x) : v(x) {}
    Key(const Key&) = default;
    Key& operator=(const Key&) = default;
    int v;
    // nothing else: no default constructor, no comparison operators
    bool operator<(const Key&) const = delete;
    bool operator>(const Key&) const = delete;
    bool operator<=(const Key&) const = delete;
    bool operator>=(const Key&) const = delete;
    bool operator==(const Key&) const = delete;
    bool operator!=(const Key&) const = delete;
};

struct Val {
    explicit Val(int x) : v(x) {}
    Val(const Val&) = default;
    Val& operator=(const Val&) = default;
    [[maybe_unused]] friend bool operator==(const Val& a, const Val& b) { return a.v == b.v; }
    bool operator!=(const Val&) const = delete;
    bool operator<(const Val&) const = delete;
    int v;
};

// Stateful, not default-constructible: orders by v * sign.
struct SignCmp {
    explicit SignCmp(int s) : sign(s) {}
    bool operator()(const Key& a, const Key& b) const { return a.v * sign < b.v * sign; }
    int sign;
};
}  // namespace

using orbit::IntervalMap;

static void run(int sign) {
    IntervalMap<Key, Val, SignCmp> m(Val(0), SignCmp(sign));
    const int W = 30;
    std::vector<int> model(W, 0);  // keys 0..W-1
    unsigned x = 2463534242u + static_cast<unsigned>(sign + 1);
    auto rnd = [&x](unsigned n) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return x % n; };
    for (int step = 0; step < 1500; ++step) {
        int a = static_cast<int>(rnd(W)), b = static_cast<int>(rnd(W)), v = static_cast<int>(rnd(3));
        m.assign(Key(a), Key(b), Val(v));
        for (int k = 0; k < W; ++k)
            if (!(k * sign < a * sign) && (k * sign < b * sign)) model[static_cast<std::size_t>(k)] = v;
        for (int k = 0; k < W; ++k) CHECK(m[Key(k)].v == model[static_cast<std::size_t>(k)]);
        int prev = 0;
        std::size_t n = 0;
        bool have_prev_key = false;
        int prev_key = 0;
        m.for_each([&](const Key& k, const Val& val) {
            CHECK(val.v != prev);
            if (have_prev_key) CHECK(prev_key * sign < k.v * sign);
            prev = val.v;
            prev_key = k.v;
            have_prev_key = true;
            ++n;
        });
        CHECK(n == m.size());
    }
    CHECK(m.initial().v == 0);
    IntervalMap<Key, Val, SignCmp> copy = m;
    copy.assign(Key(-1000 * sign), Key(1000 * sign), Val(0));
    CHECK(copy.size() == 0);
    m.clear();
    CHECK(m.size() == 0 && m[Key(5)].v == 0);
}

TEST(imap_minimal_types) {
    run(1);
    run(-1);
    // string keys with a case-insensitive comparator: equivalent keys are the same key
    struct ICmp {
        bool operator()(const std::string& a, const std::string& b) const {
            std::string x = a, y = b;
            for (auto& c : x) c = static_cast<char>(c | 0x20);
            for (auto& c : y) c = static_cast<char>(c | 0x20);
            return x < y;
        }
    };
    IntervalMap<std::string, std::string, ICmp> s(std::string("none"));
    s.assign("b", "D", "x");
    CHECK(s["B"] == "x" && s["c"] == "x" && s["d"] == "none" && s["A"] == "none");
    s.assign("D", "f", "x");
    CHECK(s.size() == 2 && s["E"] == "x");
}
