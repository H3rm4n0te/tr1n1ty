// Hidden API check: the public interface described in TASK.md (compiled with g++ and clang++).
#include <functional>
#include <string>
#include <type_traits>

#include "harness.hpp"
#include "orbit/bus.hpp"
#include "orbit/byte_buffer.hpp"
#include "orbit/intern.hpp"
#include "orbit/interval_map.hpp"
#include "orbit/metrics.hpp"
#include "orbit/ring_buffer.hpp"

using namespace orbit;

static_assert(std::is_copy_constructible_v<ByteBuffer> && std::is_copy_assignable_v<ByteBuffer>);
static_assert(std::is_nothrow_move_constructible_v<ByteBuffer> && std::is_nothrow_move_assignable_v<ByteBuffer>);
static_assert(std::is_nothrow_default_constructible_v<ByteBuffer>);
static_assert(std::is_same_v<decltype(std::declval<const ByteBuffer&>().view()), std::string_view>);
static_assert(std::is_same_v<decltype(std::declval<const ByteBuffer&>().at(0)), char>);

using R = RingBuffer<std::string, 5>;
static_assert(R::capacity() == 5);
static_assert(std::is_copy_constructible_v<R> && std::is_copy_assignable_v<R>);
static_assert(std::is_same_v<decltype(std::declval<R&>().pop()), std::optional<std::string>>);
static_assert(std::is_same_v<decltype(std::declval<R&>().push(std::string())), bool>);
static_assert(std::is_same_v<decltype(std::declval<R&>().emplace(3, 'x')), bool>);
static_assert(std::is_same_v<decltype(std::declval<const R&>().at(0)), const std::string&>);
static_assert(std::is_same_v<decltype(std::declval<R&>().back()), std::string&>);

using M = IntervalMap<int, std::string>;
static_assert(std::is_same_v<decltype(std::declval<const M&>()[1]), const std::string&>);
static_assert(std::is_same_v<decltype(std::declval<const M&>().size()), std::size_t>);
static_assert(std::is_same_v<decltype(std::declval<const M&>().initial()), const std::string&>);
static_assert(std::is_copy_constructible_v<M>);
static_assert(!std::is_convertible_v<std::string, M>, "constructor must be explicit");

// Instantiates the whole IntervalMap interface (compiled, not executed).
[[maybe_unused]] static int use_interval_map(bool run) {
    if (!run) return 0;
    M m(std::string("x"));
    m.assign(1, 2, "y");
    int n = 0;
    std::as_const(m).for_each([&n](const int&, const std::string&) { ++n; });
    m.clear();
    IntervalMap<int, int, std::greater<int>> g(0, std::greater<int>{});
    g.assign(5, 1, 7);
    return n + g[3] + static_cast<int>(g.size());
}

TEST(api) {
    CHECK(use_interval_map(false) == 0);
    R r;
    r.emplace(3, 'x');
    CHECK(r.front() == "xxx" && r.size() == 1);
    ByteBuffer b("abc");
    CHECK(b.view() == "abc");
}
