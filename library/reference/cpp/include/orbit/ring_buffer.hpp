// orbit: small building blocks for an event-processing service.
#pragma once

#include <cstddef>
#include <new>
#include <optional>
#include <stdexcept>
#include <utility>

namespace orbit {

// Fixed-capacity FIFO queue that stores up to N elements inline (no heap allocation of its own).
// Index 0 is the oldest element, size() - 1 the newest.
//
// Requirements on T: copy- or move-constructible; T's destructor and move constructor do not throw.
// Exception safety:
//   * push / emplace: if T's constructor throws, the ring is unchanged (strong guarantee).
//   * copy constructor: if copying an element throws, every element copied so far is destroyed
//     and the exception propagates (nothing leaks).
//   * copy assignment: if copying an element throws, *this is unchanged (strong guarantee).
template <class T, std::size_t N>
class RingBuffer {
    static_assert(N > 0, "RingBuffer capacity must be positive");

public:
    using value_type = T;

    RingBuffer() noexcept {}

    RingBuffer(const RingBuffer& other) {
        try {
            for (std::size_t i = 0; i < other.size_; ++i) {
                ::new (raw(i)) T(other[i]);
                ++size_;
            }
        } catch (...) {
            clear();
            throw;
        }
    }

    RingBuffer& operator=(const RingBuffer& other) {
        if (this != &other) {
            RingBuffer tmp(other);  // may throw: *this untouched
            clear();
            for (std::size_t i = 0; i < tmp.size_; ++i) {
                ::new (raw(i)) T(std::move(tmp[i]));
                ++size_;
            }
        }
        return *this;
    }

    ~RingBuffer() { clear(); }

    // Append at the back. Returns false (and does nothing) if the ring is full.
    bool push(const T& v) { return emplace(v); }
    bool push(T&& v) { return emplace(std::move(v)); }

    template <class... Args>
    bool emplace(Args&&... args) {
        if (size_ == N) return false;
        ::new (raw(size_)) T(std::forward<Args>(args)...);
        ++size_;
        return true;
    }

    // Append at the back; if the ring is full, the oldest element is removed first.
    void push_overwrite(T v) {
        if (size_ == N) drop_front();
        ::new (raw(size_)) T(std::move(v));
        ++size_;
    }

    // Remove and return the oldest element (std::nullopt if empty).
    std::optional<T> pop() {
        if (size_ == 0) return std::nullopt;
        std::optional<T> out(std::move(*ptr(0)));
        drop_front();
        return out;
    }

    // Oldest / newest element. Throw std::out_of_range if the ring is empty.
    T& front() { check_nonempty(); return *ptr(0); }
    const T& front() const { check_nonempty(); return *ptr(0); }
    T& back() { check_nonempty(); return *ptr(size_ - 1); }
    const T& back() const { check_nonempty(); return *ptr(size_ - 1); }

    // Element i (0 = oldest). at() throws std::out_of_range if i >= size(); operator[] is unchecked.
    T& at(std::size_t i) { check_index(i); return *ptr(i); }
    const T& at(std::size_t i) const { check_index(i); return *ptr(i); }
    T& operator[](std::size_t i) noexcept { return *ptr(i); }
    const T& operator[](std::size_t i) const noexcept { return *ptr(i); }

    std::size_t size() const noexcept { return size_; }
    static constexpr std::size_t capacity() noexcept { return N; }
    bool empty() const noexcept { return size_ == 0; }
    bool full() const noexcept { return size_ == N; }

    void clear() noexcept {
        while (size_ > 0) drop_front();
        head_ = 0;
    }

private:
    void drop_front() noexcept {
        ptr(0)->~T();
        head_ = (head_ + 1) % N;
        --size_;
    }
    void check_nonempty() const {
        if (size_ == 0) throw std::out_of_range("RingBuffer: empty");
    }
    void check_index(std::size_t i) const {
        if (i >= size_) throw std::out_of_range("RingBuffer: index out of range");
    }
    void* raw(std::size_t i) noexcept { return buf_ + ((head_ + i) % N) * sizeof(T); }
    T* ptr(std::size_t i) noexcept { return std::launder(reinterpret_cast<T*>(raw(i))); }
    const T* ptr(std::size_t i) const noexcept {
        return std::launder(reinterpret_cast<const T*>(buf_ + ((head_ + i) % N) * sizeof(T)));
    }

    alignas(T) std::byte buf_[N * sizeof(T)];
    std::size_t head_ = 0;
    std::size_t size_ = 0;
};

}  // namespace orbit
