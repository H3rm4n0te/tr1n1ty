// orbit: small building blocks for an event-processing service.
#pragma once

#include <cstddef>
#include <functional>
#include <stdexcept>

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
//
// TODO: not implemented yet. Keep the public interface below exactly as declared; the private
// section is yours to change.
template <class K, class V, class Compare = std::less<K>>
class IntervalMap {
public:
    explicit IntervalMap(const V& initial, const Compare& cmp = Compare())
        : initial_(initial), cmp_(cmp) {}

    // Set the value of every key in [lo, hi) to v. Does nothing unless cmp(lo, hi) is true.
    // Runs in O(log n) amortized time (n = number of stored boundaries).
    void assign(const K& lo, const K& hi, const V& v) {
        (void)lo, (void)hi, (void)v;
        throw std::logic_error("IntervalMap::assign: not implemented");
    }

    // The value of key k.  O(log n).
    const V& operator[](const K& k) const {
        (void)k;
        throw std::logic_error("IntervalMap::operator[]: not implemented");
    }

    // Visit the stored boundaries in increasing key order: f(const K& start, const V& value) means
    // `value` holds from `start` (inclusive) up to the next boundary. The representation is
    // canonical: the first boundary's value differs from initial(), and consecutive boundaries
    // have different values. (So an IntervalMap where every key maps to initial() has none.)
    template <class F>
    void for_each(F&& f) const {
        (void)f;
        throw std::logic_error("IntervalMap::for_each: not implemented");
    }

    // Number of stored boundaries.
    std::size_t size() const noexcept { return 0; }

    const V& initial() const noexcept { return initial_; }

    // Every key maps to initial() again.
    void clear() noexcept {}

private:
    V initial_;
    Compare cmp_;
};

}  // namespace orbit
