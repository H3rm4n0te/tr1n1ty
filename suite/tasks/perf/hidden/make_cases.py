#!/usr/bin/env python3
"""Builds hidden/cases/<name>/ (users.csv, events.csv, args.json, expected.txt) and hidden/large_expected.txt.
Expected outputs come from the ORIGINAL starter program (the behaviour the agent must keep).
Run once: python3 make_cases.py   (the large expected output takes ~2 minutes)."""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STARTER = os.path.join(HERE, "..", "starter")
CASES = os.path.join(HERE, "cases")
LARGE_SEED = 20261205

U = "user_id,name,region\n"
E = "event_id,user_id,start,end,amount,tags\n"

HAND = {
    # 1 both files empty / header only
    "empty": dict(users=U, events="", args=[]),
    # 2 users but no valid events (all rows invalid)
    "no_events": dict(
        users=U + "u2,Bob,east\nu10,Al,\nu1,Cy,west\n",
        events=E + "e1,u1,2025-02-30T10:00:00,2025-03-01T10:00:00,5,\n"
                   "e2,,2025-03-01T10:00:00,2025-03-01T11:00:00,5,\n"
                   "e3,u1,2025-03-01T10:00:00,2025-03-01T09:59:59,5,\n",
        args=["--top", "3"]),
    # 3 ties everywhere
    "ties": dict(
        users=U + "u1,Ann,north\nu2,Ben,south\nu3,Cat,north\nu4,Dan,south\nu10,Eve,east\nu9,Fay,east\n",
        events=E +
        "e10,u1,2025-03-01T10:00:00,2025-03-01T11:00:00,50,red;blue\n"
        "e9,u2,2025-03-01T10:00:00,2025-03-01T10:30:00,50.00,blue;red\n"
        "e10,u3,2025-03-01T11:00:00,2025-03-01T12:00:00,50.0,green\n"
        "e2,u4,2025-03-01T09:00:00,2025-03-01T10:00:00,25,green;red\n"
        "e100,u10,2025-03-02T08:00:00,2025-03-02T09:00:00,40,blue\n"
        "e11,u9,2025-03-02T08:00:00,2025-03-02T08:00:00,15,\n"
        "e12,u9,2025-03-02T08:30:00,2025-03-02T09:30:00,25,green\n"
        "e13,u4,2025-03-02T12:00:00,2025-03-02T13:00:00,25,blue;green\n"
        "e14,u3,2025-03-03T00:00:00,2025-03-03T00:00:15,0.25,red\n"
        "e15,u1,2025-03-03T00:00:00,2025-03-03T00:00:45,-0.25,\n"
        "e16,u3,2025-03-03T00:00:00,2025-03-03T00:01:30,0,\n",
        args=["--top", "4"]),
    # 4 unicode
    "unicode": dict(
        users=U + "u1,Jürgen Straße,Zürich\n u2 ,İlkay Şahin,東京\nu3,李 雷,Île-de-France\n"
                  "u4,Zoë 🎉,  zürich  \nu5,Ἀλέξανδρος,Zürich\n",
        events=E +
        "e1,u1,2025-03-01T10:00:00,2025-03-01T10:20:00,10.5,Straße;STRASSE;straße\n"
        "e2,u2,2025-03-01T10:10:00,2025-03-01T10:40:00,10.50,İzmir;izmir;IZMIR\n"
        "e3,u3,2025-03-01T10:15:00,2025-03-01T11:00:00,99.99,Café;CAFÉ;cafe\n"
        "e4,u4,2025-03-01T23:59:59,2025-03-02T00:00:59,7,ﬁle;FILE;Σίσυφος\n"
        "e5,u5,2025-03-02T00:00:00,2025-03-02T01:00:00,7.00,🎉party; 🎉PARTY ;ΣΊΣΥΦΟΣ\n"
        "é1,u1,2025-03-02T00:00:00,2025-03-02T00:10:00,7,über;Über;ÜBER\n"
        "z1, u2 ,2025-03-02T00:00:00,2025-03-02T00:05:00,3,　naïve　\n",
        args=[]),
    # 5 duplicate keys, unknown users, negative totals, --top 0
    "duplicates": dict(
        users=U + "u1,Old Name,north\nu2,Bea,south\n,Nobody,north\nu1,New Name,east\nu3,Cid,\n"
                  "u2,Bea Two,south\nu1,Newest,west\n",
        events=E +
        "e1,u1,2025-03-01T10:00:00,2025-03-01T12:00:00,100,a\n"
        "e1,u1,2025-03-01T11:00:00,2025-03-01T13:00:00,100,a\n"
        "e1,u2,2025-03-01T11:30:00,2025-03-01T11:45:00,-300,b\n"
        "e2,u404,2025-03-01T10:00:00,2025-03-01T10:00:00,5,c\n"
        "e3,u404,2025-03-01T10:30:00,2025-03-01T11:30:00,-5.5,c\n"
        "e4,u3,2025-03-01T10:45:00,2025-03-01T11:15:00,1,\n"
        "e5,u3,2025-03-01T11:15:00,2025-03-01T11:30:00,2,\n",
        args=["--top", "0"]),
    # 6 messy CSV: reordered + extra columns, quoted commas/newlines, short rows, blank lines, CRLF,
    #   every skip reason, month/year/leap-day gaps
    "messy": dict(
        users="region,extra,user_id,name\r\nnorth,x,u1,\"Smith, Ann\"\r\n\r\nsouth,y,u2\r\n"
              "east,z,u3,\"Multi\nLine\"\r\n",
        events="tags,amount,end,start,user_id,event_id,note\r\n"
               "\"a;b\",12.3,2023-12-31T23:30:00,2023-12-31T23:00:00,u1,e1,hello\r\n"
               "b,1.234,2024-01-01T01:00:00,2024-01-01T00:00:00,u1,e2,\r\n"
               "b,abc,2024-01-01T01:00:00,2024-01-01T00:00:00,u1,e3,\r\n"
               "b,1.,2024-01-01T01:00:00,2024-01-01T00:00:00,u1,e4,\r\n"
               "b,.5,2024-01-01T01:00:00,2024-01-01T00:00:00,u1,e5,\r\n"
               "b,+5,2024-01-01T01:00:00,2024-01-01T00:00:00,u1,e6,\r\n"
               "b,5,2024-01-01 01:00:00,2024-01-01T00:00:00,u1,e7,\r\n"
               "b,5,2024-01-01T24:00:00,2024-01-01T00:00:00,u1,e8,\r\n"
               "b,5,2024-01-01T01:00:60,2024-01-01T00:00:00,u1,e9,\r\n"
               "b,5,2023-02-29T01:00:00,2023-02-29T00:00:00,u1,e10,\r\n"
               "\r\n"
               "c, 7 ,2024-02-29T12:00:00,2024-02-29T11:00:00, u2 , e11 ,\r\n"
               "c,8,2024-03-01T00:00:00,2024-02-29T23:00:00,u3\r\n"
               "c,-0.5,2024-03-02T00:00:00,2024-03-01T00:00:00,u3,e12\r\n"
               "c,-0,2024-03-02T00:00:00,2024-03-01T00:00:00,u9,e13\r\n",
        args=["--top", "3"]),
}
GENERATED = {
    # name: (size, seed, args)
    "gen_small": ("small", 4242, ["--top", "5"]),
    "gen_medium": ("medium", 7777, []),
}


def run_starter(users, events, args):
    p = subprocess.run([sys.executable, os.path.join(STARTER, "activity.py"), users, events] + args,
                       capture_output=True, check=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    return p.stdout


def main():
    shutil.rmtree(CASES, ignore_errors=True)
    for name, c in HAND.items():
        d = os.path.join(CASES, name)
        os.makedirs(d)
        for fn in ("users", "events"):
            with open(os.path.join(d, fn + ".csv"), "w", encoding="utf-8", newline="") as f:
                f.write(c[fn])
        json.dump(c["args"], open(os.path.join(d, "args.json"), "w"))
    for name, (size, seed, args) in GENERATED.items():
        d = os.path.join(CASES, name)
        subprocess.run([sys.executable, os.path.join(STARTER, "gen_data.py"), "--size", size, "--seed", str(seed),
                        "--out", d], check=True, capture_output=True)
        json.dump(args, open(os.path.join(d, "args.json"), "w"))
    for name in sorted(os.listdir(CASES)):
        d = os.path.join(CASES, name)
        out = run_starter(f"{d}/users.csv", f"{d}/events.csv", json.load(open(f"{d}/args.json")))
        open(f"{d}/expected.txt", "wb").write(out)
        print(name, len(out), "bytes")
    if "--no-large" not in sys.argv:
        tmp = os.path.join(HERE, "_large_tmp")
        subprocess.run([sys.executable, os.path.join(STARTER, "gen_data.py"), "--size", "large", "--seed",
                        str(LARGE_SEED), "--out", tmp], check=True, capture_output=True)
        out = run_starter(f"{tmp}/users.csv", f"{tmp}/events.csv", [])
        open(os.path.join(HERE, "large_expected.txt"), "wb").write(out)
        shutil.rmtree(tmp)
        print("large", len(out), "bytes")


if __name__ == "__main__":
    main()
