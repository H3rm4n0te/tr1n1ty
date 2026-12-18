#include "orbit/metrics.hpp"

#include <algorithm>
#include <stdexcept>

namespace orbit {

void Counter::inc(std::uint64_t n) noexcept {
    value_.store(value_.load(std::memory_order_relaxed) + n, std::memory_order_relaxed);
}

std::uint64_t Counter::value() const noexcept {
    return value_.load(std::memory_order_relaxed);
}

Histogram::Histogram(std::vector<double> upper_bounds) : bounds_(std::move(upper_bounds)) {
    for (std::size_t i = 1; i < bounds_.size(); ++i) {
        if (!(bounds_[i - 1] < bounds_[i]))
            throw std::invalid_argument("Histogram: bounds must be strictly increasing");
    }
    counts_.assign(bounds_.size() + 1, 0);
}

void Histogram::observe(double x) {
    std::size_t i = static_cast<std::size_t>(std::upper_bound(bounds_.begin(), bounds_.end(), x) - bounds_.begin());
    std::lock_guard<std::mutex> lk(mu_);
    ++counts_[i];
    ++count_;
    sum_ += x;
}

Histogram::Snapshot Histogram::snapshot() const {
    Snapshot s;
    s.counts = counts_;
    s.count = count_;
    s.sum = sum_;
    return s;
}

Counter& Registry::counter(std::string_view name) {
    // Fast path: most calls look up a counter that already exists.
    auto it = counters_.find(name);
    if (it != counters_.end()) return *it->second;
    std::lock_guard<std::mutex> lk(mu_);
    auto [pos, inserted] = counters_.try_emplace(std::string(name));
    if (inserted) pos->second = std::make_unique<Counter>();
    return *pos->second;
}

Histogram& Registry::histogram(std::string_view name, const std::vector<double>& upper_bounds) {
    std::lock_guard<std::mutex> lk(mu_);
    auto it = histograms_.find(name);
    if (it != histograms_.end()) {
        if (it->second->bounds() != upper_bounds)
            throw std::invalid_argument("Registry::histogram: different bounds for an existing name");
        return *it->second;
    }
    auto h = std::make_unique<Histogram>(upper_bounds);
    return *histograms_.emplace(std::string(name), std::move(h)).first->second;
}

std::vector<std::pair<std::string, std::uint64_t>> Registry::counter_values() const {
    std::lock_guard<std::mutex> lk(mu_);
    std::vector<std::pair<std::string, std::uint64_t>> out;
    out.reserve(counters_.size());
    for (const auto& [name, c] : counters_) out.emplace_back(name, c->value());
    return out;
}

}  // namespace orbit
