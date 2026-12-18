#!/usr/bin/env python3
"""merge3.py - three-way line merge, output-compatible with `git merge-file -p`."""
import sys

MARK = 7


def split_lines(data):
    """Split bytes into lines, each keeping its trailing b'\\n' (the last one may lack it)."""
    lines, start = [], 0
    while True:
        j = data.find(b"\n", start)
        if j < 0:
            break
        lines.append(data[start:j + 1])
        start = j + 1
    if start < len(data):
        lines.append(data[start:])
    return lines


def myers_matches(a, b):
    """Return the matched index pairs of a minimal (LCS) line diff of a -> b (Myers O(ND))."""
    n, m = len(a), len(b)
    pre = 0
    while pre < n and pre < m and a[pre] == b[pre]:
        pre += 1
    suf = 0
    while suf < n - pre and suf < m - pre and a[n - 1 - suf] == b[m - 1 - suf]:
        suf += 1
    A, B = a[pre:n - suf], b[pre:m - suf]
    N, M = len(A), len(B)
    pairs = [(i, i) for i in range(pre)]
    mid = []
    if N and M:
        # forward greedy Myers; trace[d][k + d] = furthest x on diagonal k after d edits
        v = {1: 0}
        trace = []
        for d in range(N + M + 1):
            row = [0] * (2 * d + 1)
            nv = {}
            found = False
            for k in range(-d, d + 1, 2):
                if k == -d or (k != d and v[k - 1] < v[k + 1]):
                    x = v[k + 1]
                else:
                    x = v[k - 1] + 1
                y = x - k
                while x < N and y < M and A[x] == B[y]:
                    x += 1
                    y += 1
                nv[k] = x
                row[k + d] = x
                if x >= N and y >= M:
                    found = True
                    break
            trace.append(row)
            v = nv
            if found:
                break
        # backtrack from (N, M)
        x, y = N, M
        for d in range(len(trace) - 1, 0, -1):
            k = x - y
            prev = trace[d - 1]
            if k == -d or (k != d and prev[k - 1 + d - 1] < prev[k + 1 + d - 1]):
                pk = k + 1
                px = prev[pk + d - 1]
                sx = px
            else:
                pk = k - 1
                px = prev[pk + d - 1]
                sx = px + 1
            while x > sx:
                x -= 1
                y -= 1
                mid.append((x, y))
            x, y = px, px - pk
        while x > 0 and y > 0:
            x -= 1
            y -= 1
            mid.append((x, y))
        mid.reverse()
    pairs += [(pre + i, pre + j) for i, j in mid]
    pairs += [(n - suf + i, m - suf + i) for i in range(suf)]
    return pairs


def hunks(a, b):
    """Diff a -> b as a list of (i1, chg1, i2, chg2): a[i1:i1+chg1] replaced by b[i2:i2+chg2]."""
    out, pi, pj = [], 0, 0
    for i, j in myers_matches(a, b) + [(len(a), len(b))]:
        if i > pi or j > pj:
            out.append((pi, i - pi, pj, j - pj))
        pi, pj = i + 1, j + 1
    return out


def is_eol_crlf(lines, i):
    n = len(lines)
    if i < n - 1:
        return 1 if lines[i].endswith(b"\r\n") else 0
    if n == 0:
        return -1
    if lines[i].endswith(b"\n"):
        return 1 if lines[i].endswith(b"\r\n") else 0
    if i == 0:
        return -1
    return 1 if lines[i - 1].endswith(b"\r\n") else 0


def needs_cr(base, l1, l2, m):
    r = is_eol_crlf(l1, m["i1"] - 1 if m["i1"] else 0)
    if r:
        r = is_eol_crlf(l2, m["i2"] - 1 if m["i2"] else 0)
    if r:
        r = is_eol_crlf(base, 0)
    return 0 if r < 0 else r


def copy(lines, i, count, cr, add_nl):
    if count < 1:
        return b""
    s = b"".join(lines[i:i + count])
    if add_nl and not s.endswith(b"\n"):
        s += b"\r\n" if cr else b"\n"
    return s


def merge(base, l1, l2, diff3=False, favor=0, names=(b"", b"", b"")):
    """Return (merged bytes, number of conflicts)."""
    x1, x2 = hunks(base, l1), hunks(base, l2)
    if not x1:
        return b"".join(l2), 0
    if not x2:
        return b"".join(l1), 0
    zealous = not diff3
    ms = []

    def append(mode, i0, c0, i1, c1, i2, c2):
        if ms:
            m = ms[-1]
            if i1 <= m["i1"] + m["c1"] or i2 <= m["i2"] + m["c2"]:
                if mode != m["mode"]:
                    m["mode"] = 0
                m["c0"] = i0 + c0 - m["i0"]
                m["c1"] = i1 + c1 - m["i1"]
                m["c2"] = i2 + c2 - m["i2"]
                return
        ms.append(dict(mode=mode, i0=i0, c0=c0, i1=i1, c1=c1, i2=i2, c2=c2))

    p, q = 0, 0
    while p < len(x1) and q < len(x2):
        a, b = x1[p], x2[q]
        if a[0] + a[1] < b[0]:
            append(1, a[0], a[1], a[2], a[3], b[2] - b[0] + a[0], a[1])
            p += 1
            continue
        if b[0] + b[1] < a[0]:
            append(2, b[0], b[1], a[2] - a[0] + b[0], b[1], b[2], b[3])
            q += 1
            continue
        if (a[0] != b[0] or a[1] != b[1] or a[3] != b[3]
                or l1[a[2]:a[2] + a[3]] != l2[b[2]:b[2] + b[3]]):
            off = a[0] - b[0]
            ffo = off + a[1] - b[1]
            i0, i1, i2 = a[0], a[2], b[2]
            if off > 0:
                i0 -= off
                i1 -= off
            else:
                i2 += off
            c0 = a[0] + a[1] - i0
            c1 = a[2] + a[3] - i1
            c2 = b[2] + b[3] - i2
            if ffo < 0:
                c0 -= ffo
                c1 -= ffo
            else:
                c2 += ffo
            append(0, i0, c0, i1, c1, i2, c2)
        e1, e2 = a[0] + a[1], b[0] + b[1]
        if e1 >= e2:
            q += 1
        if e2 >= e1:
            p += 1
    while p < len(x1):
        a = x1[p]
        append(1, a[0], a[1], a[2], a[3], a[0] + len(l2) - len(base), a[1])
        p += 1
    while q < len(x2):
        b = x2[q]
        append(2, b[0], b[1], b[0] + len(l1) - len(base), b[1], b[2], b[3])
        q += 1

    if zealous:
        refined = []
        for m in ms:
            if m["mode"] != 0 or m["c1"] == 0 or m["c2"] == 0:
                refined.append(m)
                continue
            s1 = l1[m["i1"]:m["i1"] + m["c1"]]
            s2 = l2[m["i2"]:m["i2"] + m["c2"]]
            sub = hunks(s1, s2)
            if not sub:
                m["mode"] = 4
                refined.append(m)
                continue
            for h in sub:
                n = dict(m)
                n.update(mode=0, i1=h[0] + m["i1"], c1=h[1], i2=h[2] + m["i2"], c2=h[3])
                refined.append(n)
        ms = refined
        k = 0
        while k + 1 < len(ms):
            m, nx = ms[k], ms[k + 1]
            begin, end = m["i1"] + m["c1"], nx["i1"]
            if m["mode"] != 0 or nx["mode"] != 0 or (
                    end - begin > 3 and any(ch < 128 and chr(ch).isalnum()
                                            for ln in l1[begin:end] for ch in ln)):
                k += 1
            else:
                m["c1"] = nx["i1"] + nx["c1"] - m["i1"]
                m["c2"] = nx["i2"] + nx["c2"] - m["i2"]
                del ms[k + 1]

    out, i = [], 0
    for m in ms:
        if favor and m["mode"] == 0:
            m["mode"] = favor
        if m["mode"] == 0:
            cr = needs_cr(base, l1, l2, m)
            eol = b"\r\n" if cr else b"\n"
            out.append(copy(l1, i, m["i1"] - i, 0, 0))
            out.append(b"<" * MARK + (b" " + names[0] if names[0] is not None else b"") + eol)
            out.append(copy(l1, m["i1"], m["c1"], cr, 1))
            if diff3:
                out.append(b"|" * MARK + (b" " + names[1] if names[1] is not None else b"") + eol)
                out.append(copy(base, m["i0"], m["c0"], cr, 1))
            out.append(b"=" * MARK + eol)
            out.append(copy(l2, m["i2"], m["c2"], cr, 1))
            out.append(b">" * MARK + (b" " + names[2] if names[2] is not None else b"") + eol)
        elif m["mode"] & 3:
            out.append(copy(l1, i, m["i1"] - i, 0, 0))
            if m["mode"] & 1:
                out.append(copy(l1, m["i1"], m["c1"], needs_cr(base, l1, l2, m), m["mode"] & 2))
            if m["mode"] & 2:
                out.append(copy(l2, m["i2"], m["c2"], 0, 0))
        else:
            continue
        i = m["i1"] + m["c1"]
    out.append(copy(l1, i, len(l1) - i, 0, 0))
    return b"".join(out), sum(1 for m in ms if m["mode"] == 0)


USAGE = "usage: merge3.py [--diff3] [--ours|--theirs|--union] [-L <label>]... CURRENT BASE OTHER\n"


def main(argv):
    diff3, favor, labels, files = False, 0, [], []
    k = 0
    while k < len(argv):
        a = argv[k]
        if a == "--diff3":
            diff3 = True
        elif a in ("--ours", "--theirs", "--union"):
            favor = {"--ours": 1, "--theirs": 2, "--union": 3}[a]
        elif a == "-L":
            if k + 1 >= len(argv) or len(labels) == 3:
                sys.stderr.write(USAGE)
                return 129
            labels.append(argv[k + 1])
            k += 1
        elif a.startswith("-") and a != "-":
            sys.stderr.write(USAGE)
            return 129
        else:
            files.append(a)
        k += 1
    if len(files) != 3:
        sys.stderr.write(USAGE)
        return 129
    data = []
    for f in files:
        try:
            with open(f, "rb") as fh:
                data.append(fh.read())
        except OSError as e:
            sys.stderr.write(f"error: cannot read {f}: {e.strerror}\n")
            return 255
    names = [l.encode("utf-8", "surrogateescape") for l in labels]
    names += [f.encode("utf-8", "surrogateescape") for f in files[len(names):]]
    out, n = merge(split_lines(data[1]), split_lines(data[0]), split_lines(data[2]),
                   diff3=diff3, favor=favor, names=tuple(names))
    sys.stdout.buffer.write(out)
    sys.stdout.buffer.flush()
    return min(n, 127)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
