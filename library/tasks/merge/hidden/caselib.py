"""Build-time helpers (not used by grade.py): random case generator, LCS-uniqueness check, git oracle."""
import os, random, subprocess, sys, tempfile, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "..", "..", "reference", "merge", "merge3.py")


def load_ref():
    spec = importlib.util.spec_from_file_location("ref_merge3", REF)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def lcs_unique(a, b, limit=400):
    """True if the set of matched pairs of a maximum common subsequence of a, b is unique."""
    if len(a) > limit or len(b) > limit:
        return None
    n, m = len(a), len(b)
    L = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        Li, Li1, ai = L[i], L[i + 1], a[i]
        for j in range(m - 1, -1, -1):
            Li[j] = Li1[j + 1] + 1 if ai == b[j] else max(Li1[j], Li[j + 1])
    i = j = 0
    while L[i][j] > 0:
        need = L[i][j]
        cands = [(p, q) for p in range(i, n) for q in range(j, m)
                 if a[p] == b[q] and L[p + 1][q + 1] + 1 == need]
        # every candidate is the first pair of some maximum matching
        if len(cands) != 1:
            return False
        i, j = cands[0][0] + 1, cands[0][1] + 1
    return True


class Recorder:
    """Wrap ref.hunks so every diff the merge performs is checked for a unique LCS matching."""
    def __init__(self, ref):
        self.ref, self.orig, self.ok = ref, ref.hunks, True

    def __enter__(self):
        def h(a, b):
            u = lcs_unique(a, b)
            if u is not True:
                self.ok = False
            return self.orig(a, b)
        self.ref.hunks = h
        return self

    def __exit__(self, *e):
        self.ref.hunks = self.orig


def git_merge(cur, base, oth, args, names=("current.txt", "base.txt", "other.txt")):
    d = tempfile.mkdtemp(prefix="mg-")
    for n, data in zip(names, (cur, base, oth)):
        open(os.path.join(d, n), "wb").write(data)
    p = subprocess.run(["git", "merge-file", "-p"] + args + list(names), cwd=d, capture_output=True)
    for n in names:
        os.unlink(os.path.join(d, n))
    os.rmdir(d)
    return p.stdout, p.returncode


def ref_merge(ref, cur, base, oth, args, names=("current.txt", "base.txt", "other.txt")):
    diff3 = "--diff3" in args
    favor = 0
    for a, f in (("--ours", 1), ("--theirs", 2), ("--union", 3)):
        if a in args:
            favor = f
    labels = [args[i + 1].encode() for i, a in enumerate(args) if a == "-L"]
    labels += [n.encode() for n in names[len(labels):]]
    out, n = ref.merge(ref.split_lines(base), ref.split_lines(cur), ref.split_lines(oth),
                       diff3=diff3, favor=favor, names=tuple(labels))
    return out, min(n, 127)


VOCAB_COMMON = [b"", b"}", b"{", b"    }", b"---", b"  ", b"#", b"return x;", b"end", b"*/"]


def rand_line(r, tag):
    k = r.random()
    if k < 0.22:
        return r.choice(VOCAB_COMMON)
    if k < 0.30:
        return r.choice([b"alpha", b"beta", b"gamma", b"delta"])
    return b"%s%d %s" % (tag, r.randrange(10**6), r.choice([b"foo", b"bar = 1", b"call(x)", b"# note"]))


def gen_case(r, size=None):
    n = size if size is not None else r.choice([0, 1, 2, 3, 5, 8, 12, 20, 30])
    base = [rand_line(r, b"b") for _ in range(n)]

    def edit(lines, tag, shared):
        lines = list(lines)
        for _ in range(r.choice([0, 1, 1, 2, 3, 4])):
            op = r.random()
            pos = r.randrange(len(lines) + 1)
            if op < 0.3 and shared:
                # apply a shared edit (same as other side) to create identical / overlapping changes
                pos2, ins = shared[r.randrange(len(shared))]
                pos = min(pos2, len(lines))
                lines[pos:pos] = ins
            elif op < 0.55:
                ins = [rand_line(r, tag) for _ in range(r.randint(1, 3))]
                lines[pos:pos] = ins
            elif op < 0.8 and lines:
                ln = r.randint(1, 3)
                ins = [rand_line(r, tag) for _ in range(r.randint(1, 3))]
                lines[pos:pos + ln] = ins
            elif lines:
                del lines[pos:pos + r.randint(1, 2)]
        return lines
    shared = [(r.randrange(n + 1), [rand_line(r, b"s") for _ in range(r.randint(1, 2))]) for _ in range(2)]
    cur, oth = edit(base, b"c", shared), edit(base, b"t", shared)
    crlf = r.random() < 0.15
    eol = b"\r\n" if crlf else b"\n"

    def render(lines, which):
        data = b"".join(l + eol for l in lines)
        if lines and r.random() < 0.12:
            data = data[:-len(eol)]      # no newline at end of file
        if lines and crlf and r.random() < 0.15:
            data = data.replace(b"\r\n", b"\n", 1)   # mixed endings
        return data
    b, c, o = render(base, 0), render(cur, 1), render(oth, 2)
    args = []
    if r.random() < 0.35:
        args.append("--diff3")
    k = r.random()
    if k < 0.08:
        args.append("--ours")
    elif k < 0.16:
        args.append("--theirs")
    elif k < 0.26:
        args.append("--union")
    if r.random() < 0.2:
        nl = r.randint(1, 3)
        args = args + [x for lab in ["mine", "orig base", "feature/x"][:nl] for x in ("-L", lab)]
    return c, b, o, args
