#include "orbit/intern.hpp"

#include <deque>
#include <stdexcept>
#include <string>
#include <unordered_map>

namespace orbit {

struct Interner::Impl {
    // std::deque never relocates its elements on push_back, so views into the strings stay valid.
    std::deque<std::string> names;
    std::unordered_map<std::string_view, Id> ids;  // keys view into `names`
};

Interner::Interner() : impl_(std::make_unique<Impl>()) {}
Interner::~Interner() = default;
Interner::Interner(Interner&&) noexcept = default;
Interner& Interner::operator=(Interner&&) noexcept = default;

Interner::Id Interner::intern(std::string_view s) {
    auto it = impl_->ids.find(s);
    if (it != impl_->ids.end()) return it->second;
    Id id = static_cast<Id>(impl_->names.size());
    const std::string& stored = impl_->names.emplace_back(s);
    impl_->ids.emplace(std::string_view(stored), id);
    return id;
}

std::optional<Interner::Id> Interner::find(std::string_view s) const {
    auto it = impl_->ids.find(s);
    if (it == impl_->ids.end()) return std::nullopt;
    return it->second;
}

std::string_view Interner::name(Id id) const {
    if (id >= impl_->names.size()) throw std::out_of_range("Interner::name: unknown id");
    return impl_->names[id];
}

std::size_t Interner::size() const noexcept {
    return impl_->names.size();
}

}  // namespace orbit
