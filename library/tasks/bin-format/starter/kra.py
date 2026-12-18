"""KRA (Kestrel Record Archive) library and command-line tool. See FORMAT.md and TASK.md.

Work in progress: the primitives below were started but are incomplete and not fully correct;
the reader, the writer and the CLI commands are still missing.
"""
import json
import struct
import sys
import zlib

MAGIC = b"\x89KRA"
END_MAGIC = b"KEND"

EXIT_CODES = {
    "not found": 1, "usage": 2, "bad magic": 3, "unsupported version": 4, "truncated": 5,
    "bad crc": 6, "bad varint": 7, "offset out of range": 8, "unknown record type": 9,
    "corrupt": 10, "bad input": 11, "io": 12,
}


class KraError(Exception):
    def __init__(self, kind, detail=""):
        super().__init__(f"{kind}: {detail}")
        self.kind = kind
        self.detail = detail


# ---------------------------------------------------------------- primitives

def uvarint_encode(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def uvarint_decode(buf, pos, end):
    """Decode a uvarint from buf[pos:end]; return (value, new_pos)."""
    value = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        value |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return value, pos


def zigzag_encode(n):
    return (n << 1) ^ (n >> 63)


def zigzag_decode(u):
    return (u >> 1) ^ (u & 1)


def crc32(data):
    return zlib.crc32(data)


def klz_compress(data):
    raise NotImplementedError


def klz_decompress(data, raw_len):
    out = bytearray()
    i = 0
    while i < len(data):
        c = data[i]
        i += 1
        if c < 0x80:
            out += data[i:i + c]
            i += c
        else:
            length = (c & 0x7F) + 4
            dist = struct.unpack(">H", data[i:i + 2])[0]
            i += 2
            out += out[len(out) - dist:len(out) - dist + length]
    return bytes(out)


# ---------------------------------------------------------------- reader (started)

def read_header(data):
    if data[:4] != MAGIC:
        raise KraError("bad magic", "not a KRA file")
    version, flags = struct.unpack("<HH", data[4:8])
    return version, flags


# ---------------------------------------------------------------- CLI

USAGE = ("usage: kra.py pack INPUT.jsonl OUTPUT.kra [--codec raw|lz] | unpack ARCHIVE | list ARCHIVE | "
         "verify ARCHIVE | cat ARCHIVE CHUNK INDEX")


def main(argv):
    if not argv:
        raise KraError("usage", USAGE)
    cmd = argv[0]
    if cmd in ("pack", "unpack", "list", "verify", "cat"):
        raise NotImplementedError(cmd)
    raise KraError("usage", USAGE)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KraError as e:
        sys.stderr.write(f"error: {e.kind}: {e.detail}\n")
        sys.exit(EXIT_CODES[e.kind])
