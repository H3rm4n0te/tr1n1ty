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
    std::shared_ptr<EventBus::Handler> handler;  // shared: a running handler keeps itself alive
    bool active;
};
}  // namespace

struct EventBus::Impl {
    std::vector<Sub> subs;
    SubId next_id = 1;
    std::uint64_t seq = 0;
    int depth = 0;       // nesting level of publish()
    bool dirty = false;  // inactive entries waiting to be erased

    void compact() {
        subs.erase(std::remove_if(subs.begin(), subs.end(), [](const Sub& s) { return !s.active; }),
                   subs.end());
        dirty = false;
    }
};

EventBus::EventBus() : impl_(std::make_unique<Impl>()) {}
EventBus::~EventBus() = default;

EventBus::SubId EventBus::subscribe(std::string topic, Handler handler) {
    if (topic.empty()) throw std::invalid_argument("EventBus::subscribe: empty topic");
    if (!handler) throw std::invalid_argument("EventBus::subscribe: empty handler");
    SubId id = impl_->next_id;
    impl_->subs.push_back(Sub{id, std::move(topic), std::make_shared<Handler>(std::move(handler)), true});
    ++impl_->next_id;
    return id;
}

bool EventBus::unsubscribe(SubId id) {
    for (auto& s : impl_->subs) {
        if (s.id == id && s.active) {
            s.active = false;
            s.handler.reset();  // a running handler holds its own reference
            if (impl_->depth == 0)
                impl_->compact();
            else
                impl_->dirty = true;
            return true;
        }
    }
    return false;
}

std::size_t EventBus::publish(std::string topic, std::string payload) {
    Impl& im = *impl_;
    Event ev{std::move(topic), std::move(payload), ++im.seq};

    struct DepthGuard {
        Impl& im;
        explicit DepthGuard(Impl& i) : im(i) { ++im.depth; }
        ~DepthGuard() {
            if (--im.depth == 0 && im.dirty) im.compact();
        }
    } guard(im);

    // Entries are only erased at depth 0, so indices are stable while we iterate; entries
    // appended by handlers lie beyond `n` and are not called for this event.
    const std::size_t n = im.subs.size();
    std::size_t called = 0;
    for (std::size_t i = 0; i < n; ++i) {
        std::shared_ptr<Handler> h;
        {
            const Sub& s = im.subs[i];  // reference not used across the call
            if (!s.active || !(s.topic == "*" || s.topic == ev.topic)) continue;
            h = s.handler;
        }
        ++called;
        (*h)(ev);  // each handler gets its own copy
    }
    return called;
}

std::size_t EventBus::subscriber_count() const {
    return static_cast<std::size_t>(std::count_if(impl_->subs.begin(), impl_->subs.end(),
                                                  [](const Sub& s) { return s.active; }));
}

std::uint64_t EventBus::published() const {
    return impl_->seq;
}

}  // namespace orbit
