# make         assemble funcs.S and build the visible tests
# make test    run the visible tests
# make check   check funcs.S against the hand-written-assembly rules in TASK.md
CC      = gcc
CFLAGS  = -std=c11 -O1 -g -Wall -Wextra

all: build/test_visible

build/funcs.o: funcs.S
	@mkdir -p build
	$(CC) -c -Wa,--fatal-warnings -o $@ funcs.S

build/test_visible: tests/test_visible.c build/funcs.o asmlib.h
	$(CC) $(CFLAGS) -I. -o $@ tests/test_visible.c build/funcs.o -Wl,--no-undefined

test: build/test_visible
	./build/test_visible

check:
	python3 tools/checkasm.py funcs.S

clean:
	rm -rf build

.PHONY: all test check clean
