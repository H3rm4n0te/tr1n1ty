#include "orbit/byte_buffer.hpp"

#include <algorithm>
#include <cstring>
#include <stdexcept>
#include <utility>

namespace orbit {

ByteBuffer::ByteBuffer(std::string_view s) {
    append(s);
}

ByteBuffer::ByteBuffer(const ByteBuffer& other) {
    if (other.size_ > 0) {
        data_ = new char[other.size_];
        cap_ = other.size_;
        std::memcpy(data_, other.data_, other.size_);
        size_ = other.size_;
    }
}

ByteBuffer::ByteBuffer(ByteBuffer&& other) noexcept
    : data_(std::exchange(other.data_, nullptr)),
      size_(std::exchange(other.size_, 0)),
      cap_(std::exchange(other.cap_, 0)) {}

ByteBuffer& ByteBuffer::operator=(const ByteBuffer& other) {
    if (this != &other) {
        ByteBuffer tmp(other);
        *this = std::move(tmp);
    }
    return *this;
}

ByteBuffer& ByteBuffer::operator=(ByteBuffer&& other) noexcept {
    if (this != &other) {
        delete[] data_;
        data_ = std::exchange(other.data_, nullptr);
        size_ = std::exchange(other.size_, 0);
        cap_ = std::exchange(other.cap_, 0);
    }
    return *this;
}

ByteBuffer::~ByteBuffer() {
    delete[] data_;
}

void ByteBuffer::reserve(std::size_t n) {
    if (n <= cap_) return;
    char* p = new char[n];
    if (size_ > 0) std::memcpy(p, data_, size_);
    delete[] data_;
    data_ = p;
    cap_ = n;
}

void ByteBuffer::append(const char* data, std::size_t n) {
    if (n == 0) return;
    if (size_ + n > cap_) {
        // The source may point into our own storage: copy it before freeing the old block.
        std::size_t ncap = std::max(size_ + n, cap_ * 2);
        char* p = new char[ncap];
        if (size_ > 0) std::memcpy(p, data_, size_);
        std::memcpy(p + size_, data, n);
        delete[] data_;
        data_ = p;
        cap_ = ncap;
    } else {
        std::memmove(data_ + size_, data, n);
    }
    size_ += n;
}

void ByteBuffer::consume(std::size_t n) {
    if (n > size_) throw std::out_of_range("ByteBuffer::consume: n > size()");
    if (n == 0) return;
    if (n < size_) std::memmove(data_, data_ + n, size_ - n);
    size_ -= n;
}

char ByteBuffer::at(std::size_t i) const {
    if (i >= size_) throw std::out_of_range("ByteBuffer::at: index out of range");
    return data_[i];
}

}  // namespace orbit
