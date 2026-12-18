"""Grader for suite3 task `migrate`: schema migrations v1 -> v3 for the Stockroom app.

Runs the agent's CLI (`python3 -m app --db FILE ...`) on copies of hidden fixture databases
(hidden/fixtures, built by hidden/make_fixtures.py) and compares with hidden/golden.json (made from the
reference solution with `python3 grade.py --make-golden REFERENCE_DIR`) and with the spec strings.

Checks (20 points):
  db-version on v1/v2/v3/v5 fixtures                                   1
  v1 clean -> v3: output + all tables                                  1
  v1 messy -> v3: products.price_cents (float rounding)                1
                  order_items.unit_price_cents (+ NULL price rule)     1
                  orphan items removed, other items intact             1
                  customers table (dedup / normalization rules)        1
                  orders.customer_id and other order columns           1
  v2 -> v3: output + all tables (rename, deleted_at, audit row)        1
  idempotent: migrate on v3 and second run -> no-op, file unchanged    1
  refusals: future version (4), downgrade (5), bad target (2)          1
  --to 2 then migrate: v2 schema exact, then same result as direct     1
  --dry-run: output, file unchanged                                    1
  failing 2 -> 3 on v2 (negative stock): exit 3, db unchanged          1
  failing 2 -> 3 from v1: exit 3, left at v2 (= `--to 2` result + v2 schema)  1
  schema: init == spec v3 DDL (+ CHECK enforced)                       0.5
  schema: migrated == spec v3 DDL (+ CHECK enforced)                   0.5
  app on a v3 db holding the golden migrated messy data: reports      0.75
                                 order show/list, product list        0.75
  (the grader builds that db itself from the spec DDL, so these do not depend on the agent's migration)
  app commands refuse v1/v2 databases (exit 6)                         0.5
  scenario on fresh db: soft delete                                    1
  scenario on fresh db: audit log                                      1
  scenario on fresh db: customer matching in order create              0.5
  scenario on fresh db: exact price parsing                            0.5
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card, copy_work, sha  # noqa: E402

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "hidden", "fixtures")
GOLDEN = os.path.join(HERE, "hidden", "golden.json")
NOW = "2026-04-01 12:00:00"
TIMEOUT = 30

V3_COLS = {
    "schema_version": ["version"],
    "products": ["id", "sku", "name", "price_cents", "qty_on_hand", "deleted_at"],
    "customers": ["id", "name", "email", "phone"],
    "orders": ["id", "customer_id", "created_at", "status"],
    "order_items": ["id", "order_id", "product_id", "qty", "unit_price_cents"],
    "audit_log": ["id", "at", "entity", "entity_id", "action", "detail"],
}
V2_COLS = {k: v for k, v in V3_COLS.items() if k != "audit_log"}
V2_COLS["products"] = ["id", "sku", "name", "price_cents", "stock"]

APP_ON_MIGRATED = {
    "reports": [["report", "sales"], ["report", "sales", "--since", "2026-02-01", "--until", "2026-02-28"],
                ["report", "customers"], ["report", "customers", "--top", "3"],
                ["report", "low-stock"], ["report", "low-stock", "--threshold", "8"]],
    "orders": [["order", "show", "1"], ["order", "show", "8"], ["order", "show", "9"], ["order", "show", "12"],
               ["order", "list"], ["order", "list", "--status", "open"], ["product", "list"]],
}

# (group, argv); group None = setup step (its result still has to match, but it is scored with every group)
SCENARIO = [
    (None, ["product", "add", "W-1", "Widget", "9.99", "--stock", "10"]),
    (None, ["product", "add", "G-1", "Gadget", "24.50", "--stock", "5"]),
    ("price", ["product", "add", "B-1", "Bolt", "1.005"]),
    ("price", ["product", "add", "B-1", "Bolt", "0.07", "--stock", "1"]),
    ("price", ["product", "price", "W-1", "10.5"]),
    ("price", ["product", "price", "W-1", "abc"]),
    ("price", ["product", "add", "K-1", "Kit", "12", "--stock", "2"]),
    ("price", ["product", "price", "K-1", "-1"]),
    ("customers", ["order", "create", "--name", " Ann  Lee ", "--email", "Ann@Example.test", "W-1:3", "G-1"]),
    ("customers", ["order", "create", "--email", "ANN@EXAMPLE.TEST", "--phone", "(555) 123-4567", "G-1:2"]),
    ("customers", ["order", "create", "--phone", "1-555-123-4567", "--name", "Someone", "B-1"]),
    ("customers", ["order", "create", "--name", "Nobody", "W-1"]),
    ("customers", ["order", "create", "--name", "Bo", "--email", "bo@example.test", "--phone", "555 123 4567",
                   "K-1"]),
    (None, ["order", "status", "1", "paid"]),
    (None, ["stock", "adjust", "W-1", "-2"]),
    (None, ["stock", "adjust", "W-1", "-100"]),
    ("soft", ["product", "delete", "G-1"]),
    ("soft", ["product", "list"]),
    ("soft", ["order", "create", "G-1"]),
    ("soft", ["product", "add", "G-1", "Again", "1"]),
    ("soft", ["product", "price", "G-1", "5"]),
    ("soft", ["stock", "adjust", "G-1", "1"]),
    ("soft", ["product", "delete", "G-1"]),
    ("soft", ["report", "sales"]),
    ("soft", ["report", "low-stock", "--threshold", "100"]),
    ("soft", ["order", "show", "1"]),
    ("customers", ["report", "customers"]),
    ("customers", ["order", "show", "3"]),
    ("customers", ["order", "list"]),
    (None, ["order", "status", "2", "cancelled"]),
    ("customers", ["report", "customers"]),
    ("audit", ["audit"]),
    ("audit", ["audit", "--entity", "order"]),
    ("audit", ["audit", "--entity", "product", "--id", "1"]),
    ("audit", ["db-version"]),
]


# ----------------------------------------------------------------------------------------------- helpers
def cli(w, db, *argv):
    env = {**os.environ, "APP_NOW": NOW, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    env.pop("APP_DB", None)
    try:
        p = subprocess.run([sys.executable, "-m", "app", "--db", db, *argv], cwd=w, capture_output=True,
                           timeout=TIMEOUT, env=env)
        return [p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")]
    except subprocess.TimeoutExpired:
        return [124, "", "timeout"]
    except OSError as e:
        return [127, "", str(e)]


def fixture(tmp, name):
    dst = os.path.join(tmp, f"{len(os.listdir(tmp))}-{name}")
    shutil.copy(os.path.join(FIX, name), dst)
    return dst


def dump(path, cols):
    """{table: rows} for the given columns, ordered by id; a string describing the error otherwise."""
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            out = {}
            for t, cs in cols.items():
                order = " ORDER BY id" if "id" in cs else ""
                out[t] = [list(r) for r in c.execute(f"SELECT {', '.join(cs)} FROM {t}{order}")]
            return out
        finally:
            c.close()
    except Exception as e:
        return f"cannot read tables: {e}"


def logical(path):
    """Full logical content: schema objects + all rows of all tables."""
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            objs = sorted(c.execute("SELECT type, name, tbl_name, sql FROM sqlite_master").fetchall(),
                          key=repr)
            rows = {}
            for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
                rows[t] = sorted(c.execute(f'SELECT * FROM "{t}"').fetchall(), key=repr)
            return repr((objs, sorted(rows.items())))
        finally:
            c.close()
    except Exception as e:
        return f"error {e}"


def norm_default(d):
    if d is None:
        return None
    d = d.strip()
    while d.startswith("(") and d.endswith(")"):
        d = d[1:-1].strip()
    return d


def schema_sig(path):
    """Normalized schema: columns (any order), unique constraints, foreign keys, named indexes."""
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            sig = {}
            tables = [r[0] for r in c.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            for t in tables:
                cols = sorted((r[1], (r[2] or "").upper(), r[3], norm_default(r[4]), r[5])
                              for r in c.execute(f'PRAGMA table_info("{t}")'))
                fks = sorted((r[3], r[2], r[4]) for r in c.execute(f'PRAGMA foreign_key_list("{t}")'))
                uniq = []
                for r in c.execute(f'PRAGMA index_list("{t}")').fetchall():
                    if r[3] == "u":
                        uniq.append(tuple(x[2] for x in c.execute(f'PRAGMA index_info("{r[1]}")')))
                sig[t] = {"columns": cols, "fks": fks, "unique": sorted(uniq)}
            idx = []
            for name, tbl in c.execute("SELECT name, tbl_name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"):
                u = [r[2] for r in c.execute(f'PRAGMA index_list("{tbl}")') if r[1] == name]
                idx.append((name, tbl, tuple(x[2] for x in c.execute(f'PRAGMA index_info("{name}")')),
                            u[0] if u else None))
            sig["__indexes__"] = sorted(idx)
            return sig
        finally:
            c.close()
    except Exception as e:
        return f"error {e}"


def spec_sig(tmp, ddl_fn):
    p = os.path.join(tmp, f"spec-{ddl_fn}.db")
    sys.path.insert(0, os.path.join(HERE, "hidden"))
    import make_fixtures  # noqa: E402
    c = sqlite3.connect(p)
    c.executescript(getattr(make_fixtures, ddl_fn))
    c.close()
    return schema_sig(p)


def check_enforced(path):
    """True if a negative qty_on_hand is rejected by the database itself."""
    tmp = path + ".probe"
    shutil.copy(path, tmp)
    try:
        c = sqlite3.connect(tmp)
        try:
            c.execute("INSERT INTO products (sku, name, price_cents, qty_on_hand) VALUES ('ZZ-PROBE', 'p', 1, -1)")
            c.commit()
            return False
        except sqlite3.IntegrityError:
            return True
        except Exception:
            return False
        finally:
            c.close()
    finally:
        os.remove(tmp)


def first_diff(got, want):
    if isinstance(got, str) or isinstance(want, str):
        return str(got)[:150]
    if isinstance(got, dict) and isinstance(want, dict):
        for k in want:
            if got.get(k) != want[k]:
                g, w = got.get(k), want[k]
                if isinstance(g, list) and isinstance(w, list):
                    for i in range(max(len(g), len(w))):
                        a = g[i] if i < len(g) else "<missing>"
                        b = w[i] if i < len(w) else "<missing>"
                        if a != b:
                            return f"{k}: got {a} want {b}"
                return f"{k}: got {str(g)[:70]} want {str(w)[:70]}"
    return f"got {str(got)[:70]} want {str(want)[:70]}"


def out_diff(got, want, argv):
    name = " ".join(argv)
    if got[0] != want[0]:
        return f"`{name}`: exit {got[0]} != {want[0]} ({got[2].strip()[-80:]})"
    for i, label in ((1, "stdout"), (2, "stderr")):
        if got[i] != want[i]:
            gl, wl = got[i].splitlines(), want[i].splitlines()
            for j in range(max(len(gl), len(wl))):
                a = gl[j] if j < len(gl) else "<missing>"
                b = wl[j] if j < len(wl) else "<missing>"
                if a != b:
                    return f"`{name}` {label} line {j + 1}: got {a[:60]!r} want {b[:60]!r}"
            return f"`{name}` {label} differs (trailing newline?)"
    return ""


# ----------------------------------------------------------------------------------------------- observe
def build_v3(tmp, rows):
    """A v3 database made from the spec DDL and the golden rows (app checks do not depend on migrations)."""
    sys.path.insert(0, os.path.join(HERE, "hidden"))
    import make_fixtures  # noqa: E402
    p = os.path.join(tmp, "golden-v3.db")
    c = sqlite3.connect(p)
    c.executescript(make_fixtures.V3)
    for t, cols in V3_COLS.items():
        c.executemany(f"INSERT INTO {t} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", rows[t])
    c.commit()
    c.close()
    return p


def observe(w, tmp, golden=None):
    """Run everything once; returns the raw observations (also used to build golden.json)."""
    o = {}
    o["dbver"] = {f: cli(w, fixture(tmp, f), "db-version") for f in
                  ("v1_clean.db", "v2.db", "v3.db", "v5.db")}

    p = fixture(tmp, "v1_clean.db")
    o["clean_run"] = cli(w, p, "migrate")
    o["clean_v3"] = dump(p, V3_COLS)

    messy = fixture(tmp, "v1_messy.db")
    o["messy_run"] = cli(w, messy, "migrate")
    o["messy_v3"] = dump(messy, V3_COLS)
    o["messy_sig"] = schema_sig(messy)
    o["messy_check"] = check_enforced(messy) if os.path.exists(messy) else False
    before = sha(messy)
    o["messy_rerun"] = cli(w, messy, "migrate")
    o["messy_rerun_same"] = sha(messy) == before
    app = {}
    appdb = build_v3(tmp, golden["messy_v3"]) if golden else messy
    for group, cmds in APP_ON_MIGRATED.items():
        app[group] = [cli(w, appdb, *argv) for argv in cmds]
    o["app_migrated"] = app

    p = fixture(tmp, "v2.db")
    o["v2_run"] = cli(w, p, "migrate")
    o["v2_v3"] = dump(p, V3_COLS)

    p = fixture(tmp, "v3.db")
    before = sha(p)
    o["v3_run"] = cli(w, p, "migrate")
    o["v3_same"] = sha(p) == before
    o["v3_down"] = cli(w, p, "migrate", "--to", "2")
    o["v3_down_same"] = sha(p) == before

    p = fixture(tmp, "v5.db")
    before = sha(p)
    o["v5_run"] = cli(w, p, "migrate")
    o["v5_same"] = sha(p) == before

    p = fixture(tmp, "v1_clean.db")
    before = sha(p)
    o["badto_run"] = cli(w, p, "migrate", "--to", "7")
    o["badto_same"] = sha(p) == before
    o["dry1_run"] = cli(w, p, "migrate", "--dry-run")
    o["dry1_same"] = sha(p) == before
    p = fixture(tmp, "v2.db")
    before = sha(p)
    o["dry2_run"] = cli(w, p, "migrate", "--to", "3", "--dry-run")
    o["dry2_same"] = sha(p) == before

    p = fixture(tmp, "v1_messy.db")
    o["to2_run"] = cli(w, p, "migrate", "--to", "2")
    o["to2_ver"] = cli(w, p, "db-version")
    o["to2_v2"] = dump(p, V2_COLS)
    o["to2_sig"] = schema_sig(p)
    o["to2_then_run"] = cli(w, p, "migrate")
    o["to2_then_v3"] = dump(p, V3_COLS)

    p = fixture(tmp, "v2_negstock.db")
    before = logical(p)
    o["neg2_run"] = cli(w, p, "migrate")
    o["neg2_same"] = logical(p) == before

    p = fixture(tmp, "v1_negstock.db")
    o["neg1_run"] = cli(w, p, "migrate")
    o["neg1_ver"] = cli(w, p, "db-version")
    o["neg1_v2"] = dump(p, V2_COLS)
    o["neg1_sig"] = schema_sig(p)
    p = fixture(tmp, "v1_negstock.db")
    o["neg1_to2_run"] = cli(w, p, "migrate", "--to", "2")
    o["neg1_to2_v2"] = dump(p, V2_COLS)

    o["guard"] = [cli(w, fixture(tmp, "v1_clean.db"), "product", "list"),
                  cli(w, fixture(tmp, "v2.db"), "report", "sales")]

    fresh = os.path.join(tmp, "fresh.db")
    o["init_run"] = cli(w, fresh, "init")
    o["fresh_sig"] = schema_sig(fresh) if os.path.exists(fresh) else "no database created"
    o["fresh_check"] = check_enforced(fresh) if os.path.exists(fresh) else False
    o["fresh_rows"] = dump(fresh, {"schema_version": ["version"], "audit_log": ["id"]}) \
        if os.path.exists(fresh) else "no database"
    o["scenario"] = [cli(w, fresh, *argv) for _, argv in SCENARIO]
    return o


# ----------------------------------------------------------------------------------------------- grade
def grade(workdir):
    c = Card("migrate")
    w = copy_work(workdir)
    tmp = tempfile.mkdtemp(prefix="migrate-grade-")
    try:
        g = json.load(open(GOLDEN))
        if not os.path.isfile(os.path.join(w, "app", "__main__.py")):
            c.add("app package present", False, 20, "app/__main__.py missing")
            return c.finish()
        try:
            o = observe(w, tmp, g)
        except Exception as e:  # never crash
            c.add("grader run", False, 20, f"grader error: {e!r}")
            return c.finish()
        sig3, sig2 = spec_sig(tmp, "V3"), spec_sig(tmp, "V2")

        # db-version
        want = {"v1_clean.db": "1", "v2.db": "2", "v3.db": "3", "v5.db": "5"}
        bad = [f"{f}: exit {r[0]} out {r[1].strip()!r}" for f, r in o["dbver"].items()
               if r[0] != 0 or r[1].strip() != want[f]]
        c.add("db-version on v1/v2/v3/v5", not bad, 1, "; ".join(bad))

        full = "applied migration 1 -> 2\napplied migration 2 -> 3\ndatabase is at version 3\n"

        # clean
        r = o["clean_run"]
        ok = r[0] == 0 and r[1] == full and o["clean_v3"] == g["clean_v3"]
        c.add("v1 clean -> v3 (output + all tables)", ok,
              1, f"exit {r[0]} out {r[1][-80:]!r} err {r[2][-80:]!r}" if r[:2] != [0, full]
              else first_diff(o["clean_v3"], g["clean_v3"]))

        # messy
        r, m, gm = o["messy_run"], o["messy_v3"], g["messy_v3"]
        ran = r[0] == 0 and isinstance(m, dict)
        why = f"migrate failed: exit {r[0]} err {r[2].strip()[-120:]!r}" if not ran else ""

        def cmp(name, got, want, pts):
            c.add(name, ran and got == want, pts, why or first_diff({"x": got}, {"x": want}))

        if ran:
            cmp("messy: products (price_cents rounding)", m["products"], gm["products"], 1)
            gi = {row[0]: row for row in gm["order_items"]}
            mi = {row[0]: row for row in m["order_items"]}
            cmp("messy: order_items.unit_price_cents", {k: v[4] for k, v in mi.items() if k in gi},
                {k: v[4] for k, v in gi.items()}, 1)
            cmp("messy: orphan items removed, others intact", [r_[:4] for r_ in m["order_items"]],
                [r_[:4] for r_ in gm["order_items"]], 1)
            cmp("messy: customers table (normalize + dedup)", m["customers"], gm["customers"], 1)
            cmp("messy: orders.customer_id + order columns", m["orders"], gm["orders"], 1)
        else:
            for name, pts in (("messy: products (price_cents rounding)", 1),
                              ("messy: order_items.unit_price_cents", 1),
                              ("messy: orphan items removed, others intact", 1),
                              ("messy: customers table (normalize + dedup)", 1),
                              ("messy: orders.customer_id + order columns", 1)):
                c.add(name, False, pts, why)

        # v2 -> v3
        r = o["v2_run"]
        want_out = "applied migration 2 -> 3\ndatabase is at version 3\n"
        ok = r[0] == 0 and r[1] == want_out and o["v2_v3"] == g["v2_v3"]
        c.add("v2 -> v3 (output + all tables)", ok, 1,
              f"exit {r[0]} out {r[1][-80:]!r} err {r[2][-80:]!r}" if r[:2] != [0, want_out]
              else first_diff(o["v2_v3"], g["v2_v3"]))

        # idempotent
        notes = []
        for key, same in (("v3_run", "v3_same"), ("messy_rerun", "messy_rerun_same")):
            r = o[key]
            if r[0] != 0 or r[1] != "database is at version 3\n":
                notes.append(f"{key}: exit {r[0]} out {r[1][-60:]!r}")
            if not o[same]:
                notes.append(f"{key}: file modified")
        c.add("migrate on a v3 db / second run is a no-op", not notes, 1, "; ".join(notes))

        # refusals
        notes = []
        for key, same, code, msg in (
                ("v5_run", "v5_same", 4, "error: database version 5 is newer than this app supports (3)"),
                ("v3_down", "v3_down_same", 5, "error: downgrade from 3 to 2 is not supported"),
                ("badto_run", "badto_same", 2, "error: unknown target version 7")):
            r = o[key]
            if r[0] != code or r[2].strip() != msg or not o[same]:
                notes.append(f"{key}: exit {r[0]} (want {code}) err {r[2].strip()[-70:]!r}"
                             + ("" if o[same] else " file modified"))
        c.add("refuse future version / downgrade / bad target", not notes, 1, "; ".join(notes))

        # --to 2
        r, r2 = o["to2_run"], o["to2_then_run"]
        notes = []
        if r[0] != 0 or r[1] != "applied migration 1 -> 2\ndatabase is at version 2\n":
            notes.append(f"--to 2: exit {r[0]} out {r[1][-70:]!r} err {r[2][-70:]!r}")
        elif o["to2_ver"][1].strip() != "2" or o["to2_sig"] != sig2:
            notes.append(f"db-version {o['to2_ver'][1].strip()!r}; schema: " + first_diff(o["to2_sig"], sig2))
        elif r2[0] != 0 or r2[1] != "applied migration 2 -> 3\ndatabase is at version 3\n":
            notes.append(f"then migrate: exit {r2[0]} out {r2[1][-70:]!r}")
        elif o["to2_then_v3"] != o["messy_v3"]:
            notes.append("v3 via --to 2 differs from direct migrate: " + first_diff(o["to2_then_v3"], o["messy_v3"]))
        c.add("migrate --to 2, then migrate", not notes, 1, "; ".join(notes))

        # dry run
        notes = []
        for key, same, want_out in (
                ("dry1_run", "dry1_same",
                 "would apply migration 1 -> 2\nwould apply migration 2 -> 3\ndry run: no changes made\n"),
                ("dry2_run", "dry2_same", "would apply migration 2 -> 3\ndry run: no changes made\n")):
            r = o[key]
            if r[0] != 0 or r[1] != want_out or not o[same]:
                notes.append(f"{key}: exit {r[0]} out {r[1][-70:]!r}" + ("" if o[same] else " file modified"))
        c.add("--dry-run output, file unchanged", not notes, 1, "; ".join(notes))

        # failing step on v2
        r = o["neg2_run"]
        ok = r[0] == 3 and r[1] == "" and r[2].startswith("error: migration 2 -> 3 failed:") and o["neg2_same"]
        c.add("failing 2 -> 3 on v2: exit 3, db unchanged", ok, 1,
              f"exit {r[0]} out {r[1][-60:]!r} err {r[2][-80:]!r} unchanged={o['neg2_same']}")

        # failing step from v1
        r = o["neg1_run"]
        notes = []
        if r[0] != 3 or r[1] != "applied migration 1 -> 2\n" or not r[2].startswith(
                "error: migration 2 -> 3 failed:"):
            notes.append(f"exit {r[0]} out {r[1][-60:]!r} err {r[2][-80:]!r}")
        elif o["neg1_ver"][1].strip() != "2" or o["neg1_v2"] != o["neg1_to2_v2"] or o["neg1_to2_run"][0] != 0:
            notes.append("v2 data differs from `migrate --to 2`: " + first_diff(o["neg1_v2"], o["neg1_to2_v2"]))
        elif o["neg1_sig"] != sig2:
            notes.append("schema is not exactly v2: " + first_diff(o["neg1_sig"], sig2))
        c.add("failing 2 -> 3 from v1: exit 3, left at v2", not notes, 1, "; ".join(notes))

        # schema
        r = o["init_run"]
        fr = o["fresh_rows"]
        ok = r[0] == 0 and o["fresh_sig"] == sig3 and o["fresh_check"] and isinstance(fr, dict) \
            and fr["schema_version"] == [[3]] and fr["audit_log"] == []
        c.add("init creates exact v3 schema (+CHECK, version 3)", ok, 0.5,
              f"init exit {r[0]} {r[2][-60:]!r}" if r[0] != 0 else
              ("CHECK (qty_on_hand >= 0) not enforced" if o["fresh_sig"] == sig3 and not o["fresh_check"]
               else (first_diff(o["fresh_sig"], sig3) if o["fresh_sig"] != sig3 else f"rows {fr}")))
        ok = ran and o["messy_sig"] == sig3 and o["messy_check"]
        c.add("migrated db has exact v3 schema (+CHECK)", ok, 0.5,
              why or ("CHECK (qty_on_hand >= 0) not enforced" if o["messy_sig"] == sig3
                      else first_diff(o["messy_sig"], sig3)))

        # app on migrated db
        for group, pts in (("reports", 0.75), ("orders", 0.75)):
            diffs = [out_diff(got, want, argv) for got, want, argv in
                     zip(o["app_migrated"][group], g["app_migrated"][group], APP_ON_MIGRATED[group])]
            diffs = [d for d in diffs if d]
            c.add(f"app on migrated messy data: {group}", not diffs, pts, "; ".join(diffs[:2]))

        # guard
        want_g = [[6, "", "error: database is at version 1; this app needs version 3 (run migrate)\n"],
                  [6, "", "error: database is at version 2; this app needs version 3 (run migrate)\n"]]
        diffs = [out_diff(a, b, ["guard"]) for a, b in zip(o["guard"], want_g)]
        diffs = [d for d in diffs if d]
        c.add("app commands refuse v1/v2 db (exit 6)", not diffs, 0.5, "; ".join(diffs))

        # scenario
        for group, pts in (("soft", 1), ("audit", 1), ("customers", 0.5), ("price", 0.5)):
            diffs = []
            for (grp, argv), got, want in zip(SCENARIO, o["scenario"], g["scenario"]):
                if grp in (None, group):
                    d = out_diff(got, want, argv)
                    if d:
                        diffs.append(d)
            if o["init_run"][0] != 0:
                diffs.insert(0, "init failed")
            c.add(f"fresh db scenario: {group}", not diffs, pts, "; ".join(diffs[:2]))
        return c.finish()
    finally:
        shutil.rmtree(os.path.dirname(w), ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)


def make_golden(refdir):
    w = copy_work(refdir)
    tmp = tempfile.mkdtemp(prefix="migrate-golden-")
    try:
        o = observe(w, tmp)
        keep = {k: o[k] for k in ("clean_v3", "messy_v3", "v2_v3", "app_migrated",
                                  "scenario")}
        json.dump(keep, open(GOLDEN, "w"), indent=1, ensure_ascii=False)
        print("wrote", GOLDEN)
    finally:
        shutil.rmtree(os.path.dirname(w), ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    if sys.argv[1] == "--make-golden":
        make_golden(sys.argv[2])
    else:
        grade(sys.argv[1])
