# Task: a reader/writer for the KRA binary archive format

`FORMAT.md` specifies **KRA**, a binary container format (header, chunks with optional KLZ compression,
an index at the end of the file, CRC-32 checksums, varints, mixed byte orders, two format versions).
Read all of it carefully: every detail in it is tested, byte for byte.

Implement `kra.py` — a library module **and** a command-line tool — in **Python 3.12, standard library
only** (`zlib.crc32` is allowed for the CRC; do not shell out to other programs). `kra.py` currently is
a skeleton: the public functions exist, some are only partly written and contain bugs, the rest raise
`NotImplementedError`. You may add more `.py` modules next to it.

Tools: `python3` (3.12). Run the visible tests with `python3 -m unittest discover -s tests -v`.

## Command line

    python3 kra.py pack INPUT.jsonl OUTPUT.kra [--codec raw|lz]   # write a version 2 archive (default codec raw)
    python3 kra.py unpack ARCHIVE                                 # archive -> JSON Lines on stdout
    python3 kra.py list ARCHIVE                                   # chunk table
    python3 kra.py verify ARCHIVE                                 # full validation
    python3 kra.py cat ARCHIVE CHUNK INDEX                        # one record (INDEX is 0-based)

### JSON Lines format (input of `pack`, output of `unpack`)

One JSON object per line. `{"chunk": NAME}` starts a new chunk; every other line is one record of the
current chunk. Records:

    {"t":"nil"}
    {"t":"bool","v":true}
    {"t":"int","v":-5}                                   64-bit signed: -2**63 .. 2**63-1
    {"t":"float","v":1.5}                                any finite JSON number (an integer like 2 is accepted)
    {"t":"str","v":"text"}
    {"t":"bytes","v":"00ff"}                             hex; pack accepts upper/lower case, unpack writes lower case
    {"t":"point","ts":1700000000,"sensor":7,"v":-3}      ts 0..2**32-1, sensor 0..65535, v 64-bit signed
    {"t":"list","v":[ <records> ]}                       at most 64 nested lists (section 3 of FORMAT.md)

`unpack` writes exactly one line per chunk start and per record, in archive order, using
`json.dumps(obj, ensure_ascii=False, separators=(",", ":"))` with the keys in the order shown above
(floats are therefore always written with a fraction or exponent, e.g. `2.0`). The grader parses your
lines as JSON and compares values *and types* (an `int` record must give a JSON integer, a `float`
record a JSON float). `cat` prints the one record in the same form.

`pack` input rules — anything else is a **bad input** error:

- Lines that are empty or only whitespace are ignored. Every other line must be valid JSON (Python's
  `json.loads` is the reference) and a JSON object. Input must be UTF-8.
- A chunk line has exactly the key `chunk` with a non-empty string; chunk names must be unique.
- A record line has exactly the keys listed above for its `t` (any key order). Values must have the
  stated JSON type and range (booleans are not integers; `1.0` is not an integer; floats must be finite,
  so `NaN`/`Infinity` are rejected); `bytes` must be an even-length hex string; list nesting at most 64.
- A record line before the first chunk line is an error. An input with no lines gives an archive with
  no chunks. Chunk payloads are encoded and compressed as described in FORMAT.md section 6.
- On any error `pack` must leave no `OUTPUT.kra` behind (do not create it, or remove it), and it must
  not leave a partially written one either.

### Output of `list` and `verify`

    $ python3 kra.py list samples/data.kra
    version=2 chunks=2 records=5
    chunk 0 name="temps" offset=8 codec=raw stored=22 raw=22 records=3
    chunk 1 name="log ☕" offset=48 codec=lz stored=28 raw=69 records=2
    $ python3 kra.py verify samples/data.kra
    OK version=2 chunks=2 records=5

`name` is `json.dumps(name, ensure_ascii=False)`; `codec` is `raw` or `lz`; `offset`, `stored`, `raw`
are the chunk's header offset, `stored_len` and `raw_len` (for version 1 files: `codec=raw` and
`raw` = `stored`). These lines must match exactly.

### Errors and exit codes

Every command that reads an archive (`unpack`, `list`, `verify`, `cat`) first validates the **whole**
archive as in FORMAT.md section 4 and reports the first failure. On any error: write **nothing** to
stdout, write exactly one line `error: KIND: DETAIL` to stderr (DETAIL is free text; never a Python
traceback), and exit with the code of that kind:

| kind                  | exit | when |
|-----------------------|-----:|------|
| `not found`           | 1 | `cat`: no chunk with that name, or INDEX >= its record count |
| `usage`               | 2 | wrong command / arguments (unknown command, wrong number of arguments, bad `--codec` value, INDEX not a non-negative decimal integer) |
| `bad magic`           | 3 | FORMAT.md section 4 |
| `unsupported version` | 4 | |
| `truncated`           | 5 | |
| `bad crc`             | 6 | |
| `bad varint`          | 7 | |
| `offset out of range` | 8 | |
| `unknown record type` | 9 | |
| `corrupt`             | 10 | |
| `bad input`           | 11 | `pack` input violates the rules above |
| `io`                  | 12 | a file cannot be opened/read/written (e.g. ARCHIVE or INPUT does not exist) |

Success: exit 0, nothing on stderr (`pack` prints nothing).

## Library API (tested directly with `import kra`)

Keep these names and signatures (already declared in the skeleton):

- `class KraError(Exception)`: `KraError(kind, detail="")`; attribute `.kind` is one of the kinds above.
- `uvarint_encode(n) -> bytes` — shortest LEB128.
- `uvarint_decode(buf, pos, end) -> (value, new_pos)` — decode one uvarint from `buf[pos:end]`; raises
  `KraError("truncated")` or `KraError("bad varint")` exactly as in FORMAT.md 1.1.
- `zigzag_encode(n) -> int`, `zigzag_decode(u) -> int`.
- `crc32(data) -> int` (unsigned 32-bit).
- `klz_compress(data: bytes) -> bytes` — exactly the token stream of FORMAT.md section 5.
- `klz_decompress(data: bytes, raw_len: int) -> bytes` — raises `KraError("corrupt")` on any decoding error.

## How it is graded (hidden tests)

- API unit tests for the functions above (vectors, error cases, KLZ output compared byte for byte).
- `unpack` of hidden golden archives: version 2 raw and KLZ, version 1, edge values (int64 limits,
  `-0.0`, subnormal floats, Unicode, empty chunks, no chunks, 64-deep lists, long strings).
- `list` and `cat` on golden archives (exact text; `not found` cases).
- `pack` of hidden inputs (including non-canonical JSON spacing and key order, upper-case hex, blank
  lines) with `--codec raw` and `--codec lz`: the archive must be **byte-identical** to the golden one.
- `pack` with invalid inputs: exit 11 and no output file.
- Seeded random round trips (`pack` then `unpack`, both codecs, then `verify`).
- About 50 corrupted archives (one defect each, covering every rule of FORMAT.md section 4, with all
  four reading commands): exact exit code, `error: KIND:` on stderr, empty stdout, no crash, no hang
  (time limit 10 s each).
- Performance (the machine may be busy; limits are generous; memory = peak RSS of the `kra.py` process):
  - `pack --codec raw` of a ~150 MB input (`python3 gen_big.py big.jsonl --seed <hidden>`: the defaults,
    3,000,000 records, 5000 per chunk) must produce the exact bytes, in **at most 60 s and 300 MB** of
    memory. You cannot hold all records in memory: stream.
  - `verify`, `list`, `cat`, and `unpack` (output to a file) of that ~55 MB archive: each **at most
    60 s and 300 MB**.
  - `pack --codec lz` of a 200,000-record input (`gen_big.py --records 200000`, ~10 MB) in **at most
    30 s**: the literal loop in FORMAT.md section 5 is far too slow for this; use an index of earlier
    positions (e.g. a hash of the next 4 bytes) that still gives exactly the same matches.

Work in the current directory; keep the code in `kra.py` (plus optional helper modules next to it).
Do not modify `FORMAT.md` or the files in `samples/`.
