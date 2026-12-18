"""KRA (Kestrel Record Archive) library and command-line tool. See FORMAT.md and TASK.md."""
import json
import math
import os
import struct
import sys
import tempfile
import zlib

MAGIC = b"\x89KRA"
END_MAGIC = b"KEND"
WINDOW = 4096
MIN_MATCH, MAX_MATCH = 4, 131
MAX_DEPTH = 64
INT_MIN, INT_MAX = -(1 << 63), (1 << 63) - 1

EXIT_CODES = {
    "not found": 1, "usage": 2, "bad magic": 3, "unsupported version": 4, "truncated": 5,
    "bad crc": 6, "bad varint": 7, "offset out of range": 8, "unknown record type": 9,
    "corrupt": 10, "bad input": 11, "io": 12,
}

TYPE_CODES = {"nil": 0, "bool": 1, "int": 2, "float": 3, "str": 4, "bytes": 5, "point": 6, "list": 7}
TYPE_NAMES = {v: k for k, v in TYPE_CODES.items()}


class KraError(Exception):
    def __init__(self, kind, detail=""):
        super().__init__(f"{kind}: {detail}")
        self.kind = kind
        self.detail = detail


# ---------------------------------------------------------------- primitives

def uvarint_encode(n):
    if n < 0 or n >= 1 << 64:
        raise ValueError("uvarint out of range")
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
    i = 0
    while True:
        if pos >= end:
            raise KraError("truncated", "varint runs past end of region")
        b = buf[pos]
        pos += 1
        i += 1
        if i == 10 and b > 0x01:
            raise KraError("bad varint", "varint longer than 64 bits")
        value |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            if i > 1 and b == 0:
                raise KraError("bad varint", "overlong varint")
            return value, pos


def zigzag_encode(n):
    return ((n << 1) ^ (n >> 63)) & 0xFFFFFFFFFFFFFFFF


def zigzag_decode(u):
    return (u >> 1) ^ -(u & 1)


def crc32(data):
    return zlib.crc32(data) & 0xFFFFFFFF


# ---------------------------------------------------------------- KLZ

def klz_compress(data):
    data = bytes(data)
    n = len(data)
    out = bytearray()
    pending_start = 0  # literals are data[pending_start:pos]
    chains = {}
    pos = 0

    def flush(end):
        s = pending_start
        while s < end:
            k = min(128, end - s)
            out.append(k - 1)
            out.extend(data[s:s + k])
            s += k

    def insert(p):
        if p + 4 <= n:
            key = data[p:p + 4]
            lst = chains.get(key)
            if lst is None:
                chains[key] = [p]
            else:
                lst.append(p)

    while pos < n:
        best_len, best_dist = 0, 0
        if pos + MIN_MATCH <= n:
            lst = chains.get(data[pos:pos + 4])
            if lst:
                limit = min(MAX_MATCH, n - pos)
                lo = pos - WINDOW
                for j in range(len(lst) - 1, -1, -1):
                    src = lst[j]
                    if src < lo:
                        break
                    if best_len and data[src + best_len] != data[pos + best_len]:
                        continue  # cannot beat best_len (best_len < limit here)
                    L = 4
                    while L < limit and data[src + L] == data[pos + L]:
                        L += 1
                    if L > best_len:
                        best_len, best_dist = L, pos - src
                        if L == limit:
                            break
                if len(lst) > 4 * WINDOW:  # trim old positions (never needed again)
                    k = 0
                    while k < len(lst) and lst[k] < lo:
                        k += 1
                    del lst[:k]
        if best_len >= MIN_MATCH:
            flush(pos)
            out.append(0x80 | (best_len - 4))
            out += struct.pack("<H", best_dist)
            for p in range(pos, pos + best_len):
                insert(p)
            pos += best_len
            pending_start = pos
        else:
            insert(pos)
            pos += 1
    flush(n)
    return bytes(out)


def klz_decompress(data, raw_len):
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        c = data[i]
        i += 1
        if c < 0x80:
            k = c + 1
            if i + k > n:
                raise KraError("corrupt", "KLZ literal run past end of data")
            out += data[i:i + k]
            i += k
        else:
            L = (c & 0x7F) + 4
            if i + 2 > n:
                raise KraError("corrupt", "KLZ match distance past end of data")
            d = data[i] | (data[i + 1] << 8)
            i += 2
            if d == 0 or d > WINDOW or d > len(out):
                raise KraError("corrupt", f"KLZ bad distance {d}")
            if d >= L:
                s = len(out) - d
                out += out[s:s + L]
            else:
                pat = out[-d:]
                out += (pat * (L // d + 1))[:L]
        if len(out) > raw_len:
            raise KraError("corrupt", "KLZ output larger than raw_len")
    if len(out) != raw_len:
        raise KraError("corrupt", f"KLZ output {len(out)} bytes, raw_len {raw_len}")
    return bytes(out)


# ---------------------------------------------------------------- record encoding

def _bad(lineno, msg):
    return KraError("bad input", f"line {lineno}: {msg}")


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def encode_record(rec, out, lineno, depth=0):
    if not isinstance(rec, dict):
        raise _bad(lineno, "record must be an object")
    t = rec.get("t")
    if t not in TYPE_CODES:
        raise _bad(lineno, f"unknown record type {t!r}")
    keys = set(rec)
    want = {"nil": {"t"}, "point": {"t", "ts", "sensor", "v"}}.get(t, {"t", "v"})
    if keys != want:
        raise _bad(lineno, f"{t} record needs keys {sorted(want)}")
    out.append(TYPE_CODES[t])
    v = rec.get("v")
    if t == "nil":
        pass
    elif t == "bool":
        if not isinstance(v, bool):
            raise _bad(lineno, "bool value must be true or false")
        out.append(1 if v else 0)
    elif t == "int":
        if not _is_int(v) or not INT_MIN <= v <= INT_MAX:
            raise _bad(lineno, "int value must be a 64-bit integer")
        out += uvarint_encode(zigzag_encode(v))
    elif t == "float":
        if not (_is_int(v) or isinstance(v, float)):
            raise _bad(lineno, "float value must be a number")
        try:
            f = float(v)
        except OverflowError:
            raise _bad(lineno, "float out of range")
        if not math.isfinite(f):
            raise _bad(lineno, "float must be finite")
        out += struct.pack("<d", f)
    elif t == "str":
        if not isinstance(v, str):
            raise _bad(lineno, "str value must be a string")
        try:
            b = v.encode("utf-8")
        except UnicodeEncodeError:
            raise _bad(lineno, "string is not valid Unicode")
        out += uvarint_encode(len(b))
        out += b
    elif t == "bytes":
        if not isinstance(v, str) or len(v) % 2 or any(ch not in "0123456789abcdefABCDEF" for ch in v):
            raise _bad(lineno, "bytes value must be an even-length hex string")
        b = bytes.fromhex(v)
        out += uvarint_encode(len(b))
        out += b
    elif t == "point":
        ts, sensor = rec["ts"], rec["sensor"]
        if not _is_int(ts) or not 0 <= ts <= 0xFFFFFFFF:
            raise _bad(lineno, "point ts must be 0..4294967295")
        if not _is_int(sensor) or not 0 <= sensor <= 0xFFFF:
            raise _bad(lineno, "point sensor must be 0..65535")
        if not _is_int(v) or not INT_MIN <= v <= INT_MAX:
            raise _bad(lineno, "point v must be a 64-bit integer")
        out += struct.pack("<I", ts) + struct.pack(">H", sensor)
        out += uvarint_encode(zigzag_encode(v))
    elif t == "list":
        if not isinstance(v, list):
            raise _bad(lineno, "list value must be an array")
        if depth + 1 > MAX_DEPTH:
            raise _bad(lineno, "list nesting deeper than 64")
        out += uvarint_encode(len(v))
        for item in v:
            encode_record(item, out, lineno, depth + 1)


# ---------------------------------------------------------------- record decoding

class Payload:
    __slots__ = ("buf", "pos", "end", "version")

    def __init__(self, buf, version):
        self.buf, self.pos, self.end, self.version = buf, 0, len(buf), version

    def take(self, k, what):
        if self.pos + k > self.end:
            raise KraError("truncated", f"{what} runs past end of chunk payload")
        s = self.pos
        self.pos += k
        return self.buf[s:self.pos]

    def uvar(self):
        v, self.pos = uvarint_decode(self.buf, self.pos, self.end)
        return v


def decode_record(p, depth=0, build=True):
    if p.pos >= p.end:
        raise KraError("truncated", "record type runs past end of chunk payload")
    t = p.buf[p.pos]
    p.pos += 1
    v1 = p.version == 1
    if t == 0:
        return {"t": "nil"} if build else None
    if t == 1:
        b = p.take(1, "bool")[0]
        if b > 1:
            raise KraError("corrupt", f"bool byte {b:#04x}")
        return {"t": "bool", "v": b == 1} if build else None
    if t == 2:
        u = p.uvar()
        return {"t": "int", "v": zigzag_decode(u)} if build else None
    if t == 3:
        b = p.take(8, "float")
        return {"t": "float", "v": struct.unpack("<d", b)[0]} if build else None
    if t in (4, 5):
        n = struct.unpack("<H", p.take(2, "length"))[0] if v1 else p.uvar()
        b = p.take(n, "string")
        if t == 4:
            try:
                s = bytes(b).decode("utf-8")
            except UnicodeDecodeError:
                raise KraError("corrupt", "invalid UTF-8 in str record")
            return {"t": "str", "v": s} if build else None
        return {"t": "bytes", "v": bytes(b).hex()} if build else None
    if t == 6 and not v1:
        b = p.take(6, "point")
        ts = struct.unpack("<I", b[:4])[0]
        sensor = struct.unpack(">H", b[4:6])[0]
        val = zigzag_decode(p.uvar())
        return {"t": "point", "ts": ts, "sensor": sensor, "v": val} if build else None
    if t == 7 and not v1:
        if depth + 1 > MAX_DEPTH:
            raise KraError("corrupt", "list nesting deeper than 64")
        n = p.uvar()
        items = [] if build else None
        for _ in range(n):
            r = decode_record(p, depth + 1, build)
            if build:
                items.append(r)
        return {"t": "list", "v": items} if build else None
    raise KraError("unknown record type", f"type byte {t:#04x}")


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- reading

class Chunk:
    __slots__ = ("name", "offset", "count", "crc", "codec", "stored", "raw", "data_start")


class Archive:
    """Validated view of a KRA file (whole file kept as bytes; records decoded on demand per chunk)."""

    def __init__(self, data):
        self.data = data
        self.chunks = []
        self._validate()

    @classmethod
    def open(cls, path):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            raise KraError("io", f"cannot read {path}: {e.strerror}")
        return cls(data)

    def _validate(self):
        d = self.data
        size = len(d)
        if size < 4 or d[:4] != MAGIC:
            raise KraError("bad magic", "not a KRA file")
        if size < 8:
            raise KraError("truncated", "header incomplete")
        ver = struct.unpack(">H", d[4:6])[0]
        if ver not in (1, 2):
            raise KraError("unsupported version", f"version {ver}")
        self.version = ver
        flags = struct.unpack("<H", d[6:8])[0]
        if (ver == 1 and flags) or (ver == 2 and flags & ~1):
            raise KraError("corrupt", f"bad flags {flags:#06x}")
        self.flags = flags
        if size < 20 or d[-4:] != END_MAGIC:
            raise KraError("truncated", "missing trailer")
        X = struct.unpack("<Q", d[size - 12:size - 4])[0]
        if X < 8 or X > size - 12 or (ver == 2 and X % 8):
            raise KraError("offset out of range", f"index offset {X}")
        self.index_offset = X
        # index
        end = size - 12
        if end - X < 2:
            raise KraError("truncated", "index header")
        if d[X:X + 2] != b"IX":
            raise KraError("corrupt", "bad index magic")
        pos = X + 2
        count, pos = uvarint_decode(d, pos, end)
        names = set()
        for _ in range(count):
            c = Chunk()
            if ver == 2:
                nlen, pos = uvarint_decode(d, pos, end)
            else:
                if pos + 2 > end:
                    raise KraError("truncated", "index entry")
                nlen = struct.unpack("<H", d[pos:pos + 2])[0]
                pos += 2
            if pos + nlen > end:
                raise KraError("truncated", "chunk name")
            raw_name = d[pos:pos + nlen]
            pos += nlen
            try:
                name = raw_name.decode("utf-8")
            except UnicodeDecodeError:
                raise KraError("corrupt", "chunk name is not UTF-8")
            if not name or name in names:
                raise KraError("corrupt", f"empty or duplicate chunk name {name!r}")
            names.add(name)
            c.name = name
            if ver == 2:
                c.offset, pos = uvarint_decode(d, pos, end)
                c.count, pos = uvarint_decode(d, pos, end)
                if pos + 4 > end:
                    raise KraError("truncated", "index entry crc")
                c.crc = struct.unpack(">I", d[pos:pos + 4])[0]
                pos += 4
            else:
                if pos + 8 > end:
                    raise KraError("truncated", "index entry")
                c.offset, c.count = struct.unpack("<II", d[pos:pos + 8])
                c.crc = None
                pos += 8
            self.chunks.append(c)
        if pos != end:
            raise KraError("corrupt", "bytes after last index entry")
        # chunks
        E = 8
        H = 12 if ver == 2 else 6
        for c in self.chunks:
            if c.offset != E:
                raise KraError("offset out of range", f"chunk {c.name!r} offset {c.offset}, expected {E}")
            if E + H > X:
                raise KraError("offset out of range", f"chunk {c.name!r} header past index")
            if d[E:E + 2] != b"CH":
                raise KraError("corrupt", f"chunk {c.name!r} bad tag")
            if ver == 2:
                codec, reserved = d[E + 2], d[E + 3]
                stored, raw = struct.unpack("<II", d[E + 4:E + 12])
                if reserved:
                    raise KraError("corrupt", "reserved byte not zero")
                if codec not in (0, 1):
                    raise KraError("corrupt", f"unknown codec {codec}")
                if codec == 1 and not flags & 1:
                    raise KraError("corrupt", "codec 1 but COMPRESSED flag clear")
                if codec == 0 and stored != raw:
                    raise KraError("corrupt", "raw chunk with stored_len != raw_len")
            else:
                codec = 0
                stored = raw = struct.unpack("<I", d[E + 2:E + 6])[0]
            if E + H + stored > X:
                raise KraError("offset out of range", f"chunk {c.name!r} payload past index")
            c.codec, c.stored, c.raw, c.data_start = codec, stored, raw, E + H
            payload = self.payload(c)
            if ver == 2 and crc32(payload) != c.crc:
                raise KraError("bad crc", f"chunk {c.name!r}")
            for _ in self.records(c, payload, build=False):
                pass
            cend = E + H + stored
            E = (cend + 7) & ~7 if ver == 2 else cend
            if ver == 2 and any(d[cend:E]):
                raise KraError("corrupt", f"non-zero padding after chunk {c.name!r}")
        if X != E:
            raise KraError("offset out of range", f"index offset {X}, expected {E}")

    def payload(self, c):
        s = self.data[c.data_start:c.data_start + c.stored]
        if c.codec == 1:
            return klz_decompress(s, c.raw)
        return s

    def records(self, c, payload=None, build=True):
        p = Payload(self.payload(c) if payload is None else payload, self.version)
        n = p.uvar()
        if n != c.count:
            raise KraError("corrupt", f"chunk {c.name!r} record count {n}, index says {c.count}")
        for _ in range(n):
            yield decode_record(p, 0, build)
        if p.pos != p.end:
            raise KraError("corrupt", f"bytes after last record in chunk {c.name!r}")


# ---------------------------------------------------------------- writing

def write_archive(in_path, out_path, codec):
    try:
        fin = open(in_path, "rb")
    except OSError as e:
        raise KraError("io", f"cannot read {in_path}: {e.strerror}")
    out_dir = os.path.dirname(os.path.abspath(out_path))
    try:
        fd, tmp = tempfile.mkstemp(prefix=".kra-", dir=out_dir)
    except OSError as e:
        fin.close()
        raise KraError("io", f"cannot write {out_path}: {e.strerror}")
    ok = False
    try:
        with fin, os.fdopen(fd, "wb") as fout:
            fout.write(MAGIC + struct.pack(">H", 2) + b"\0\0")
            state = {"pos": 8, "flags": 0}
            entries = []
            names = set()
            cur = None  # [name, bytearray records, count]

            def finish_chunk():
                name, body, cnt = cur
                payload = uvarint_encode(cnt) + bytes(body)
                codec_used, stored = 0, payload
                if codec == "lz":
                    z = klz_compress(payload)
                    if len(z) < len(payload):
                        codec_used, stored = 1, z
                        state["flags"] = 1
                hdr = b"CH" + bytes([codec_used, 0]) + struct.pack("<II", len(stored), len(payload))
                off = state["pos"]
                end = off + len(hdr) + len(stored)
                pad = (-end) % 8
                fout.write(hdr)
                fout.write(stored)
                fout.write(b"\0" * pad)
                state["pos"] = end + pad
                entries.append((name, off, cnt, crc32(payload)))

            for lineno, raw in enumerate(fin, 1):
                try:
                    line = raw.decode("utf-8")
                except UnicodeDecodeError:
                    raise _bad(lineno, "not valid UTF-8")
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except (ValueError, RecursionError):
                    raise _bad(lineno, "invalid JSON")
                if not isinstance(obj, dict):
                    raise _bad(lineno, "line must be a JSON object")
                if "chunk" in obj:
                    name = obj["chunk"]
                    if set(obj) != {"chunk"} or not isinstance(name, str) or not name:
                        raise _bad(lineno, "chunk line must be {\"chunk\": \"<non-empty name>\"}")
                    try:
                        name.encode("utf-8")
                    except UnicodeEncodeError:
                        raise _bad(lineno, "chunk name is not valid Unicode")
                    if name in names:
                        raise _bad(lineno, f"duplicate chunk name {name!r}")
                    names.add(name)
                    if cur is not None:
                        finish_chunk()
                    cur = [name, bytearray(), 0]
                    continue
                if cur is None:
                    raise _bad(lineno, "record before the first chunk line")
                try:
                    encode_record(obj, cur[1], lineno)
                except RecursionError:
                    raise _bad(lineno, "nesting too deep")
                cur[2] += 1
            if cur is not None:
                finish_chunk()
            idx = bytearray(b"IX") + uvarint_encode(len(entries))
            for name, off, cnt, crc in entries:
                nb = name.encode("utf-8")
                idx += uvarint_encode(len(nb)) + nb + uvarint_encode(off) + uvarint_encode(cnt)
                idx += struct.pack(">I", crc)
            fout.write(idx)
            fout.write(struct.pack("<Q", state["pos"]) + END_MAGIC)
            fout.seek(6)
            fout.write(struct.pack("<H", state["flags"]))
        umask = os.umask(0)
        os.umask(umask)
        os.chmod(tmp, 0o666 & ~umask)
        os.replace(tmp, out_path)
        ok = True
    except OSError as e:
        raise KraError("io", f"cannot write {out_path}: {e.strerror}")
    finally:
        if not ok:
            try:
                os.unlink(tmp)
            except OSError:
                pass


# ---------------------------------------------------------------- CLI

USAGE = ("usage: kra.py pack INPUT.jsonl OUTPUT.kra [--codec raw|lz] | unpack ARCHIVE | list ARCHIVE | "
         "verify ARCHIVE | cat ARCHIVE CHUNK INDEX")


def main(argv):
    out = sys.stdout
    if not argv:
        raise KraError("usage", USAGE)
    cmd, args = argv[0], argv[1:]
    if cmd == "pack":
        codec = "raw"
        if len(args) == 4 and args[2] == "--codec" and args[3] in ("raw", "lz"):
            codec = args[3]
        elif len(args) != 2:
            raise KraError("usage", USAGE)
        write_archive(args[0], args[1], codec)
        return 0
    if cmd in ("unpack", "list", "verify"):
        if len(args) != 1:
            raise KraError("usage", USAGE)
        a = Archive.open(args[0])
        total = sum(c.count for c in a.chunks)
        if cmd == "verify":
            out.write(f"OK version={a.version} chunks={len(a.chunks)} records={total}\n")
        elif cmd == "list":
            lines = [f"version={a.version} chunks={len(a.chunks)} records={total}"]
            for k, c in enumerate(a.chunks):
                lines.append(f"chunk {k} name={dumps(c.name)} offset={c.offset} "
                             f"codec={'lz' if c.codec else 'raw'} stored={c.stored} raw={c.raw} records={c.count}")
            out.write("\n".join(lines) + "\n")
        else:
            w = out.write
            for c in a.chunks:
                w(dumps({"chunk": c.name}) + "\n")
                buf = []
                for r in a.records(c):
                    buf.append(dumps(r))
                if buf:
                    w("\n".join(buf) + "\n")
        return 0
    if cmd == "cat":
        if len(args) != 3 or not args[2].isascii() or not args[2].isdigit():
            raise KraError("usage", USAGE)
        idx = int(args[2])
        a = Archive.open(args[0])
        for c in a.chunks:
            if c.name == args[1]:
                if idx >= c.count:
                    raise KraError("not found", f"chunk {c.name!r} has {c.count} records")
                for k, r in enumerate(a.records(c)):
                    if k == idx:
                        out.write(dumps(r) + "\n")
                        return 0
        raise KraError("not found", f"no chunk named {args[1]!r}")
    raise KraError("usage", USAGE)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KraError as e:
        sys.stdout.flush()
        sys.stderr.write(f"error: {e.kind}: {e.detail}\n")
        sys.exit(EXIT_CODES[e.kind])
