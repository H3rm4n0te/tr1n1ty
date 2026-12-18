"""Build the hidden golden data for bin-format (run once; output in hidden/golden/).

Uses kra_ref.py (= reference kra.py) for encodings, plus a low-level builder that can produce
deliberately broken files with otherwise-consistent CRCs.
"""
import json
import os
import random
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kra_ref as K  # noqa: E402

OUT = os.path.join(HERE, "golden")
uv = K.uvarint_encode


def zz(n):
    return uv(K.zigzag_encode(n))


def enc(rec):
    b = bytearray()
    K.encode_record(rec, b, 0)
    return bytes(b)


def enc_v1(rec):
    t = rec["t"]
    if t in ("str", "bytes"):
        b = rec["v"].encode() if t == "str" else bytes.fromhex(rec["v"])
        return bytes([4 if t == "str" else 5]) + struct.pack("<H", len(b)) + b
    assert t in ("nil", "bool", "int", "float")
    return enc(rec)


def payload(recs, v1=False, count=None):
    body = b"".join((enc_v1 if v1 else enc)(r) if isinstance(r, dict) else r for r in recs)
    return uv(len(recs) if count is None else count) + body


def build_v2(chunks, flags=None, tweak_index=None, index_gap=0, extra_after_index=b""):
    """chunks: list of dicts: name, recs | payload, codec (0/1), and optional overrides:
    stored (bytes), raw_len, crc, count, offset_delta, tag, reserved, pad (bytes value), name_bytes."""
    out = bytearray(K.MAGIC + struct.pack(">H", 2) + b"\0\0")
    entries = []
    any_lz = False
    for c in chunks:
        pl = c["payload"] if "payload" in c else payload(c["recs"])
        codec = c.get("codec", 0)
        stored = c.get("stored")
        if stored is None:
            stored = K.klz_compress(pl) if codec == 1 else pl
        any_lz |= codec == 1
        off = len(out)
        out += c.get("tag", b"CH") + bytes([codec, c.get("reserved", 0)])
        out += struct.pack("<II", len(stored), c.get("raw_len", len(pl)))
        out += stored
        pad = (-len(out)) % 8
        out += bytes([c.get("pad", 0)]) * pad
        cnt = c.get("count")
        if cnt is None:
            cnt = K.Payload(pl, 2).uvar()
        entries.append((c.get("name_bytes", c["name"].encode()), off + c.get("offset_delta", 0), cnt,
                        c.get("crc", K.crc32(pl))))
    out += b"\0" * index_gap
    X = len(out)
    idx = bytearray(b"IX") + uv(len(entries))
    for nb, off, cnt, crc in entries:
        idx += uv(len(nb)) + nb + uv(off) + uv(cnt) + struct.pack(">I", crc)
    if tweak_index:
        idx = tweak_index(bytes(idx))
    out += idx + extra_after_index
    out += struct.pack("<Q", X) + b"KEND"
    struct.pack_into("<H", out, 6, (1 if any_lz else 0) if flags is None else flags)
    return bytes(out)


def build_v1(chunks, flags=0):
    out = bytearray(K.MAGIC + struct.pack(">H", 1) + struct.pack("<H", flags))
    entries = []
    for c in chunks:
        pl = c["payload"] if "payload" in c else payload(c["recs"], v1=True)
        off = len(out)
        out += b"CH" + struct.pack("<I", len(pl)) + pl
        entries.append((c["name"].encode(), off, c.get("count", len(c.get("recs", [])))))
    X = len(out)
    out += b"IX" + uv(len(entries))
    for nb, off, cnt in entries:
        out += struct.pack("<H", len(nb)) + nb + struct.pack("<II", off, cnt)
    out += struct.pack("<Q", X) + b"KEND"
    return bytes(out)


def jsonl(chunks):
    lines = []
    for c in chunks:
        lines.append(K.dumps({"chunk": c["name"]}))
        lines += [K.dumps(r) for r in c["recs"]]
    return "".join(l + "\n" for l in lines)


def w(rel, data):
    p = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb" if isinstance(data, bytes) else "w", encoding=None if isinstance(data, bytes) else "utf-8") as f:
        f.write(data)


# ------------------------------------------------------------------ record sets

def nest(d):
    r = {"t": "int", "v": d}
    for _ in range(d):
        r = {"t": "list", "v": [r]}
    return r


EDGE = [
    {"t": "nil"}, {"t": "bool", "v": True}, {"t": "bool", "v": False},
    {"t": "int", "v": 0}, {"t": "int", "v": -1}, {"t": "int", "v": 63}, {"t": "int", "v": -64},
    {"t": "int", "v": 64}, {"t": "int", "v": -65}, {"t": "int", "v": 2**63 - 1}, {"t": "int", "v": -2**63},
    {"t": "int", "v": 123456789012}, {"t": "float", "v": 0.0}, {"t": "float", "v": -0.0},
    {"t": "float", "v": 1.5}, {"t": "float", "v": -2.0}, {"t": "float", "v": 5e-324},
    {"t": "float", "v": 1.7976931348623157e308}, {"t": "float", "v": 0.1}, {"t": "float", "v": 1e22},
    {"t": "str", "v": ""}, {"t": "str", "v": "hello"}, {"t": "str", "v": "naïve café ☕ 𝄞 \"q\" \\ \n\t"},
    {"t": "str", "v": "x" * 127}, {"t": "str", "v": "y" * 128}, {"t": "str", "v": "z" * 300},
    {"t": "bytes", "v": ""}, {"t": "bytes", "v": "00ff7f80"}, {"t": "bytes", "v": bytes(range(256)).hex()},
    {"t": "point", "ts": 0, "sensor": 0, "v": 0},
    {"t": "point", "ts": 4294967295, "sensor": 65535, "v": -2**63},
    {"t": "point", "ts": 1700000000, "sensor": 258, "v": 1000},
    {"t": "list", "v": []}, {"t": "list", "v": [{"t": "nil"}, {"t": "list", "v": [{"t": "str", "v": "in"}]}]},
    nest(64),
]


def rand_rec(rnd, depth=0):
    k = rnd.randrange(9 if depth < 4 else 7)
    if k == 0:
        return {"t": "nil"}
    if k == 1:
        return {"t": "bool", "v": rnd.random() < 0.5}
    if k == 2:
        return {"t": "int", "v": rnd.choice([rnd.randrange(-300, 300), rnd.randrange(-2**63, 2**63)])}
    if k == 3:
        return {"t": "float", "v": rnd.choice([rnd.uniform(-1e3, 1e3), rnd.random() * 10 ** rnd.randrange(-300, 300)])}
    if k == 4:
        return {"t": "str", "v": "".join(rnd.choice("abcé☕𝄞 \n\"\\") for _ in range(rnd.randrange(0, 200)))}
    if k == 5:
        return {"t": "bytes", "v": rnd.randbytes(rnd.randrange(0, 300)).hex()}
    if k == 6:
        return {"t": "point", "ts": rnd.randrange(2**32), "sensor": rnd.randrange(2**16), "v": rnd.randrange(-2**63, 2**63)}
    return {"t": "list", "v": [rand_rec(rnd, depth + 1) for _ in range(rnd.randrange(0, 6))]}


def repetitive(rnd, n):
    """Records that compress well (to exercise KLZ matches, overlaps, long runs, far distances)."""
    recs = []
    base = [{"t": "str", "v": "status=ok;unit=7;" * rnd.randrange(1, 4)},
            {"t": "point", "ts": 1700000000, "sensor": 12, "v": 5}, {"t": "bytes", "v": "00" * rnd.randrange(1, 400)},
            {"t": "str", "v": "a" * rnd.randrange(100, 700)}, {"t": "int", "v": 7}]
    for i in range(n):
        if rnd.random() < 0.7:
            recs.append(rnd.choice(base))
        else:
            recs.append(rand_rec(rnd, 3))
    return recs


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    rnd = random.Random(20261218)
    cases = {"decode": [], "pack": [], "badinput": [], "corrupt": [], "list": [], "cat": []}

    # ---------------------------------------------------------- decode goldens (v2 via reference writer)
    def add_decode(name, data, chunks_json):
        w(f"decode/{name}.kra", data)
        w(f"decode/{name}.jsonl", chunks_json)
        cases["decode"].append(name)

    def pack_ref(text, codec):
        tmp = os.path.join(OUT, "_tmp.jsonl")
        w("_tmp.jsonl", text)
        K.write_archive(tmp, tmp + ".kra", codec)
        data = open(tmp + ".kra", "rb").read()
        os.unlink(tmp)
        os.unlink(tmp + ".kra")
        return data

    sets = {
        "edge": [{"name": "edge", "recs": EDGE}, {"name": "empty", "recs": []},
                 {"name": "ünïcode name ☕", "recs": [{"t": "int", "v": 1}]}],
        "random": [{"name": f"r{i}", "recs": [rand_rec(rnd) for _ in range(rnd.randrange(0, 60))]} for i in range(5)],
        "repetitive": [{"name": f"rep{i}", "recs": repetitive(rnd, rnd.randrange(50, 400))} for i in range(4)],
        "nochunks": [],
    }
    for sname, chunks in sets.items():
        text = jsonl(chunks)
        add_decode(f"v2_{sname}_raw", pack_ref(text, "raw"), text)
        if sname in ("repetitive", "random", "edge"):
            add_decode(f"v2_{sname}_lz", pack_ref(text, "lz"), text)

    # v1 files
    v1a = [{"name": "legacy", "recs": [{"t": "nil"}, {"t": "bool", "v": True}, {"t": "int", "v": -300},
                                       {"t": "float", "v": 3.25}, {"t": "str", "v": "über"},
                                       {"t": "bytes", "v": "deadbeef"}]},
           {"name": "empty", "recs": []},
           {"name": "long", "recs": [{"t": "str", "v": "L" * 300}, {"t": "bytes", "v": "ab" * 260},
                                     {"t": "int", "v": 2**63 - 1}, {"t": "int", "v": -2**63}]}]
    add_decode("v1_basic", build_v1(v1a), jsonl(v1a))
    v1b = [{"name": f"c{i}", "recs": [rand_rec(random.Random(i), 9) for _ in range(30)]} for i in range(4)]
    for c in v1b:
        c["recs"] = [r if r["t"] in ("nil", "bool", "int", "float", "str", "bytes") else {"t": "int", "v": 5}
                     for r in c["recs"]]
    add_decode("v1_random", build_v1(v1b), jsonl(v1b))
    add_decode("v1_nochunks", build_v1([]), "")

    # ---------------------------------------------------------- list / cat expectations
    for f in ("v2_edge_raw", "v2_repetitive_lz", "v1_basic"):
        cases["list"].append({"file": f"decode/{f}.kra"})
    cases["cat"] = [
        {"file": "decode/v2_edge_raw.kra", "args": ["edge", "9"]},
        {"file": "decode/v2_edge_raw.kra", "args": ["edge", "34"]},
        {"file": "decode/v2_edge_raw.kra", "args": ["ünïcode name ☕", "0"]},
        {"file": "decode/v2_repetitive_lz.kra", "args": ["rep2", "17"]},
        {"file": "decode/v1_basic.kra", "args": ["long", "1"]},
        {"file": "decode/v2_edge_raw.kra", "args": ["empty", "0"], "exit": 1, "kind": "not found"},
        {"file": "decode/v2_edge_raw.kra", "args": ["edge", "35"], "exit": 1, "kind": "not found"},
        {"file": "decode/v2_edge_raw.kra", "args": ["nope", "0"], "exit": 1, "kind": "not found"},
    ]
    for c in cases["cat"]:
        if "exit" not in c:
            a = K.Archive.open(os.path.join(OUT, c["file"]))
            ch = [x for x in a.chunks if x.name == c["args"][0]][0]
            c["stdout"] = K.dumps(list(a.records(ch))[int(c["args"][1])]) + "\n"
    for c in cases["list"]:
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            K.main(["list", os.path.join(OUT, c["file"])])
        c["stdout"] = buf.getvalue()

    # ---------------------------------------------------------- pack goldens
    def add_pack(name, text, codecs=("raw", "lz")):
        w(f"pack/{name}.jsonl", text)
        for codec in codecs:
            w(f"pack/{name}.{codec}.kra", pack_ref(text, codec))
        cases["pack"].append({"name": name, "codecs": list(codecs)})

    add_pack("edge", jsonl(sets["edge"]))
    add_pack("random", jsonl(sets["random"]))
    add_pack("repetitive", jsonl(sets["repetitive"]))
    add_pack("empty_input", "")
    # non-canonical input: spaces, key order, blank lines, int for float, uppercase hex, ensure_ascii escapes
    add_pack("loose", '\n  {"chunk" : "a"}\n{"v": 2, "t": "float"}\n\n{"v":"DEADbeef","t":"bytes"}\n'
             '{"t":"str","v":"\\u00e9\\ud834\\udd1e"}\n{"sensor":1,"v":-1,"ts":2,"t":"point"}\n'
             '{"chunk":"b"}\n   \n{"t":"list","v":[{"v":false,"t":"bool"}]}\n{"t":"float","v":-0}\n'
             '{"t":"float","v":1E2}\n{"chunk":"c"}\n')
    # lz-specific: incompressible chunk next to compressible ones; all incompressible -> flags 0
    noise = [{"name": "noise", "recs": [{"t": "bytes", "v": random.Random(5).randbytes(900).hex()}]},
             {"name": "zeros", "recs": [{"t": "bytes", "v": "00" * 5000}]},
             {"name": "tiny", "recs": [{"t": "nil"}]},
             {"name": "far", "recs": [{"t": "bytes", "v": (random.Random(6).randbytes(3000) * 3).hex()}]}]
    add_pack("lzmix", jsonl(noise))
    add_pack("lznone", jsonl([noise[0], noise[2]]), ("lz",))
    long_lit = [{"name": "lit", "recs": [{"t": "bytes", "v": random.Random(8).randbytes(700).hex()},
                                         {"t": "bytes", "v": random.Random(8).randbytes(700).hex()}]}]
    add_pack("lzlit", jsonl(long_lit), ("lz",))

    # ---------------------------------------------------------- bad pack inputs
    bad = {
        "json": '{"chunk":"a"}\n{"t":"int","v":1\n',
        "before_chunk": '{"t":"int","v":1}\n',
        "unknown_type": '{"chunk":"a"}\n{"t":"uint","v":1}\n',
        "extra_key": '{"chunk":"a"}\n{"t":"int","v":1,"x":2}\n',
        "missing_key": '{"chunk":"a"}\n{"t":"point","ts":1,"v":2}\n',
        "int_range": '{"chunk":"a"}\n{"t":"int","v":9223372036854775808}\n',
        "int_bool": '{"chunk":"a"}\n{"t":"int","v":true}\n',
        "int_float": '{"chunk":"a"}\n{"t":"int","v":1.0}\n',
        "float_nan": '{"chunk":"a"}\n{"t":"float","v":NaN}\n',
        "bytes_odd": '{"chunk":"a"}\n{"t":"bytes","v":"abc"}\n',
        "bytes_nonhex": '{"chunk":"a"}\n{"t":"bytes","v":"zz"}\n',
        "sensor_range": '{"chunk":"a"}\n{"t":"point","ts":1,"sensor":65536,"v":0}\n',
        "ts_negative": '{"chunk":"a"}\n{"t":"point","ts":-1,"sensor":1,"v":0}\n',
        "dup_chunk": '{"chunk":"a"}\n{"t":"nil"}\n{"chunk":"b"}\n{"chunk":"a"}\n',
        "empty_name": '{"chunk":""}\n',
        "depth65": '{"chunk":"a"}\n' + json.dumps(nest(65)) + "\n",
        "not_object": '{"chunk":"a"}\n[1,2]\n',
        "late_error": '{"chunk":"a"}\n' + '{"t":"int","v":1}\n' * 5000 + '{"t":"str","v":5}\n',
    }
    for name, text in bad.items():
        w(f"badinput/{name}.jsonl", text)
        cases["badinput"].append(name)

    # ---------------------------------------------------------- corruption cases
    base_chunks = lambda: [  # noqa: E731
        {"name": "alpha", "recs": [{"t": "int", "v": 5}, {"t": "str", "v": "hello"}, {"t": "bool", "v": True}]},
        {"name": "beta", "recs": [{"t": "str", "v": "abcabcabc" * 20}, {"t": "bytes", "v": "00" * 200}], "codec": 1},
        {"name": "gamma", "recs": [{"t": "point", "ts": 1, "sensor": 2, "v": -3}, {"t": "float", "v": 2.5}]},
    ]
    base = build_v2(base_chunks())
    assert K.Archive(base)  # valid
    X = struct.unpack("<Q", base[-12:-4])[0]

    def patched(data, off, b):
        d = bytearray(data)
        d[off:off + len(b)] = b
        return bytes(d)

    def with_chunk(i, **kw):
        cs = base_chunks()
        cs[i].update(kw)
        return cs

    def recs_payload(raw_recs, count=None):
        return payload(raw_recs, count=count)

    bad_files = [
        ("empty", b"", "bad magic"),
        ("short_magic", b"\x89KR", "bad magic"),
        ("png", b"\x89PNG\r\n\x1a\n" + b"\0" * 40, "bad magic"),
        ("short_header", base[:6], "truncated"),
        ("version3", patched(base, 4, b"\x00\x03"), "unsupported version"),
        ("version_le", patched(base, 4, b"\x02\x00"), "unsupported version"),
        ("flags_bit1", patched(base, 6, b"\x03\x00"), "corrupt"),
        ("v1_flags", patched(build_v1([{"name": "a", "recs": [{"t": "nil"}]}]), 6, b"\x01\x00"), "corrupt"),
        ("cut_tail", base[:-5], "truncated"),
        ("cut_half", base[:len(base) // 2], "truncated"),
        ("header_only", base[:8], "truncated"),
        ("index_off_big", patched(base, len(base) - 12, struct.pack("<Q", len(base))), "offset out of range"),
        ("index_off_misaligned", patched(base, len(base) - 12, struct.pack("<Q", X + 4)), "offset out of range"),
        ("index_off_small", patched(base, len(base) - 12, struct.pack("<Q", 0)), "offset out of range"),
        ("index_magic", patched(base, X, b"IY"), "corrupt"),
        ("index_count_high", build_v2(base_chunks(), tweak_index=lambda i: b"IX\x04" + i[3:]), "truncated"),
        ("index_trailing", build_v2(base_chunks(), extra_after_index=b"\x00"), "corrupt"),
        ("index_dup_name", build_v2(with_chunk(2, name_bytes=b"alpha")), "corrupt"),
        ("index_bad_utf8", build_v2(with_chunk(0, name_bytes=b"al\xffpha")), "corrupt"),
        ("index_overlong_varint", build_v2(base_chunks(), tweak_index=lambda i: i.replace(b"alpha\x08", b"alpha\x88\x00")), "bad varint"),
        ("index_count_11byte", build_v2(base_chunks(), tweak_index=lambda i: b"IX" + b"\x83" + b"\x80" * 9 + b"\x00" + i[3:]), "bad varint"),
        ("chunk_offset_wrong", build_v2(with_chunk(1, offset_delta=8)), "offset out of range"),
        ("chunk_stored_big", patched(base, 8 + 4, struct.pack("<II", 10_000, 10_000)), "offset out of range"),
        ("chunk_tag", patched(base, 8, b"CX"), "corrupt"),
        ("chunk_reserved", patched(base, 8 + 3, b"\x01"), "corrupt"),
        ("chunk_codec2", patched(base, 8 + 2, b"\x02"), "corrupt"),
        ("codec1_flag_clear", build_v2(base_chunks(), flags=0), "corrupt"),
        ("raw_len_mismatch", build_v2(with_chunk(0, raw_len=99)), "corrupt"),
        ("payload_flip", patched(base, 8 + 12 + 3, bytes([base[8 + 12 + 3] ^ 0x20])), "bad crc"),
        ("crc_field", build_v2(with_chunk(2, crc=0x12345678)), "bad crc"),
        ("lz_bad_distance", build_v2(with_chunk(1, stored=b"\x01ab\x80\x05\x00")), "corrupt"),
        ("lz_too_long", build_v2(with_chunk(1, stored=b"\x00a\xff\x01\x00", raw_len=20)), "corrupt"),
        ("lz_cut_literal", build_v2(with_chunk(1, stored=b"\x05abc", raw_len=6)), "corrupt"),
        ("rec_unknown_type", build_v2(with_chunk(0, payload=recs_payload([enc({"t": "nil"}), b"\x09"]), count=2)), "unknown record type"),
        ("v1_point", build_v1([{"name": "a", "payload": uv(1) + enc({"t": "point", "ts": 1, "sensor": 1, "v": 1}), "count": 1}]), "unknown record type"),
        ("rec_overlong_int", build_v2(with_chunk(0, payload=recs_payload([b"\x02\x80\x00"]), count=1)), "bad varint"),
        ("rec_bad_utf8", build_v2(with_chunk(0, payload=recs_payload([b"\x04\x02\xc3\x28"]), count=1)), "corrupt"),
        ("rec_bool2", build_v2(with_chunk(2, payload=recs_payload([b"\x01\x02"]), count=1)), "corrupt"),
        ("rec_count_mismatch", build_v2(with_chunk(0, count=4)), "corrupt"),
        ("rec_trailing", build_v2(with_chunk(0, payload=recs_payload([enc({"t": "int", "v": 1})]) + b"\x00", count=1)), "corrupt"),
        ("rec_str_past_end", build_v2(with_chunk(0, payload=recs_payload([b"\x04\x09abc"]), count=1)), "truncated"),
        ("rec_huge_len", build_v2(with_chunk(0, payload=recs_payload([b"\x05" + uv(2**60) + b"xy"]), count=1)), "truncated"),
        ("rec_list_huge_count", build_v2(with_chunk(0, payload=recs_payload([b"\x07" + uv(2**62)]), count=1)), "truncated"),
        ("rec_depth65", build_v2(with_chunk(2, payload=recs_payload([b"\x07\x01" * 65 + b"\x00"]), count=1)), "corrupt"),
        ("padding_nonzero", build_v2(with_chunk(2, pad=0x55)), "corrupt"),
        ("index_gap", build_v2(base_chunks(), index_gap=8), "offset out of range"),
        ("v1_str_past_end", build_v1([{"name": "a", "payload": uv(1) + b"\x04\x10\x00abc", "count": 1}]), "truncated"),
        ("v1_cut", build_v1(v1a)[:-1], "truncated"),
    ]
    cmds = ["verify", "unpack", "list", "cat"]
    for i, (name, data, kind) in enumerate(bad_files):
        w(f"corrupt/{name}.kra", data)
        try:
            K.Archive(data)
            got = None
        except K.KraError as e:
            got = e.kind
        assert got == kind, (name, got, kind)
        cases["corrupt"].append({"name": name, "kind": kind, "cmd": cmds[i % 4]})

    # ---------------------------------------------------------- KLZ API vectors
    vec_inputs = [b"", b"a", b"abcd", b"aaaa", b"aaaaa", b"abcabcabcabcabc", b"\0" * 300, bytes(range(256)),
                  b"x" * 200 + bytes(range(200)) + b"x" * 200, b"hello world, hello world! hello hello hello",
                  random.Random(3).randbytes(150) * 2, bytes(random.Random(4).choice(b"ab") for _ in range(600)),
                  random.Random(9).randbytes(5000) + random.Random(9).randbytes(5000)]
    vecs = [{"in": v.hex(), "out": K.klz_compress(v).hex()} for v in vec_inputs]
    w("klz_vectors.json", json.dumps(vecs))
    w("cases.json", json.dumps(cases, ensure_ascii=False, indent=1))
    print({k: len(v) for k, v in cases.items()})


if __name__ == "__main__":
    main()
