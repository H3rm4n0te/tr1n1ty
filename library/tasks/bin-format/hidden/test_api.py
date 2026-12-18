"""Hidden API tests for bin-format (copied into the work copy as test_hidden_api.py)."""
import json
import os
import random
import sys
import unittest

sys.path.insert(0, ".")
import kra  # noqa: E402

VEC = json.load(open(os.environ["KRA_HIDDEN_VECTORS"]))


def kind_of(fn, *a):
    try:
        fn(*a)
    except kra.KraError as e:
        return e.kind
    except Exception as e:  # noqa: BLE001
        return "exception " + type(e).__name__
    return None


class Api(unittest.TestCase):
    def test_uvarint_ok(self):
        rnd = random.Random(11)
        vals = [0, 1, 127, 128, 255, 16383, 16384, 2**32, 2**56 - 1, 2**56, 2**63, 2**64 - 1]
        vals += [rnd.randrange(2 ** rnd.randrange(1, 65)) for _ in range(300)]
        for n in vals:
            e = kra.uvarint_encode(n)
            want = bytearray()
            m = n
            while True:
                if m < 128:
                    want.append(m)
                    break
                want.append(m & 0x7F | 0x80)
                m >>= 7
            self.assertEqual(e, bytes(want), n)
            buf = b"\x81\x82" + e + b"\x83"
            self.assertEqual(tuple(kra.uvarint_decode(buf, 2, 2 + len(e))), (n, 2 + len(e)))
            self.assertEqual(tuple(kra.uvarint_decode(buf + e, len(buf), len(buf) + len(e))), (n, len(buf) + len(e)))

    def test_uvarint_errors(self):
        cases = [("", "truncated"), ("80", "truncated"), ("ff80", "truncated"), ("8000", "bad varint"),
                 ("ff00", "bad varint"), ("808080808000", "bad varint"), ("ffffffffffffffffff02", "bad varint"),
                 ("ffffffffffffffffff81", "bad varint"), ("8080808080808080808001", "bad varint"),
                 ("ffffffffffffffffff7f", "bad varint")]
        for hx, kind in cases:
            b = bytes.fromhex(hx)
            self.assertEqual(kind_of(kra.uvarint_decode, b, 0, len(b)), kind, hx)
        # region end before the buffer end
        b = bytes.fromhex("80808001")
        self.assertEqual(kind_of(kra.uvarint_decode, b, 0, 2), "truncated")
        self.assertEqual(kind_of(kra.uvarint_decode, b, 1, 3), "truncated")
        self.assertEqual(tuple(kra.uvarint_decode(b"\x7f\x00", 1, 2)), (0, 2))

    def test_zigzag(self):
        pairs = [(0, 0), (-1, 1), (1, 2), (-2, 3), (2, 4), (63, 126), (-64, 127), (2**62, 2**63),
                 (2**63 - 1, 2**64 - 2), (-2**63, 2**64 - 1)]
        rnd = random.Random(5)
        for _ in range(200):
            n = rnd.randrange(-2**63, 2**63)
            pairs.append((n, 2 * n if n >= 0 else -2 * n - 1))
        for n, u in pairs:
            self.assertEqual(kra.zigzag_encode(n), u, n)
            self.assertEqual(kra.zigzag_decode(u), n, u)

    def test_crc32(self):
        self.assertEqual(kra.crc32(b""), 0)
        self.assertEqual(kra.crc32(b"123456789"), 0xCBF43926)
        self.assertEqual(kra.crc32(b"The quick brown fox jumps over the lazy dog"), 0x414FA339)
        self.assertEqual(kra.crc32(bytes(range(256))), 0x29058C73)

    def test_klz_compress_vectors(self):
        for v in VEC:
            got = kra.klz_compress(bytes.fromhex(v["in"]))
            self.assertEqual(bytes(got).hex(), v["out"], f"input of {len(v['in']) // 2} bytes")

    def test_klz_roundtrip(self):
        rnd = random.Random(77)
        for _ in range(60):
            parts = []
            for _ in range(rnd.randrange(0, 30)):
                k = rnd.random()
                if k < 0.3:
                    parts.append(bytes([rnd.randrange(256)]) * rnd.randrange(1, 400))
                elif k < 0.6 and parts:
                    parts.append(rnd.choice(parts)[: rnd.randrange(1, 300)])
                else:
                    parts.append(rnd.randbytes(rnd.randrange(1, 200)))
            data = b"".join(parts)
            z = kra.klz_compress(data)
            self.assertEqual(kra.klz_decompress(z, len(data)), data)

    def test_klz_decompress_errors(self):
        ok = kra.klz_compress(b"abcdabcdabcdabcd" * 4)
        cases = [
            (b"\x03ab", 4),                 # literal run past end
            (b"\x01ab\x80\x01", 6),          # distance bytes missing
            (b"\x01ab\x80\x00\x00", 6),      # distance 0
            (b"\x01ab\x80\x03\x00", 6),      # distance > output so far
            (b"\x00a" * 2 + b"\x80\x01\x10", 6),  # distance > 4096
            (b"\x00a\xff\x01\x00", 10),      # output grows beyond raw_len
            (b"\x01ab", 3),                  # output shorter than raw_len
            (ok, 63),                        # wrong raw_len
            (b"\x80\x01\x00", 4),            # match with empty output
        ]
        for data, raw_len in cases:
            self.assertEqual(kind_of(kra.klz_decompress, data, raw_len), "corrupt", data.hex())
        self.assertEqual(kra.klz_decompress(b"", 0), b"")
        self.assertEqual(kra.klz_decompress(b"\x00a\x83\x01\x00", 8), b"a" * 8)
        big = b"\x00a" + b"\xff\x01\x00" * 40
        self.assertEqual(kra.klz_decompress(big, 1 + 131 * 40), b"a" * (1 + 131 * 40))


if __name__ == "__main__":
    unittest.main()
