"""Visible tests (a small subset of what is graded). Run: python3 -m unittest discover -s tests -v"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")
sys.path.insert(0, ROOT)
import kra  # noqa: E402


def cli(*args):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "kra.py"), *args], capture_output=True, text=True,
                       timeout=30)
    return p.returncode, p.stdout, p.stderr


class Primitives(unittest.TestCase):
    def test_uvarint(self):
        for n, hx in [(0, "00"), (1, "01"), (127, "7f"), (128, "8001"), (300, "ac02"), (16384, "808001"),
                      (2**64 - 1, "ffffffffffffffffff01")]:
            self.assertEqual(kra.uvarint_encode(n).hex(), hx)
            b = b"\xaa" + bytes.fromhex(hx) + b"\xbb"
            self.assertEqual(kra.uvarint_decode(b, 1, len(b)), (n, 1 + len(hx) // 2))

    def test_uvarint_errors(self):
        for hx, kind in [("80", "truncated"), ("8000", "bad varint"), ("ffffffffffffffffff02", "bad varint")]:
            with self.assertRaises(kra.KraError) as cm:
                b = bytes.fromhex(hx)
                kra.uvarint_decode(b, 0, len(b))
            self.assertEqual(cm.exception.kind, kind, hx)

    def test_zigzag(self):
        for n, u in [(0, 0), (-1, 1), (1, 2), (-2, 3), (2, 4), (2**63 - 1, 2**64 - 2), (-2**63, 2**64 - 1)]:
            self.assertEqual(kra.zigzag_encode(n), u)
            self.assertEqual(kra.zigzag_decode(u), n)

    def test_crc32(self):
        self.assertEqual(kra.crc32(b"123456789"), 0xCBF43926)

    def test_klz(self):
        self.assertEqual(kra.klz_compress(b"abcabcabcabc").hex(), "02616263850300")
        self.assertEqual(kra.klz_compress(b"").hex(), "")
        data = b"hello hello hello world" * 3
        self.assertEqual(kra.klz_decompress(kra.klz_compress(data), len(data)), data)


class Cli(unittest.TestCase):
    def test_unpack_samples(self):
        for kra_file, jsonl in [("basic_raw.kra", "basic.jsonl"), ("basic_lz.kra", "basic.jsonl"),
                                ("legacy_v1.kra", "legacy_v1.jsonl")]:
            rc, out, err = cli("unpack", os.path.join(SAMPLES, kra_file))
            self.assertEqual(rc, 0, err)
            want = open(os.path.join(SAMPLES, jsonl), encoding="utf-8").read()
            self.assertEqual([json.loads(l) for l in out.splitlines()], [json.loads(l) for l in want.splitlines()])

    def test_pack_byte_identical(self):
        with tempfile.TemporaryDirectory() as d:
            for codec, golden in [("raw", "basic_raw.kra"), ("lz", "basic_lz.kra")]:
                out = os.path.join(d, "out.kra")
                rc, _, err = cli("pack", os.path.join(SAMPLES, "basic.jsonl"), out, "--codec", codec)
                self.assertEqual(rc, 0, err)
                self.assertEqual(open(out, "rb").read(), open(os.path.join(SAMPLES, golden), "rb").read(), codec)

    def test_list_verify(self):
        rc, out, err = cli("list", os.path.join(SAMPLES, "data.kra"))
        self.assertEqual(rc, 0, err)
        self.assertEqual(out, 'version=2 chunks=2 records=5\n'
                              'chunk 0 name="temps" offset=8 codec=raw stored=22 raw=22 records=3\n'
                              'chunk 1 name="log ☕" offset=48 codec=lz stored=28 raw=69 records=2\n')
        self.assertEqual(cli("verify", os.path.join(SAMPLES, "data.kra"))[:2], (0, "OK version=2 chunks=2 records=5\n"))

    def test_cat(self):
        rc, out, err = cli("cat", os.path.join(SAMPLES, "data.kra"), "temps", "0")
        self.assertEqual((rc, json.loads(out)), (0, {"t": "point", "ts": 1700000000, "sensor": 7, "v": -3}))
        self.assertEqual(cli("cat", os.path.join(SAMPLES, "data.kra"), "temps", "3")[0], 1)

    def test_corrupt_samples(self):
        for line in open(os.path.join(SAMPLES, "corrupt", "EXPECTED.tsv"), encoding="utf-8"):
            name, kind, code = line.rstrip("\n").split("\t")
            rc, out, err = cli("verify", os.path.join(SAMPLES, "corrupt", name))
            self.assertEqual((rc, out), (int(code), ""), name)
            self.assertTrue(err.startswith(f"error: {kind}:") and err.count("\n") == 1, (name, err))


if __name__ == "__main__":
    unittest.main()
