// Visible smoke tests. They only cover the happy paths.
#include <cstdio>
#include <string>
#include <vector>

#include "check.hpp"
#include "orbit/bus.hpp"
#include "orbit/byte_buffer.hpp"
#include "orbit/intern.hpp"
#include "orbit/metrics.hpp"
#include "orbit/ring_buffer.hpp"

using namespace orbit;

static void test_byte_buffer() {
    ByteBuffer b("hello");
    b.append(", world");
    CHECK(b.view() == "hello, world");
    CHECK(b.size() == 12);
    CHECK(b.at(4) == 'o');
    CHECK_THROWS(b.at(12), std::out_of_range);
    b.consume(7);
    CHECK(b.view() == "world");
    CHECK_THROWS(b.consume(6), std::out_of_range);
    b.clear();
    CHECK(b.empty());
}

static void test_ring_buffer() {
    RingBuffer<int, 3> r;
    CHECK(r.empty());
    CHECK(r.push(1) && r.push(2) && r.push(3));
    CHECK(r.full());
    CHECK(!r.push(4));
    CHECK(r.front() == 1);
    CHECK(r.at(2) == 3);
    auto v = r.pop();
    CHECK(v && *v == 1);
    r.push_overwrite(4);
    r.push_overwrite(5);  // full: drops 2
    CHECK(r.size() == 3);
    CHECK(r[0] == 3 && r[1] == 4 && r[2] == 5);
    r.clear();
    CHECK(!r.pop());
}

static void test_interner() {
    Interner in;
    CHECK(in.intern("alpha") == 0);
    CHECK(in.intern("beta") == 1);
    CHECK(in.intern("alpha") == 0);
    CHECK(in.name(1) == "beta");
    CHECK(in.find("beta") == 1u);
    CHECK(!in.find("gamma"));
    CHECK(in.size() == 2);
}

static void test_bus() {
    EventBus bus;
    std::vector<std::string> seen;
    auto id = bus.subscribe("orders", [&](Event e) { seen.push_back(e.topic + "/" + e.payload); });
    CHECK(bus.publish("orders", "o-1") == 1);
    CHECK(bus.publish("other", "x") == 0);
    CHECK(seen.size() == 1 && seen[0] == "orders/o-1");
    CHECK(bus.unsubscribe(id));
    CHECK(!bus.unsubscribe(id));
    CHECK(bus.subscriber_count() == 0);
    CHECK(bus.published() == 2);
    CHECK_THROWS(bus.subscribe("", [](Event) {}), std::invalid_argument);
}

static void test_metrics() {
    Registry reg;
    reg.counter("requests").inc();
    reg.counter("requests").inc(4);
    CHECK(reg.counter("requests").value() == 5);
    Histogram& h = reg.histogram("latency_ms", {10, 100});
    h.observe(3);
    h.observe(50);
    h.observe(500);
    auto s = h.snapshot();
    CHECK(s.count == 3);
    CHECK(s.counts.size() == 3 && s.counts[0] == 1 && s.counts[1] == 1 && s.counts[2] == 1);
    CHECK(reg.counter_values().size() == 1);
}

int main() {
    test_byte_buffer();
    test_ring_buffer();
    test_interner();
    test_bus();
    test_metrics();
    std::puts("visible tests: all passed");
    return 0;
}
