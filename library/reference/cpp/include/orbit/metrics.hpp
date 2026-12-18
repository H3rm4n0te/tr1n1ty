// orbit: small building blocks for an event-processing service.
// FROZEN PUBLIC HEADER: do not change this file.
#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace orbit {

// Monotonic counter. All member functions are thread-safe; no increment is ever lost.
class Counter {
public:
    void inc(std::uint64_t n = 1) noexcept;
    std::uint64_t value() const noexcept;

private:
    std::atomic<std::uint64_t> value_{0};
};

// Histogram with fixed bucket upper bounds. All member functions are thread-safe.
//
// With bounds b[0] < b[1] < ... < b[k-1] there are k + 1 buckets:
//   bucket 0 counts x <= b[0], bucket i (0 < i < k) counts b[i-1] < x <= b[i],
//   bucket k counts x > b[k-1].
class Histogram {
public:
    // Throws std::invalid_argument unless the bounds are strictly increasing (an empty list is
    // allowed: then there is a single bucket).
    explicit Histogram(std::vector<double> upper_bounds);

    void observe(double x);

    struct Snapshot {
        std::vector<std::uint64_t> counts;  // k + 1 entries
        std::uint64_t count = 0;            // number of observe() calls
        double sum = 0;                     // sum of observed values
    };
    // A consistent snapshot (as if taken between two observe() calls).
    Snapshot snapshot() const;

    const std::vector<double>& bounds() const noexcept { return bounds_; }

private:
    mutable std::mutex mu_;
    std::vector<double> bounds_;
    std::vector<std::uint64_t> counts_;
    std::uint64_t count_ = 0;
    double sum_ = 0;
};

// Named metrics. All member functions are thread-safe; returned references stay valid for the
// lifetime of the Registry.
class Registry {
public:
    // The counter with this name, created on first use.
    Counter& counter(std::string_view name);

    // The histogram with this name, created on first use with these bounds. Asking for an
    // existing name with different bounds throws std::invalid_argument.
    Histogram& histogram(std::string_view name, const std::vector<double>& upper_bounds);

    // (name, value) of every counter, sorted by name.
    std::vector<std::pair<std::string, std::uint64_t>> counter_values() const;

private:
    mutable std::mutex mu_;
    std::map<std::string, std::unique_ptr<Counter>, std::less<>> counters_;
    std::map<std::string, std::unique_ptr<Histogram>, std::less<>> histograms_;
};

}  // namespace orbit
