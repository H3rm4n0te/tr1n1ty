"""Compute the expected results of the hidden performance tests with the reference (run once)."""
import contextlib, hashlib, io, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kra_ref as K  # noqa: E402
GEN = os.path.join(HERE, "..", "starter", "gen_big.py")
BIG_SEED, LZ_SEED, LZ_RECORDS = 424242, 9090, 200000
CAT = ["part-00321", "4321"]


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    t = tempfile.mkdtemp()
    big, lz = os.path.join(t, "big.jsonl"), os.path.join(t, "lz.jsonl")
    subprocess.run([sys.executable, GEN, big, "--seed", str(BIG_SEED)], check=True)
    subprocess.run([sys.executable, GEN, lz, "--seed", str(LZ_SEED), "--records", str(LZ_RECORDS)], check=True)
    K.write_archive(big, big + ".kra", "raw")
    K.write_archive(lz, lz + ".kra", "lz")
    outs = {}
    for cmd in (["list", big + ".kra"], ["verify", big + ".kra"], ["cat", big + ".kra"] + CAT):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            K.main(cmd)
        outs[cmd[0]] = buf.getvalue()
    res = {"big_seed": BIG_SEED, "lz_seed": LZ_SEED, "lz_records": LZ_RECORDS, "cat_args": CAT,
           "big_jsonl_sha": sha(big), "big_kra_sha": sha(big + ".kra"), "lz_kra_sha": sha(lz + ".kra"),
           "list_stdout_sha": hashlib.sha256(outs["list"].encode()).hexdigest(), "verify_stdout": outs["verify"],
           "cat_stdout": outs["cat"]}
    json.dump(res, open(os.path.join(HERE, "large.json"), "w"), indent=1, ensure_ascii=False)
    print(res)
    for f in os.listdir(t):
        os.unlink(os.path.join(t, f))
    os.rmdir(t)


if __name__ == "__main__":
    main()
