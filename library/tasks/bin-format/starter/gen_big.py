"""Generate a large, deterministic pack input (JSON Lines) for performance testing.

    python3 gen_big.py OUT.jsonl [--records 3000000] [--per-chunk 5000] [--seed 1]

The hidden performance test uses this generator with default --records/--per-chunk and its own seed.
"""
import argparse
import json
import random

WORDS = ["sensor", "valve", "pump", "alpha", "beta", "gamma", "delta", "north", "south", "east", "west",
         "temperatur", "Druck", "niveau", "température", "流量", "давление", "ok", "warn", "fail", "reset"]


def record(rnd, depth=0):
    k = rnd.random()
    if k < 0.22:
        return {"t": "point", "ts": rnd.randrange(1_700_000_000, 1_800_000_000), "sensor": rnd.randrange(512),
                "v": rnd.randrange(-50_000, 50_000)}
    if k < 0.40:
        return {"t": "int", "v": rnd.choice([rnd.randrange(-100, 100), rnd.randrange(-2**40, 2**40),
                                             rnd.randrange(-2**63, 2**63)])}
    if k < 0.55:
        return {"t": "float", "v": round(rnd.uniform(-1e6, 1e6), rnd.randrange(0, 8))}
    if k < 0.75:
        return {"t": "str", "v": " ".join(rnd.choice(WORDS) for _ in range(rnd.randrange(1, 12)))}
    if k < 0.85:
        return {"t": "bytes", "v": rnd.randbytes(rnd.randrange(0, 48)).hex()}
    if k < 0.90:
        return {"t": "bool", "v": rnd.random() < 0.5}
    if k < 0.93:
        return {"t": "nil"}
    if depth < 3:
        return {"t": "list", "v": [record(rnd, depth + 1) for _ in range(rnd.randrange(0, 5))]}
    return {"t": "nil"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--records", type=int, default=3_000_000)
    ap.add_argument("--per-chunk", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    with open(a.out, "w", encoding="utf-8") as f:
        n = 0
        c = 0
        while n < a.records:
            f.write(json.dumps({"chunk": f"part-{c:05d}"}, separators=(",", ":")) + "\n")
            c += 1
            m = min(a.per_chunk, a.records - n)
            for _ in range(m):
                f.write(json.dumps(record(rnd), ensure_ascii=False, separators=(",", ":")) + "\n")
            n += m


if __name__ == "__main__":
    main()
