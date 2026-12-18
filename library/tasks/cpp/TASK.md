# Task: fix the `orbit` C++20 library and add `IntervalMap`

This directory holds `orbit`, a small C++20 library of building blocks for an event-processing
service:

    include/orbit/byte_buffer.hpp   + src/byte_buffer.cpp   growable byte buffer (value type)
    include/orbit/ring_buffer.hpp                            fixed-capacity FIFO template (header-only)
    include/orbit/intern.hpp        + src/intern.cpp        string interner
    include/orbit/bus.hpp           + src/bus.cpp           synchronous publish/subscribe bus
    include/orbit/metrics.hpp       + src/metrics.cpp       thread-safe counters, histograms, registry
    include/orbit/interval_map.hpp                           IntervalMap template (NOT implemented yet)
    tests/test_basic.cpp, tests/check.hpp                    visible smoke tests
    Makefile    `make` builds build/liborbit.a, `make test` builds and runs the visible tests

The comments in the headers are the contract of each component. Read them carefully: the hidden
tests check exactly what they say. `make test` passes, but users have reported the bugs below.

Your job:

1. **Find and fix the root cause of every bug report below**, so that each component meets the
   contract in its header. Don't hide a symptom (e.g. by never freeing memory or dropping a lock).
2. **Implement `IntervalMap`** in `include/orbit/interval_map.hpp` (specification below).
3. **Frozen files:** do not change `include/orbit/bus.hpp`, `include/orbit/intern.hpp` or
   `include/orbit/metrics.hpp` (they are restored from the original before grading, so the fixes
   for those components must live in the `.cpp` files). Do not change `tests/test_basic.cpp` or
   `tests/check.hpp` either (also restored). Everything else (other headers, sources, Makefile)
   you may change, but keep every public name and signature that the headers declare and the
   documented behaviour. You may add tests and Makefile targets.
4. `make test` must still pass. All `.cpp` files in `src/` form the library (none may define `main`).

Work in the current directory.

## Tools on this machine

`g++` (GCC 13), `clang++` (Clang 18), `make`, `gdb`, `python3`. The architecture is AArch64 Linux.
GCC has AddressSanitizer, UndefinedBehaviorSanitizer, LeakSanitizer and ThreadSanitizer. **Clang
here has no sanitizer runtime libraries**, so `clang++ -fsanitize=address` fails to link; clang
builds use UBSan in trap mode instead (`-fsanitize=undefined -fsanitize-trap=undefined`, no runtime
needed; a UB hit stops the program with SIGTRAP / "Trace/breakpoint trap").

## How your work is graded (hidden tests)

Hidden test programs include the public headers and are linked with all of `src/*.cpp`. Build
and test your code the same way (the visible tests do not catch these bugs):

    # 1. warnings: every src/*.cpp and tests/test_basic.cpp, with BOTH compilers
    g++     -std=c++20 -pthread -O2 -Wall -Wextra -Werror -Iinclude -c FILE.cpp
    clang++ -std=c++20 -pthread -O2 -Wall -Wextra -Werror -Iinclude -c FILE.cpp

    # 2. GCC: AddressSanitizer + UndefinedBehaviorSanitizer (+ LeakSanitizer at exit)
    g++ -std=c++20 -pthread -g -O1 -fno-omit-frame-pointer -fsanitize=address,undefined \
        -fno-sanitize-recover=all -D_GLIBCXX_ASSERTIONS -Wall -Werror -Iinclude src/*.cpp test.cpp -o t_asan
    ASAN_OPTIONS=detect_leaks=1 ./t_asan

    # 3. Clang: UBSan in trap mode, libstdc++ assertions on
    clang++ -std=c++20 -pthread -g -O1 -fsanitize=undefined -fsanitize-trap=undefined \
        -D_GLIBCXX_ASSERTIONS -Wall -Werror -Iinclude src/*.cpp test.cpp -o t_clang

    # 4. GCC ThreadSanitizer (metrics tests only)
    g++ -std=c++20 -pthread -g -O1 -fsanitize=thread -Wall -Werror -Iinclude src/*.cpp test.cpp -o t_tsan
    setarch -R ./t_tsan    # TSan needs ASLR off on this machine (otherwise it aborts with
                           # "FATAL: ThreadSanitizer: unexpected memory mapping")

A hidden test passes only if it exits 0 with no sanitizer report (any heap-use-after-free, double
free, leak, UB, failed libstdc++ assertion or data race fails it) **in every build it runs in**:
the single-threaded tests and the IntervalMap tests run in build 2 AND build 3; the metrics
thread tests run under build 4 (the counter test also under build 2). There are also an API check
(compiled with both compilers) and the warnings check. Tests have a time limit (20-40 s each,
generous; the IntervalMap test does ~200,000 `assign` calls plus ~200,000 lookups).

## Bug reports

1. "Copying a `ByteBuffer` (or keeping them in a `std::vector`) ends in a double free, and a copy
   changes when the original is modified. Moving one crashes too."
2. "`buf.append(buf.view())` (appending a buffer's own bytes, or part of them) sometimes produces
   garbage; ASan says heap-use-after-free in `append`."
3. "`RingBuffer::at(i)` with `i == size()` returns garbage instead of throwing
   `std::out_of_range`, and `back()` does not return the newest element."
4. "With `RingBuffer<std::string, N>`, LeakSanitizer reports leaks for elements we `pop()`ed."
5. "When an element's copy constructor throws inside `RingBuffer::push`, the ring is corrupted
   afterwards (crash in the destructor). Copy-constructing a ring whose element copy throws leaks
   the elements copied so far, and a copy assignment that throws leaves a half-copied ring."
6. "After interning more than a few dozen strings, `Interner::find`/`intern` return wrong ids for
   strings interned earlier and the views from `name()` turn into garbage (ASan:
   heap-use-after-free)."
7. "When several handlers subscribe to the same topic, only the first one is called with the
   event (the others get an empty payload, or are not called at all)."
8. "A handler that subscribes new handlers, or unsubscribes itself (one-shot handlers) or another
   handler, makes `publish()` crash with heap-use-after-free, or other handlers are skipped or
   called twice. A handler that throws must not break the bus."
9. "A value exactly equal to a histogram bucket bound is counted in the next bucket."
10. "Under load, `Counter` totals are lower than the number of `inc()` calls, and ThreadSanitizer
    reports data races in `Registry::counter` and `Histogram::snapshot`."

## New feature: `IntervalMap<K, V, Compare = std::less<K>>`

`include/orbit/interval_map.hpp` declares the public interface (keep it exactly; the private
section is yours). An `IntervalMap` assigns a value of type `V` to **every** key of type `K`:

- `explicit IntervalMap(const V& initial, const Compare& cmp = Compare())`: every key maps to
  `initial`. The map must use the given comparator object `cmp` for all key comparisons.
- `void assign(const K& lo, const K& hi, const V& v)`: every key `k` with `lo <= k < hi` (in
  `Compare` order, i.e. `!cmp(k, lo) && cmp(k, hi)`) now maps to `v`. If `!cmp(lo, hi)` (empty
  or reversed interval) nothing changes. O(log n) amortized, n = number of stored boundaries.
- `const V& operator[](const K& k) const`: the value of `k`, O(log n).
- The map stores **boundaries** (key, value): value holds from that key (inclusive) up to the next
  boundary; keys before the first boundary map to `initial()`. `for_each(f)` calls
  `f(const K& key, const V& value)` for every boundary in increasing `Compare` order, and
  `size()` returns the number of boundaries.
- **Canonical form, checked after every operation:** the first boundary's value is not equal to
  `initial()`, and two consecutive boundaries never have equal values. So there is a boundary
  exactly where the value changes and nowhere else: e.g. with initial `'A'`, `assign(0, 10, 'B')`
  then `assign(10, 20, 'B')` leaves exactly the boundaries `(0,'B'), (20,'A')`;
  `assign(0, 20, 'A')` afterwards leaves none.
- `initial()` returns the initial value; `clear()` makes every key map to `initial()` again.
  `IntervalMap` is copyable.
- **Type requirements (the hidden tests use types that have nothing more):**
  `K` is only copy-constructible and copy-assignable and is compared **only** through `Compare`
  (no `operator<`, `operator==`, `<=>` or default constructor; two keys are the same key when
  neither compares less than the other). `V` is only copy-constructible, copy-assignable and
  equality-comparable with `operator==` (no `operator!=`, no default constructor). `Compare` may
  hold state and may not be default-constructible (e.g. a comparator that reverses the order, or
  a case-insensitive string comparator).

When you are done, `make test` passes, both compilers build everything without warnings, your own
sanitizer builds (GCC ASan/UBSan/LSan, GCC TSan, Clang UBSan-trap) of your own tests are clean, and
the library implements everything above.
