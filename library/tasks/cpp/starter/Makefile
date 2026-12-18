# orbit: `make` builds build/liborbit.a, `make test` builds and runs the visible tests.
CXX      ?= g++
CXXFLAGS ?= -std=c++20 -O2 -g -Wall -Wextra -Werror
CXXFLAGS += -pthread
CPPFLAGS += -Iinclude
LDFLAGS  += -pthread

SRCS := $(wildcard src/*.cpp)
OBJS := $(SRCS:src/%.cpp=build/%.o)
HDRS := $(wildcard include/orbit/*.hpp)

.PHONY: all test clean

all: build/liborbit.a

build:
	mkdir -p build

build/%.o: src/%.cpp $(HDRS) | build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@

build/liborbit.a: $(OBJS)
	ar rcs $@ $^

build/test_basic: tests/test_basic.cpp tests/check.hpp $(HDRS) build/liborbit.a
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) $< build/liborbit.a $(LDFLAGS) -o $@

test: build/test_basic
	./build/test_basic

clean:
	rm -rf build
