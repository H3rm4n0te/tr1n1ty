// orbit: small building blocks for an event-processing service.
// FROZEN PUBLIC HEADER: do not change this file.
#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <string_view>

namespace orbit {

// String interner: maps strings to dense ids 0, 1, 2, ... in first-seen order.
// Not thread-safe.
class Interner {
public:
    using Id = std::uint32_t;

    Interner();
    ~Interner();
    Interner(Interner&&) noexcept;
    Interner& operator=(Interner&&) noexcept;
    Interner(const Interner&) = delete;
    Interner& operator=(const Interner&) = delete;

    // Id of s; a string seen for the first time gets the next id (== size() before the call).
    Id intern(std::string_view s);

    // Id of s if it was interned, std::nullopt otherwise.
    std::optional<Id> find(std::string_view s) const;

    // The string for id. The returned view stays valid for the lifetime of the Interner
    // (no matter how many strings are interned later). Throws std::out_of_range for unknown ids.
    std::string_view name(Id id) const;

    std::size_t size() const noexcept;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}  // namespace orbit
