// orbit: small building blocks for an event-processing service.
#pragma once

#include <cstddef>
#include <functional>
#include <iterator>
#include <map>
#include <utility>

namespace orbit {

// IntervalMap<K, V, Compare>: a value of type V for EVERY key of type K.
//
// Initially every key maps to `initial`. assign(lo, hi, v) sets the value of every key k with
// lo <= k < hi (half-open interval, in Compare order) to v. Internally the map stores only the
// "boundaries" where the value changes; for_each() visits them.
//
// Requirements on the types (nothing more may be assumed):
//   K: copy-constructible and copy-assignable. Keys are ordered ONLY by Compare (K need not have
//      operator<, operator== or a default constructor). Keys a and b are equivalent when
//      !cmp(a, b) && !cmp(b, a).
//   V: copy-constructible and copy-assignable, and comparable with operator== (V need not have
//      operator!= or a default constructor).
//   Compare: a strict weak ordering; it may hold state and need not be default-constructible.
template <class K, class V, class Compare = std::less<K>>
class IntervalMap {
public:
    explicit IntervalMap(const V& initial, const Compare& cmp = Compare())
        : initial_(initial), bounds_(cmp) {}

    // Set the value of every key in [lo, hi) to v. Does nothing unless cmp(lo, hi) is true.
    // Runs in O(log n) amortized time (n = number of stored boundaries).
    void assign(const K& lo, const K& hi, const V& v) {
        const Compare& lt = bounds_.key_comp();
        if (!lt(lo, hi)) return;

        // Value that must hold from hi onwards (the current value at hi).
        auto last = bounds_.upper_bound(hi);  // first boundary > hi
        V end_value = (last == bounds_.begin()) ? initial_ : std::prev(last)->second;

        auto first = bounds_.lower_bound(lo);  // first boundary >= lo
        bool same_as_before =
            (first == bounds_.begin()) ? (initial_ == v) : (std::prev(first)->second == v);

        // Remove every boundary in [lo, hi]; then re-insert the ones that are needed.
        auto pos = bounds_.erase(first, last);
        if (!(end_value == v)) pos = bounds_.emplace_hint(pos, hi, end_value);
        if (!same_as_before) bounds_.emplace_hint(pos, lo, v);
    }

    // The value of key k.  O(log n).
    const V& operator[](const K& k) const {
        auto it = bounds_.upper_bound(k);
        if (it == bounds_.begin()) return initial_;
        return std::prev(it)->second;
    }

    // Visit the stored boundaries in increasing key order: f(const K& start, const V& value) means
    // `value` holds from `start` (inclusive) up to the next boundary. The representation is
    // canonical: the first boundary's value differs from initial(), and consecutive boundaries
    // have different values. (So an IntervalMap where every key maps to initial() has none.)
    template <class F>
    void for_each(F&& f) const {
        for (const auto& kv : bounds_) f(kv.first, kv.second);
    }

    // Number of stored boundaries.
    std::size_t size() const noexcept { return bounds_.size(); }

    const V& initial() const noexcept { return initial_; }

    // Every key maps to initial() again.
    void clear() noexcept { bounds_.clear(); }

private:
    V initial_;
    std::map<K, V, Compare> bounds_;
};

}  // namespace orbit
