#include "orbit/bus.hpp"

#include <algorithm>
#include <stdexcept>
#include <utility>
#include <vector>

namespace orbit {

namespace {
struct Sub {
    EventBus::SubId id;
    std::string topic;
    EventBus::Handler handler;
};
}  // namespace

struct EventBus::Impl {
    std::vector<Sub> subs;
    SubId next_id = 1;
    std::uint64_t seq = 0;
};

EventBus::EventBus() : impl_(std::make_unique<Impl>()) {}
EventBus::~EventBus() = default;

EventBus::SubId EventBus::subscribe(std::string topic, Handler handler) {
    if (topic.empty()) throw std::invalid_argument("EventBus::subscribe: empty topic");
    if (!handler) throw std::invalid_argument("EventBus::subscribe: empty handler");
    SubId id = impl_->next_id++;
    impl_->subs.push_back(Sub{id, std::move(topic), std::move(handler)});
    return id;
}

bool EventBus::unsubscribe(SubId id) {
    auto it = std::find_if(impl_->subs.begin(), impl_->subs.end(), [id](const Sub& s) { return s.id == id; });
    if (it == impl_->subs.end()) return false;
    impl_->subs.erase(it);
    return true;
}

std::size_t EventBus::publish(std::string topic, std::string payload) {
    Event ev{std::move(topic), std::move(payload), ++impl_->seq};
    std::size_t called = 0;
    for (auto& s : impl_->subs) {
        if (s.topic == "*" || s.topic == ev.topic) {
            ++called;
            s.handler(std::move(ev));
        }
    }
    return called;
}

std::size_t EventBus::subscriber_count() const {
    return impl_->subs.size();
}

std::uint64_t EventBus::published() const {
    return impl_->seq;
}

}  // namespace orbit
