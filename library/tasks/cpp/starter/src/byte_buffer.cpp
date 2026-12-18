#include "orbit/byte_buffer.hpp"

#include <algorithm>
#include <cstring>
#include <stdexcept>

namespace orbit {

ByteBuffer::ByteBuffer(std::string_view s) {
    append(s);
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
    if (size_ + n > cap_) reserve(std::max(size_ + n, cap_ * 2));
    std::memcpy(data_ + size_, data, n);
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
