# KRA — Kestrel Record Archive, format versions 1 and 2

A KRA file stores an ordered list of named **chunks**; each chunk holds an ordered list of typed
**records**. This document is the complete specification. Writers always produce **version 2**;
readers must accept **version 1 and version 2**.

Notation: `u8`, `u16`, `u32`, `u64` are unsigned fixed-width integers; **LE** = little-endian, **BE** =
big-endian. The byte order of every fixed-width field is given explicitly — they are mixed on purpose.
Offsets are absolute byte offsets from the start of the file. `align8(x)` is `x` rounded up to the
next multiple of 8 (`align8(16) = 16`, `align8(17) = 24`).

## 1. Primitive encodings

### 1.1 uvarint (unsigned LEB128)

An unsigned integer `0 <= n < 2**64` is written 7 bits at a time, least significant group first. Each
byte carries 7 value bits (`b & 0x7F`); the high bit `0x80` is set on every byte except the last.
Encoders always use the shortest form.

    0 -> 00     1 -> 01     127 -> 7F     128 -> 80 01     300 -> AC 02     16384 -> 80 80 01
    2**64-1 -> FF FF FF FF FF FF FF FF FF 01   (10 bytes)

A decoder reads byte by byte and fails with:

- **truncated** if the region it reads from (see section 4) ends before the final byte (a byte without
  `0x80`) was read;
- **bad varint** if the 10th byte has the `0x80` bit set or is greater than `0x01` (value would need more
  than 64 bits or more than 10 bytes);
- **bad varint** if the encoding is overlong: a varint of 2 or more bytes whose final byte is `0x00`
  (for example `80 00` or `FF 00`).

These checks happen in reading order: the byte that is about to be read past the region end gives
*truncated*; a 10th byte that is bad gives *bad varint* as soon as it is read.

### 1.2 svarint (zigzag)

A signed integer `-2**63 <= n < 2**63` is mapped to unsigned with zigzag and written as a uvarint:
`u = (n << 1) ^ (n >> 63)` (arithmetic shift), i.e. `0 -> 0, -1 -> 1, 1 -> 2, -2 -> 3, 2 -> 4, ...`.
Decoding: `n = (u >> 1) ^ -(u & 1)`. Every uvarint value decodes to a valid svarint.

### 1.3 CRC-32

CRC-32 as used by zlib/PNG/Ethernet: reflected polynomial `0xEDB88320` (normal form `0x04C11DB7`),
initial value `0xFFFFFFFF`, input and output reflected, final XOR `0xFFFFFFFF`.
`CRC-32(b"123456789") = 0xCBF43926`. Python's `zlib.crc32(data)` computes exactly this and may be used.

## 2. File layout

    +--------------------+  offset 0
    | header (8 bytes)   |
    +--------------------+  offset 8
    | chunk 0            |  (v2: each chunk starts at a multiple of 8, zero padding between)
    | chunk 1            |
    | ...                |
    +--------------------+  index offset  (v2: multiple of 8)
    | index              |
    +--------------------+  file size - 12
    | trailer (12 bytes) |
    +--------------------+  file size

### 2.1 Header (8 bytes, both versions)

| offset | size | field   | encoding                                      |
|-------:|-----:|---------|-----------------------------------------------|
| 0      | 4    | magic   | bytes `89 4B 52 41` (`\x89KRA`)               |
| 4      | 2    | version | u16 **BE**: `1` or `2`                        |
| 6      | 2    | flags   | u16 **LE**                                    |

Flags: bit 0 (`0x0001`) = "COMPRESSED": at least one chunk uses codec 1. All other bits must be 0.
In version 1 the whole flags field must be 0.

### 2.2 Trailer (12 bytes, both versions; the last 12 bytes of the file)

| size | field        | encoding               |
|-----:|--------------|------------------------|
| 8    | index offset | u64 **LE**             |
| 4    | end magic    | bytes `4B 45 4E 44` (`KEND`) |

### 2.3 Chunks

**Version 2** chunk = 12-byte chunk header + `stored_len` payload bytes:

| size | field       | encoding                                         |
|-----:|-------------|--------------------------------------------------|
| 2    | tag         | bytes `43 48` (`CH`)                             |
| 1    | codec       | u8: `0` = raw (stored as is), `1` = KLZ (section 5) |
| 1    | reserved    | u8, must be `0`                                  |
| 4    | stored_len  | u32 **LE**: number of payload bytes that follow  |
| 4    | raw_len     | u32 **LE**: payload size after decompression     |

For codec 0, `stored_len` must equal `raw_len`.

**Version 1** chunk = 6-byte chunk header + payload (always raw, no codec):

| size | field      | encoding                 |
|-----:|------------|--------------------------|
| 2    | tag        | bytes `43 48` (`CH`)     |
| 4    | stored_len | u32 **LE**               |

**Placement.** Chunks are stored back to back in index order. Let `E(0) = 8`. Chunk `k` starts at
`E(k)`; it ends at `end(k) = E(k) + header size + stored_len`.

- v2: `E(k+1) = align8(end(k))`; the gap bytes between `end(k)` and `E(k+1)` are padding and must be
  `0x00`. The index starts at `align8(end(last chunk))` (or at 8 if there are no chunks). The bytes
  between the end of the last chunk and the index are padding as well (must be `0x00`).
- v1: no padding: `E(k+1) = end(k)` and the index starts right at `end(last chunk)` (or 8).

So the whole layout is determined by the chunk sizes; the offsets stored in the index must match it.

### 2.4 Chunk payload (after decompression)

    uvarint record_count
    record * record_count

The payload must contain exactly `record_count` records and nothing after them.

### 2.5 Index

The index runs from the index offset to `file size - 12` (the trailer start).

    "IX"                 2 bytes, 49 58
    uvarint chunk_count
    entry * chunk_count

**v2 entry:**

| field        | encoding                                                  |
|--------------|-----------------------------------------------------------|
| name         | uvarint byte length + that many bytes of UTF-8            |
| offset       | uvarint: absolute file offset of the chunk header         |
| record_count | uvarint                                                   |
| crc          | u32 **BE**: CRC-32 of the chunk payload **after** decompression |

**v1 entry:**

| field        | encoding                                    |
|--------------|---------------------------------------------|
| name         | u16 **LE** byte length + bytes of UTF-8     |
| offset       | u32 **LE**                                  |
| record_count | u32 **LE**                                  |

(v1 has no CRC.) Chunk names are non-empty, valid UTF-8 and unique within a file. The index must end
exactly at the trailer: no bytes may follow the last entry.

## 3. Records

A record is one type byte followed by its body:

| type | name    | body (v2)                                                                 | in v1? |
|-----:|---------|---------------------------------------------------------------------------|--------|
| 0x00 | `nil`   | nothing                                                                   | yes |
| 0x01 | `bool`  | u8: `0x00` = false, `0x01` = true (any other value is corrupt)            | yes |
| 0x02 | `int`   | svarint                                                                   | yes |
| 0x03 | `float` | 8 bytes IEEE-754 binary64, **LE**                                          | yes |
| 0x04 | `str`   | uvarint byte length + UTF-8 bytes (must be valid UTF-8)                    | yes, but length is u16 **LE** |
| 0x05 | `bytes` | uvarint byte length + raw bytes                                            | yes, but length is u16 **LE** |
| 0x06 | `point` | ts u32 **LE**, sensor u16 **BE**, value svarint                            | no  |
| 0x07 | `list`  | uvarint item count + that many records (nested)                            | no  |

Any other type byte (and 0x06 / 0x07 in a version 1 file) is an **unknown record type**.

List nesting depth: a `list` record that is not inside another list has depth 1, a list inside it has
depth 2, and so on. A `list` record at depth 65 or more is **corrupt** (detected right after its type
byte, before its count is read). Writers reject such input.

## 4. Reading and validation

A reader validates the whole file and reports the **first** failure in this exact order. Each failure
has a *kind* (the bold names; the CLI turns them into exit codes, see TASK.md). A "region" is the byte
range a read is limited to: the whole file for the header, the index region
`[index offset, file size - 12)` for the index, the bytes before the index offset for chunk headers and
stored payloads, and the (decompressed) payload for records. Reading past the end of the current region
is **truncated** unless a rule below says otherwise.

**File level**

1. File shorter than 4 bytes, or the first 4 bytes are not the magic → **bad magic**.
2. File shorter than 8 bytes → **truncated**.
3. Version not 1 or 2 → **unsupported version**.
4. Flags invalid (v1: not 0; v2: any bit other than bit 0 set) → **corrupt**.
5. File shorter than 20 bytes, or the last 4 bytes are not `KEND` → **truncated**.
6. Index offset `< 8`, or `> file size - 12`, or (v2) not a multiple of 8 → **offset out of range**.

**Index** (region `[index offset, file size - 12)`)

7. Fewer than 2 bytes → **truncated**; first 2 bytes not `IX` → **corrupt**.
8. Read `chunk_count`, then the entries in order. For each entry, fields are read in the order of the
   table; varint problems → **bad varint**, running past the region → **truncated**. Right after a name
   is read: empty name, invalid UTF-8, or a name equal to an earlier one → **corrupt**.
9. Bytes left in the region after the last entry → **corrupt**.

**Chunks** (for k = 0, 1, ... in index order; `E` = the expected offset `E(k)` from section 2.3;
`H` = chunk header size, 12 for v2 and 6 for v1; `X` = index offset)

10. The entry's offset `!= E` → **offset out of range**.
11. `E + H > X` → **offset out of range**.
12. Tag not `CH` → **corrupt**.
13. (v2) reserved byte not 0, or codec not 0/1, or codec 1 while flag bit 0 is clear, or codec 0 with
    `stored_len != raw_len` → **corrupt** (checked in this order, all are *corrupt*).
14. `E + H + stored_len > X` → **offset out of range**.
15. (v2, codec 1) decompress (section 5); any decoding error → **corrupt**.
16. (v2) CRC-32 of the decompressed payload `!=` the entry's crc → **bad crc**.
17. Parse the payload: read `record_count` (varint rules apply); if it differs from the entry's
    `record_count` → **corrupt**. Then read the records in order, applying section 3 and section 1
    (**truncated**, **bad varint**, **unknown record type**, **corrupt** for a bad bool byte, invalid
    UTF-8 in a `str`, or list depth > 64 — whichever comes first in byte order).
    Bytes left in the payload after the last record → **corrupt**.
18. (v2) Padding bytes after the chunk (from `end(k)` up to `align8(end(k))`) not all zero → **corrupt**.

**After the last chunk**

19. The index offset is not where the index must start (section 2.3: `align8(end(last))` in v2,
    `end(last)` in v1, 8 if there are no chunks) → **offset out of range**.

A reader never crashes, never hangs and never allocates memory based on an unchecked length: a huge
length or count simply runs into **truncated**.

## 5. KLZ compression (codec 1, v2 only)

KLZ is a byte-oriented LZ77 variant. The compressed stream is a sequence of tokens; the first byte of
each token is a control byte `c`:

- `c` in `0x00..0x7F` — **literal run**: the next `c + 1` bytes (1..128) are copied to the output.
- `c` in `0x80..0xFF` — **match**: length `L = (c & 0x7F) + 4` (4..131), followed by a distance `D` as
  u16 **LE**. Copy `L` bytes, one at a time, from `D` bytes back in the output. `D` may be smaller than
  `L` (overlapping copy: `D = 1` repeats the last byte).

**Decoding** (against the chunk header's `raw_len`). Each of these is a decoding error (→ *corrupt*):
a literal run or a match's 2 distance bytes running past the end of the stored data; `D == 0`,
`D > 4096`, or `D` larger than the number of bytes output so far; the output growing beyond `raw_len`
(check after every token, so a corrupt stream can never expand without bound); and, after the last
token, an output length different from `raw_len`. An empty stored stream decodes to empty output.

**Encoding** must produce exactly this token stream (output is compared byte for byte):

    pos = 0, pending = empty list of literal bytes
    while pos < n:
        best_len = 0, best_dist = 0
        for D = 1, 2, ..., min(4096, pos):          # nearest candidate first
            L = number of positions i (0 <= i < 131, pos + i < n) with
                data[pos - D + i] == data[pos + i], counted from i = 0 until the first mismatch
            if L > best_len: best_len = L, best_dist = D   # strictly greater: ties keep the nearest
        if best_len >= 4:
            flush pending literals
            emit match token (best_len, best_dist); pos += best_len
        else:
            append data[pos] to pending; pos += 1
    flush pending literals

`data[pos - D + i]` refers to the uncompressed input itself, so matches may overlap the bytes being
encoded (exactly mirroring the overlapping copy of the decoder). "Flush pending literals" writes the
pending bytes as literal runs of 128 bytes each, in order, then one shorter run with the remainder
(if any), and clears the list. Note that pending literals are only flushed before a match and at the
end, never "early".

The loop above is the definition, not a required implementation; it is too slow as written for large
inputs (see TASK.md for the speed requirement). Any implementation that produces the same bytes is fine.

## 6. Writer rules (what `pack` produces)

- Version 2. Flags = `0x0001` if at least one chunk was stored with codec 1, else `0x0000`.
- Chunks in input order. Payload = `uvarint(record_count)` followed by the records; records are
  encoded with the v2 encodings of section 3 (shortest varints).
- Codec selection: with `--codec raw` every chunk uses codec 0. With `--codec lz` each payload is
  KLZ-compressed, and the chunk uses codec 1 **only if the compressed size is strictly smaller** than the
  raw payload; otherwise it is stored with codec 0.
- Zero padding to the next multiple of 8 after every chunk; the index at the next multiple of 8 after
  the last chunk (8 when there are no chunks); entries in chunk order with the shortest varints; the
  trailer directly after the index (no padding before the trailer).
