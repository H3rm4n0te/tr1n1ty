"""Build starter/samples/ (visible sample files) with the reference implementation."""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kra_ref as K  # noqa: E402
from make_golden import build_v1, build_v2, jsonl, uv  # noqa: E402

S = os.path.join(HERE, "..", "starter", "samples")


def w(rel, data):
    p = os.path.join(S, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def pack(text, codec):
    tmp = os.path.join(S, "_t.jsonl")
    w("_t.jsonl", text)
    K.write_archive(tmp, tmp + ".kra", codec)
    d = open(tmp + ".kra", "rb").read()
    os.unlink(tmp)
    os.unlink(tmp + ".kra")
    return d


def main():
    data = [{"name": "temps", "recs": [{"t": "point", "ts": 1700000000, "sensor": 7, "v": -3},
                                       {"t": "float", "v": 21.5}, {"t": "str", "v": "ok"}]},
            {"name": "log ☕", "recs": [{"t": "str", "v": "boot ok; boot ok; boot ok; boot ok; boot ok"},
                                       {"t": "list", "v": [{"t": "int", "v": 300}, {"t": "bytes", "v": "00" * 16}]}]}]
    w("data.kra", pack(jsonl(data), "lz"))
    basic = [{"name": "numbers", "recs": [{"t": "int", "v": v} for v in (0, 1, -1, 300, -2**63, 2**63 - 1)] +
              [{"t": "float", "v": 0.1}, {"t": "float", "v": -0.0}, {"t": "bool", "v": False}, {"t": "nil"}]},
             {"name": "text", "recs": [{"t": "str", "v": "héllo wörld " * 12}, {"t": "bytes", "v": "cafe" * 40},
                                       {"t": "point", "ts": 4000000000, "sensor": 513, "v": 42}]},
             {"name": "nested", "recs": [{"t": "list", "v": [{"t": "list", "v": []}, {"t": "str", "v": "x"}]}]},
             {"name": "nothing", "recs": []}]
    t = jsonl(basic)
    w("basic.jsonl", t)
    w("basic_raw.kra", pack(t, "raw"))
    w("basic_lz.kra", pack(t, "lz"))
    legacy = [{"name": "old", "recs": [{"t": "int", "v": 7}, {"t": "str", "v": "v1 strings use u16 LE lengths"},
                                       {"t": "bytes", "v": "0102"}, {"t": "bool", "v": True}]},
              {"name": "more", "recs": [{"t": "float", "v": 1e100}, {"t": "nil"}]}]
    w("legacy_v1.kra", build_v1(legacy))
    w("legacy_v1.jsonl", jsonl(legacy))
    base = open(os.path.join(S, "basic_raw.kra"), "rb").read()
    X = struct.unpack("<Q", base[-12:-4])[0]
    corrupt = {
        "bad_magic.kra": (b"KRA!" + base[4:], "bad magic"),
        "version7.kra": (base[:4] + b"\x00\x07" + base[6:], "unsupported version"),
        "cut.kra": (base[:-3], "truncated"),
        "bad_crc.kra": (base[:22] + bytes([base[22] ^ 1]) + base[23:], "bad crc"),
        "index_offset.kra": (base[:-12] + struct.pack("<Q", X + 4) + b"KEND", "offset out of range"),
        "unknown_type.kra": (build_v2([{"name": "a", "payload": uv(1) + b"\x0b", "count": 1}]), "unknown record type"),
    }
    lines = []
    for name, (d, kind) in corrupt.items():
        try:
            K.Archive(d)
            got = None
        except K.KraError as e:
            got = e.kind
        assert got == kind, (name, got)
        w("corrupt/" + name, d)
        lines.append(f"{name}\t{kind}\t{K.EXIT_CODES[kind]}")
    w("corrupt/EXPECTED.tsv", "".join(l + "\n" for l in lines))
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        K.main(["list", os.path.join(S, "data.kra")])
        K.main(["verify", os.path.join(S, "data.kra")])
    print(buf.getvalue())


if __name__ == "__main__":
    main()
