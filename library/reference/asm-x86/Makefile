# Cross build for x86-64 Linux on a non-x86 host. Tools (all on PATH):
#   x86_64-linux-gnu-as / -ld / -objdump / -nm   GNU binutils for x86-64
#   clang --target=x86_64-linux-gnu              C compiler for the (freestanding) tests
#   qemu-x86_64                                  user-mode emulator that runs the binaries
#
#   make          assemble asmlib.s and build build/test_visible
#   make test     build and run the visible tests under qemu
#   make disasm   disassemble asmlib.o
#   make nm       list the symbols of asmlib.o

AS      := x86_64-linux-gnu-as
LD_BIN  := $(shell command -v x86_64-linux-gnu-ld)
CC      := clang --target=x86_64-linux-gnu
CFLAGS  := -ffreestanding -fno-builtin -nostdlib -static -O2 -g -Wall -Wextra -I. -Itests
LDFLAGS := --ld-path=$(LD_BIN)

all: build/test_visible

build/asmlib.o: asmlib.s
	@mkdir -p build
	$(AS) --64 --noexecstack -g -o $@ $<

build/test_visible: tests/test_visible.c tests/rt.c tests/rt.h asmlib.h build/asmlib.o
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ tests/test_visible.c tests/rt.c build/asmlib.o

test: build/test_visible
	./run build/test_visible

disasm: build/asmlib.o
	x86_64-linux-gnu-objdump -d -M intel $<

nm: build/asmlib.o
	x86_64-linux-gnu-nm $<

clean:
	rm -rf build

.PHONY: all test disasm nm clean
