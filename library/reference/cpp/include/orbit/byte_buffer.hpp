// orbit: small building blocks for an event-processing service.
#pragma once

#include <cstddef>
#include <string_view>

namespace orbit {

// A growable, contiguous byte buffer with value semantics.
//
// Contract:
//   * Copying makes an independent deep copy (copy construction and copy assignment,
//     including self-assignment).
//   * Moving never throws and never copies the bytes: the target takes over the storage
//     (data() pointer) and the moved-from buffer is left empty (size() == 0) and usable.
//   * append() accepts any byte range, including a range that points into this buffer itself.
class ByteBuffer {
public:
    ByteBuffer() noexcept = default;
    explicit ByteBuffer(std::string_view s);
    ByteBuffer(const ByteBuffer& other);
    ByteBuffer(ByteBuffer&& other) noexcept;
    ByteBuffer& operator=(const ByteBuffer& other);
    ByteBuffer& operator=(ByteBuffer&& other) noexcept;
    ~ByteBuffer();

    void append(const char* data, std::size_t n);
    void append(std::string_view s) { append(s.data(), s.size()); }

    // Make sure capacity() >= n (never shrinks).
    void reserve(std::size_t n);

    // Remove the first n bytes. Throws std::out_of_range if n > size().
    void consume(std::size_t n);

    void clear() noexcept { size_ = 0; }

    std::size_t size() const noexcept { return size_; }
    std::size_t capacity() const noexcept { return cap_; }
    bool empty() const noexcept { return size_ == 0; }
    const char* data() const noexcept { return data_; }
    std::string_view view() const noexcept { return size_ ? std::string_view(data_, size_) : std::string_view(); }

    // Byte at index i. Throws std::out_of_range if i >= size().
    char at(std::size_t i) const;

    friend bool operator==(const ByteBuffer& a, const ByteBuffer& b) noexcept { return a.view() == b.view(); }

private:
    char* data_ = nullptr;
    std::size_t size_ = 0;
    std::size_t cap_ = 0;
};

}  // namespace orbit
