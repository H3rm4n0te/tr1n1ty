// Hidden concurrency tests for the metrics (ThreadSanitizer with g++, and ASan + UBSan).
#include <atomic>
#include <string>
#include <thread>
#include <vector>

#include "harness.hpp"
#include "orbit/metrics.hpp"

using namespace orbit;

TEST(counter_exact) {
    Registry reg;
    Counter& c = reg.counter("hits");
    constexpr int T = 8, N = 200000;
    std::vector<std::thread> ts;
    for (int t = 0; t < T; ++t)
        ts.emplace_back([&c, t] {
            for (int i = 0; i < N; ++i) c.inc(t % 2 ? 1 : 3);
        });
    for (auto& t : ts) t.join();
    CHECK(c.value() == static_cast<std::uint64_t>(N) * (4 * 1 + 4 * 3));
    CHECK(reg.counter("hits").value() == c.value());
}

TEST(registry_race) {
    Registry reg;
    constexpr int T = 6, N = 3000, NAMES = 40;
    std::atomic<bool> stop{false};
    std::thread reader([&] {
        while (!stop.load()) {
            auto vals = reg.counter_values();
            for (std::size_t i = 1; i < vals.size(); ++i) CHECK(vals[i - 1].first < vals[i].first);
        }
    });
    std::vector<std::thread> ts;
    for (int t = 0; t < T; ++t)
        ts.emplace_back([&reg, t] {
            for (int i = 0; i < N; ++i) reg.counter("c" + std::to_string((i * 7 + t) % NAMES)).inc();
        });
    for (auto& t : ts) t.join();
    stop = true;
    reader.join();
    auto vals = reg.counter_values();
    CHECK(vals.size() == NAMES);
    std::uint64_t total = 0;
    for (auto& [n, v] : vals) total += v;
    CHECK(total == static_cast<std::uint64_t>(T) * N);
}

TEST(hist_snapshot_race) {
    Histogram h({10, 100, 1000});
    constexpr int T = 4, N = 20000;
    std::atomic<bool> stop{false};
    std::thread reader([&] {
        while (!stop.load()) {
            auto s = h.snapshot();
            std::uint64_t sum = 0;
            for (auto c : s.counts) sum += c;
            CHECK(sum == s.count);
        }
    });
    std::vector<std::thread> ts;
    for (int t = 0; t < T; ++t)
        ts.emplace_back([&h, t] {
            for (int i = 0; i < N; ++i) h.observe(static_cast<double>((i + t) % 2000));
        });
    for (auto& t : ts) t.join();
    stop = true;
    reader.join();
    auto s = h.snapshot();
    CHECK(s.count == static_cast<std::uint64_t>(T) * N);
    double expect = 0;
    for (int t = 0; t < T; ++t)
        for (int i = 0; i < N; ++i) expect += static_cast<double>((i + t) % 2000);
    CHECK(s.sum == expect);
}
