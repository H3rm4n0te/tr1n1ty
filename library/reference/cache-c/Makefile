CC      ?= gcc
CFLAGS  ?= -std=c11 -O2 -g -Wall -Wextra
CFLAGS  += -D_POSIX_C_SOURCE=200809L -pthread
LDFLAGS += -pthread

SRCS := $(wildcard src/*.c)
OBJS := $(SRCS:src/%.c=build/%.o)
TESTS := build/test_basic build/test_threads

.PHONY: all test clean

all: build/libkvcache.a

build:
	mkdir -p build

build/%.o: src/%.c src/*.h | build
	$(CC) $(CFLAGS) -c $< -o $@

build/libkvcache.a: $(OBJS)
	ar rcs $@ $^

build/test_%: tests/test_%.c tests/minitest.h build/libkvcache.a
	$(CC) $(CFLAGS) $< build/libkvcache.a $(LDFLAGS) -o $@

test: $(TESTS)
	./build/test_basic
	./build/test_threads

clean:
	rm -rf build
