// Hidden regression tests for the bug reports (run under ASan + UBSan + LSan, g++ and clang++).
#include <climits>
#include <memory>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>

#include "harness.hpp"
#include "orbit/bus.hpp"
#include "orbit/byte_buffer.hpp"
#include "orbit/intern.hpp"
#include "orbit/metrics.hpp"
#include "orbit/ring_buffer.hpp"

using namespace orbit;

static const std::string LONG1 = "the quick brown fox jumps over the lazy dog, repeatedly and at length";
static const std::string LONG2 = "pack my box with five dozen liquor jugs -- another long test string";

// ---------------------------------------------------------------- ByteBuffer
TEST(bytebuf_copy) {
    ByteBuffer a(LONG1);
    {
        ByteBuffer b = a;
        CHECK(b == a);
        CHECK(b.data() != a.data());
        b.append("!");
        b.consume(3);
        CHECK(a.view() == LONG1);
    }
    CHECK(a.view() == LONG1);
    ByteBuffer c("short");
    c = a;
    CHECK(c == a && c.data() != a.data());
    c.append("+");
    CHECK(a.view() == LONG1);
    ByteBuffer& cref = c;
    c = cref;  // self-assignment
    CHECK(c.view() == LONG1 + "+");
    ByteBuffer empty;
    ByteBuffer e2(empty);
    CHECK(e2.empty());
    c = empty;
    CHECK(c.empty());
    std::vector<ByteBuffer> v;
    for (int i = 0; i < 100; ++i) v.push_back(a);
    for (auto& x : v) CHECK(x.view() == LONG1);
    std::vector<ByteBuffer> w = v;
    v.clear();
    CHECK(w.size() == 100 && w[99].view() == LONG1);
}

TEST(bytebuf_move) {
    CHECK(std::is_nothrow_move_constructible_v<ByteBuffer>);
    CHECK(std::is_nothrow_move_assignable_v<ByteBuffer>);
    ByteBuffer a(LONG1);
    const char* p = a.data();
    ByteBuffer b(std::move(a));
    CHECK(b.data() == p);
    CHECK(b.view() == LONG1);
    CHECK(a.size() == 0 && a.empty());
    a.append("reused");
    CHECK(a.view() == "reused");
    ByteBuffer c(LONG2);
    c = std::move(b);
    CHECK(c.data() == p && c.view() == LONG1);
    CHECK(b.empty());
    b = std::move(c);
    CHECK(b.view() == LONG1 && c.empty());
    std::vector<ByteBuffer> v;
    for (int i = 0; i < 200; ++i) v.emplace_back(LONG2 + std::to_string(i));
    for (int i = 0; i < 200; ++i) CHECK(v[i].view() == LONG2 + std::to_string(i));
}

TEST(bytebuf_self_append) {
    ByteBuffer a("abcdefgh");
    for (int i = 0; i < 10; ++i) a.append(a.view());
    CHECK(a.size() == 8 * 1024);
    for (std::size_t i = 0; i < a.size(); ++i) CHECK(a.at(i) == "abcdefgh"[i % 8]);
    ByteBuffer b("0123456789");
    b.append(b.view().substr(3, 4));
    CHECK(b.view() == "01234567893456");
    ByteBuffer c("xy");
    c.reserve(100);
    c.append(c.data(), c.size());
    c.append(c.data() + 1, 2);
    CHECK(c.view() == "xyxyyx");
    for (int i = 0; i < 5; ++i) c.append(c.data(), c.size());
    CHECK(c.size() == 6 * 32);
}

// ---------------------------------------------------------------- RingBuffer
namespace {
struct Tracked {
    static inline int live = 0;
    std::string s;
    explicit Tracked(std::string x) : s(std::move(x)) { ++live; }
    Tracked(const Tracked& o) : s(o.s) { ++live; }
    Tracked(Tracked&& o) noexcept : s(std::move(o.s)) { ++live; }
    Tracked& operator=(const Tracked&) = default;
    ~Tracked() { --live; }
};

struct Throwy {
    static inline int live = 0;
    static inline int budget = INT_MAX;  // copies allowed before one throws
    int v;
    explicit Throwy(int x) : v(x) { ++live; }
    Throwy(const Throwy& o) : v(o.v) {
        if (budget <= 0) throw std::runtime_error("copy failed");
        --budget;
        ++live;
    }
    Throwy(Throwy&& o) noexcept : v(o.v) { ++live; }
    Throwy& operator=(const Throwy&) = default;
    ~Throwy() { --live; }
};
}  // namespace

TEST(ring_bounds) {
    auto r = std::make_unique<RingBuffer<std::string, 4>>();
    CHECK_THROWS(r->front(), std::out_of_range);
    CHECK_THROWS(r->back(), std::out_of_range);
    CHECK_THROWS(r->at(0), std::out_of_range);
    r->push(LONG1);
    r->push(LONG2);
    CHECK(r->front() == LONG1);
    CHECK(r->back() == LONG2);
    CHECK(r->at(1) == LONG2);
    CHECK_THROWS(r->at(2), std::out_of_range);
    r->push("c" + LONG1);
    r->push("d" + LONG1);
    CHECK(r->full());
    CHECK_THROWS(r->at(4), std::out_of_range);
    CHECK(r->pop().value() == LONG1);
    CHECK(r->pop().value() == LONG2);
    r->push("e" + LONG1);
    r->push("f" + LONG1);  // wrapped around
    CHECK(r->front() == "c" + LONG1);
    CHECK(r->back() == "f" + LONG1);
    CHECK(r->at(3) == "f" + LONG1);
    CHECK_THROWS(r->at(4), std::out_of_range);
    const auto& cr = *r;
    CHECK(cr.back() == "f" + LONG1 && cr.at(2) == "e" + LONG1);
    CHECK_THROWS(cr.at(cr.size()), std::out_of_range);

    auto ri = std::make_unique<RingBuffer<int, 3>>();
    for (int i = 1; i <= 10; ++i) {
        ri->push_overwrite(i);
        CHECK(ri->back() == i);
        CHECK(ri->at(ri->size() - 1) == i);
        CHECK_THROWS(ri->at(ri->size()), std::out_of_range);
    }
    CHECK(ri->front() == 8);
}

TEST(ring_pop_destroys) {
    {
        RingBuffer<Tracked, 3> r;
        r.emplace(LONG1);
        r.emplace(LONG2);
        {
            auto v = r.pop();
            CHECK(v && v->s == LONG1);
        }
        CHECK(Tracked::live == 1);
        r.emplace("x" + LONG1);
        r.emplace("y" + LONG1);
        r.push_overwrite(Tracked("z" + LONG1));  // drops LONG2
        CHECK(Tracked::live == 3);
        CHECK(r.front().s == "x" + LONG1);
        for (int i = 0; i < 100; ++i) {
            r.push_overwrite(Tracked(LONG2 + std::to_string(i)));
            auto p = r.pop();
            CHECK(p.has_value());
        }
        CHECK(Tracked::live == static_cast<int>(r.size()));
    }
    CHECK(Tracked::live == 0);
    RingBuffer<std::string, 2> s;
    for (int i = 0; i < 1000; ++i) {
        s.push(LONG1 + std::to_string(i));
        if (s.full()) s.pop();
    }
}

TEST(ring_exception_safety) {
    {
        RingBuffer<Throwy, 4> r;
        r.emplace(1);
        r.emplace(2);
        Throwy t(3);
        Throwy::budget = 0;
        CHECK_THROWS(r.push(t), std::runtime_error);
        Throwy::budget = INT_MAX;
        CHECK(r.size() == 2);
        CHECK(r.back().v == 2);
        CHECK(Throwy::live == 3);
        CHECK(r.push(t));
        CHECK(r.size() == 3 && r.back().v == 3);

        // copy constructor: third element copy throws -> nothing leaks
        Throwy::budget = 2;
        using TR = RingBuffer<Throwy, 4>;
        CHECK_THROWS(TR(r), std::runtime_error);
        Throwy::budget = INT_MAX;
        CHECK(Throwy::live == 4);

        // copy assignment: strong guarantee
        RingBuffer<Throwy, 4> d;
        d.emplace(9);
        Throwy::budget = 1;
        CHECK_THROWS(d = r, std::runtime_error);
        Throwy::budget = INT_MAX;
        CHECK(d.size() == 1 && d[0].v == 9);
        CHECK(Throwy::live == 5);
        d = r;
        CHECK(d.size() == 3 && d[0].v == 1 && d[2].v == 3);

        // wrapped source copies in order
        r.pop();
        r.emplace(4);
        r.emplace(5);
        RingBuffer<Throwy, 4> e(r);
        CHECK(e.size() == 4 && e[0].v == 2 && e[3].v == 5 && e.back().v == 5);
        e = d;
        CHECK(e.size() == 3 && e.front().v == 1);
    }
    CHECK(Throwy::live == 0);
}

// ---------------------------------------------------------------- Interner
TEST(interner_stable) {
    Interner in;
    std::vector<std::string_view> views;
    for (unsigned i = 0; i < 5000; ++i) {
        std::string s = "s" + std::to_string(i);
        CHECK(in.intern(s) == i);
        views.push_back(in.name(i));
    }
    for (unsigned i = 0; i < 5000; ++i) {
        CHECK(views[i] == "s" + std::to_string(i));
        CHECK(in.find("s" + std::to_string(i)) == i);
        CHECK(in.intern(std::string("s") + std::to_string(i)) == i);
    }
    CHECK(!in.find("nope"));
    CHECK(in.size() == 5000);
    CHECK_THROWS(in.name(5000), std::out_of_range);
    Interner moved(std::move(in));
    CHECK(moved.name(42) == "s42" && views[42] == "s42");
}

// ---------------------------------------------------------------- EventBus
TEST(bus_payload_each) {
    EventBus bus;
    std::vector<std::string> got;
    for (int k = 0; k < 3; ++k)
        bus.subscribe("orders", [&got, k](Event e) {
            got.push_back(std::to_string(k) + "|" + e.topic + "|" + e.payload + "|" + std::to_string(e.seq));
        });
    bus.subscribe("*", [&got](Event e) { got.push_back("*|" + e.topic + "|" + e.payload + "|" + std::to_string(e.seq)); });
    bus.subscribe("other", [&got](Event e) { got.push_back("other|" + e.payload); });
    CHECK(bus.publish("orders", LONG1) == 4);
    CHECK(got.size() == 4);
    CHECK(got[0] == "0|orders|" + LONG1 + "|1");
    CHECK(got[1] == "1|orders|" + LONG1 + "|1");
    CHECK(got[2] == "2|orders|" + LONG1 + "|1");
    CHECK(got[3] == "*|orders|" + LONG1 + "|1");
    got.clear();
    CHECK(bus.publish("other", LONG2) == 2);
    CHECK(got.size() == 2 && got[0] == "*|other|" + LONG2 + "|2" && got[1] == "other|" + LONG2);
}

TEST(bus_reentrant) {
    EventBus bus;
    std::vector<std::string> log;
    // (a) a handler that subscribes many handlers while running (forces storage to grow)
    int added_calls = 0;
    bus.subscribe("grow", [&](Event) {
        log.push_back("grow");
        for (int i = 0; i < 64; ++i) bus.subscribe("grow", [&added_calls](Event) { ++added_calls; });
    });
    CHECK(bus.publish("grow", "1") == 1);
    CHECK(added_calls == 0);
    CHECK(bus.subscriber_count() == 65);
    CHECK(bus.publish("grow", "2") == 65);
    CHECK(added_calls == 64);
    CHECK(bus.subscriber_count() == 129);

    // (b) a handler that unsubscribes itself and keeps using its own state
    EventBus b2;
    auto self = std::make_shared<EventBus::SubId>(0);
    std::string seen;
    *self = b2.subscribe("t", [&b2, &seen, self, tag = LONG1](Event e) {
        CHECK(b2.unsubscribe(*self));
        seen = tag + "/" + e.payload;  // uses captured state after unsubscribing
    });
    int after = 0;
    b2.subscribe("t", [&after](Event) { ++after; });
    CHECK(b2.publish("t", "p") == 2);
    CHECK(seen == LONG1 + "/p" && after == 1);
    CHECK(b2.publish("t", "q") == 1);
    CHECK(after == 2 && b2.subscriber_count() == 1);

    // (c) an earlier handler removes a later one: the later one is not called
    EventBus b3;
    std::vector<int> order;
    EventBus::SubId victim = 0, early = 0;
    early = b3.subscribe("x", [&](Event) {
        order.push_back(1);
        CHECK(b3.unsubscribe(victim));
        CHECK(!b3.unsubscribe(victim));
    });
    b3.subscribe("x", [&](Event) { order.push_back(2); });
    victim = b3.subscribe("x", [&](Event) { order.push_back(3); });
    b3.subscribe("x", [&](Event) { order.push_back(4); });
    CHECK(b3.publish("x", "") == 3);
    CHECK((order == std::vector<int>{1, 2, 4}));
    CHECK(b3.subscriber_count() == 3);
    CHECK(b3.unsubscribe(early));
    order.clear();
    CHECK(b3.publish("x", "") == 2);
    CHECK((order == std::vector<int>{2, 4}));

    // (d) nested publish is delivered depth-first; seq numbers are per publish call
    EventBus b4;
    std::vector<std::string> trace;
    b4.subscribe("a", [&](Event e) {
        trace.push_back("a1:" + std::to_string(e.seq));
        CHECK(b4.publish("b", "inner") == 2);
    });
    b4.subscribe("*", [&](Event e) { trace.push_back("all:" + e.topic + ":" + std::to_string(e.seq)); });
    b4.subscribe("b", [&](Event e) {
        trace.push_back("b1:" + e.payload);
        for (int i = 0; i < 40; ++i) b4.subscribe("never", [](Event) {});
    });
    CHECK(b4.publish("a", "outer") == 2);
    CHECK((trace == std::vector<std::string>{"a1:1", "all:b:2", "b1:inner", "all:a:1"}));
    CHECK(b4.published() == 2);
    CHECK(b4.subscriber_count() == 43);
}

TEST(bus_exception) {
    EventBus bus;
    int calls = 0;
    EventBus::SubId thrower = 0;
    bus.subscribe("t", [&](Event) { ++calls; });
    thrower = bus.subscribe("t", [&](Event e) {
        if (e.payload == "boom") throw std::runtime_error("handler failed");
        if (e.payload == "unsub-boom") {
            bus.unsubscribe(thrower);
            throw std::runtime_error("handler failed after unsubscribe");
        }
    });
    bus.subscribe("t", [&](Event) { calls += 100; });
    CHECK_THROWS(bus.publish("t", "boom"), std::runtime_error);
    CHECK(calls == 1);
    CHECK(bus.publish("t", "ok") == 3);
    CHECK(calls == 102);
    CHECK_THROWS(bus.publish("t", "unsub-boom"), std::runtime_error);
    CHECK(bus.subscriber_count() == 2);
    CHECK(bus.publish("t", "ok") == 2);
    CHECK(calls == 204);
    CHECK(bus.published() == 4);
    CHECK_THROWS(bus.subscribe("", [](Event) {}), std::invalid_argument);
    CHECK_THROWS(bus.subscribe("t", EventBus::Handler{}), std::invalid_argument);
    CHECK(bus.subscriber_count() == 2);
}

// ---------------------------------------------------------------- Histogram
TEST(hist_buckets) {
    Histogram h({1.0, 5.0, 10.0});
    for (double x : {1.0, 0.5, -3.0, 5.0, 7.0, 10.0, 11.0, 1.0000001})
        h.observe(x);
    auto s = h.snapshot();
    CHECK((s.counts == std::vector<std::uint64_t>{3, 2, 2, 1}));
    CHECK(s.count == 8);
    CHECK_THROWS(Histogram({2.0, 1.0}), std::invalid_argument);
    CHECK_THROWS(Histogram({1.0, 1.0}), std::invalid_argument);
    Histogram one({});
    one.observe(42);
    CHECK((one.snapshot().counts == std::vector<std::uint64_t>{1}));
    Registry reg;
    Histogram& a = reg.histogram("lat", {1, 2});
    CHECK(&reg.histogram("lat", {1, 2}) == &a);
    CHECK_THROWS(reg.histogram("lat", {1, 3}), std::invalid_argument);
    a.observe(2);
    CHECK((a.snapshot().counts == std::vector<std::uint64_t>{0, 1, 0}));
}
