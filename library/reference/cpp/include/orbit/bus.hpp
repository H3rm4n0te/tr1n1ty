// orbit: small building blocks for an event-processing service.
// FROZEN PUBLIC HEADER: do not change this file.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>

namespace orbit {

struct Event {
    std::string topic;
    std::string payload;
    std::uint64_t seq = 0;  // 1 for the first publish() on a bus, then 2, 3, ...
};

// Synchronous publish/subscribe bus. Not thread-safe (use it from one thread).
//
// Contract:
//   * publish() calls every matching handler, in subscription order, before it returns, and
//     returns how many handlers it called. A subscription matches if its topic equals the
//     event's topic or is "*". Every handler receives the complete event (topic, payload, seq).
//   * Handlers may call subscribe(), unsubscribe() (also for themselves) and publish() on the
//     same bus while they run:
//       - a subscription removed during a publish() and not yet called is not called;
//       - a subscription added during a publish() is not called for that event (it is for later ones);
//       - a nested publish() delivers its event completely before returning (depth-first).
//     A handler that unsubscribes itself keeps running normally until it returns.
//   * If a handler throws, the exception propagates out of publish() (the remaining handlers
//     are not called for that event) and the bus stays fully usable.
class EventBus {
public:
    using Handler = std::function<void(Event)>;
    using SubId = std::uint64_t;

    EventBus();
    ~EventBus();
    EventBus(const EventBus&) = delete;
    EventBus& operator=(const EventBus&) = delete;

    // Throws std::invalid_argument if topic is empty or handler is empty. Ids start at 1.
    SubId subscribe(std::string topic, Handler handler);

    // Returns true if the subscription existed and is now removed, false otherwise.
    bool unsubscribe(SubId id);

    std::size_t publish(std::string topic, std::string payload);

    // Number of current (not removed) subscriptions.
    std::size_t subscriber_count() const;

    // Number of publish() calls so far (== seq of the last event).
    std::uint64_t published() const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}  // namespace orbit
