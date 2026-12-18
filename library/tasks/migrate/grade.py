"""Grader for suite3 task `migrate`: Elixir/Ecto/PostgreSQL billing app, schema v1 -> v3 + bug fixes.

Procedure:
  1. Copy the workdir's lib/ and priv/ into a temp dir; take mix.exs, mix.lock, deps/, config/, scripts/
     from starter/; restore the four v1 migration files; test/ = starter/test/support + hidden tests
     (hidden/test_helper.exs adds a formatter that writes one JSON line per test to $GRADE_RESULTS).
  2. Start a throwaway PostgreSQL cluster (initdb in a temp dir, unix socket only, no TCP, trust auth,
     timezone UTC), create database `billing`.
  3. `mix test test/hidden` (MIX_ENV=test, HEX_OFFLINE=1, nice). Compile failure -> 0 for everything.
  4. Stop the cluster and delete everything, also on errors and timeouts.

Scoring (20 points): v2 migration 6, v3 migration 4, rollback + fresh database 1.5, app behaviour 8.5
(see CHECKS).
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from lib_grade import Card

HERE = os.path.dirname(os.path.abspath(__file__))
STARTER = os.path.join(HERE, "starter")
HID = os.path.join(HERE, "hidden")
LOCAL_BIN = os.path.expanduser("~/.local/bin")
PORT = "54329"
TEST_TIMEOUT = 170

# (ExUnit test name, points, check name)
CHECKS = [
    ("test v2 customers: e-mails normalized, duplicates merged, invoices moved", 1.5, "v2: customers normalized + merged"),
    ("test v2 invoice statuses", 0.5, "v2: invoice statuses"),
    ("test v2 line items: junk deleted, unit prices in cents", 1.5, "v2: line items deleted / cents rounding"),
    ("test v2 invoice totals", 1, "v2: invoice total_cents"),
    ("test v2 payment amounts in cents", 0.5, "v2: payment amount_cents"),
    ("test v2 schema: columns, unique indexes, status check", 1, "v2: schema, unique indexes, status check"),
    ("test v3 paid_at converted to UTC", 1, "v3: paid_at Europe/Berlin -> UTC (DST)"),
    ("test v3 paid_cents backfilled", 0.5, "v3: paid_cents backfill"),
    ("test v3 line item positions", 1, "v3: line item positions"),
    ("test v3 schema: indexes and foreign keys", 0.5, "v3: indexes + foreign keys"),
    ("test v3 constraints reject bad data", 1, "v3: constraints reject bad data, cascade"),
    ("test rollback v3 -> v2 restores the v2 data", 0.75, "rollback: v2 data restored"),
    ("test rollback v3 -> v2 restores the v2 schema", 0.25, "rollback: v2 schema restored"),
    ("test fresh database: empty -> v3, rollback, v3 again", 0.5, "fresh database: empty -> v3 -> v2 -> v3"),
    ("test customers: normalized e-mail, unique and validation errors", 1, "app: customers changeset + unique error"),
    ("test money format", 0.5, "app: Money.format"),
    ("test create_invoice: positions, total, preload", 0.5, "app: create_invoice"),
    ("test create_invoice: invalid line or customer stores nothing", 0.5, "app: create_invoice atomic"),
    ("test create_invoice: duplicate number is a changeset error", 0.5, "app: create_invoice duplicate number"),
    ("test add_line_item: appends, updates total, error cases", 0.5, "app: add_line_item"),
    ("test add_line_item: concurrent calls", 0.5, "app: add_line_item concurrent"),
    ("test issue_invoice and delete_invoice", 0.5, "app: issue_invoice + delete_invoice"),
    ("test overdue_invoices: filter, order, preloads, at most 3 queries", 1, "app: overdue_invoices (no N+1)"),
    ("test record_payment: rules and status", 0.5, "app: record_payment rules"),
    ("test record_payment: concurrent payments never overpay", 1, "app: record_payment concurrent"),
    ("test daily_takings: Europe/Berlin business day, integer cents", 0.5, "app: daily_takings (time zone)"),
    ("test aging buckets", 0.5, "app: aging report"),
    ("test customer balances", 0.5, "app: customer balances"),
]
V1_MIGRATIONS = ["20250101000001_create_customers.exs", "20250101000002_create_invoices.exs",
                 "20250101000003_create_line_items.exs", "20250101000004_create_payments.exs"]


def env_for(sock=None, results=None):
    env = dict(os.environ)
    env["PATH"] = LOCAL_BIN + os.pathsep + env.get("PATH", "")
    env.update({"MIX_ENV": "test", "HEX_OFFLINE": "1", "LC_ALL": "C.UTF-8", "LANG": "C.UTF-8",
                "ELIXIR_ERL_OPTIONS": "+S 4:4"})
    for k in ("BILLING_DB_SOCKET_DIR", "BILLING_DB_PORT", "BILLING_DB_USER", "BILLING_DB_NAME", "MIX_BUILD_PATH",
              "MIX_DEPS_PATH", "ERL_FLAGS", "ERL_AFLAGS", "ERL_ZFLAGS"):
        env.pop(k, None)
    if sock:
        env.update({"BILLING_DB_SOCKET_DIR": sock, "BILLING_DB_PORT": PORT})
    if results:
        env["GRADE_RESULTS"] = results
    return env


def run(cmd, cwd, timeout, env):
    """Run in its own process group; kill the whole group on timeout."""
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        out, _ = p.communicate()
        return 124, (out or "") + "\nTIMEOUT"


def prepare(workdir, tmp):
    w = os.path.join(tmp, "w")
    os.makedirs(w)
    for d in ("lib", "priv"):
        src = os.path.join(workdir, d)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(w, d), symlinks=False,
                            ignore=shutil.ignore_patterns(".git", "_build", "__pycache__"))
    for f in ("mix.exs", "mix.lock", ".formatter.exs"):
        shutil.copy(os.path.join(STARTER, f), os.path.join(w, f))
    for d in ("deps", "config", "scripts"):
        shutil.copytree(os.path.join(STARTER, d), os.path.join(w, d))
    mig = os.path.join(w, "priv", "repo", "migrations")
    os.makedirs(mig, exist_ok=True)
    for f in V1_MIGRATIONS:
        shutil.copy(os.path.join(STARTER, "priv", "repo", "migrations", f), os.path.join(mig, f))
    os.makedirs(os.path.join(w, "test"))
    shutil.copytree(os.path.join(STARTER, "test", "support"), os.path.join(w, "test", "support"))
    shutil.copy(os.path.join(HID, "test_helper.exs"), os.path.join(w, "test", "test_helper.exs"))
    shutil.copytree(os.path.join(HID, "hidden"), os.path.join(w, "test", "hidden"))
    return w


def start_pg(tmp, env):
    data = os.path.join(tmp, "pgdata")
    sock = tempfile.mkdtemp(prefix="pgs-", dir="/tmp")  # short path: unix socket names are limited to 107 bytes
    rc, out = run(["initdb", "-D", data, "-U", "postgres", "--auth=trust", "-E", "UTF8", "--locale=C"], tmp, 60, env)
    if rc != 0:
        return sock, data, "initdb failed: " + out[-200:]
    opts = (f"-c listen_addresses='' -k {sock} -p {PORT} -c timezone=UTC -c fsync=off -c synchronous_commit=off "
            "-c full_page_writes=off -c max_connections=100")
    rc, out = run(["pg_ctl", "-D", data, "-l", os.path.join(tmp, "pg.log"), "-w", "-t", "60", "-o", opts, "start"],
                  tmp, 90, env)
    if rc != 0:
        return sock, data, "pg_ctl start failed: " + out[-200:]
    rc, out = run(["createdb", "-h", sock, "-p", PORT, "-U", "postgres", "billing"], tmp, 30, env)
    if rc != 0:
        return sock, data, "createdb failed: " + out[-200:]
    return sock, data, None


def stop_pg(data, env):
    if data and os.path.isdir(data):
        run(["pg_ctl", "-D", data, "-m", "immediate", "stop"], "/", 30, env)


def fail_all(c, note):
    done = {ch["name"] for ch in c.checks}
    for _, pts, name in CHECKS:
        if name not in done:
            c.add(name, False, pts, note)
    return c.finish()


def grade(workdir):
    c = Card("migrate")
    tmp = tempfile.mkdtemp(prefix="suite-grade-migrate-")
    sock = data = None
    env = env_for()
    try:
        if not os.path.isdir(os.path.join(workdir, "lib", "billing")):
            return fail_all(c, "lib/billing missing")
        w = prepare(workdir, tmp)

        rc, out = run(["nice", "-n", "10", "mix", "compile"], w, 240, env)
        if rc != 0:
            errs = [l.strip() for l in out.splitlines() if "error" in l.lower()]
            return fail_all(c, "compile failed: " + (" | ".join(errs[:2]) if errs else out.strip()[-200:]))

        sock, data, err = start_pg(tmp, env)
        if err:
            return fail_all(c, err)

        results_file = os.path.join(tmp, "results.jsonl")
        rc, out = run(["nice", "-n", "10", "mix", "test", "test/hidden", "--seed", "0"], w, TEST_TIMEOUT,
                      env_for(sock, results_file))
        results = {}
        if os.path.exists(results_file):
            for line in open(results_file, encoding="utf-8", errors="replace"):
                try:
                    r = json.loads(line)
                    results[r["name"]] = r
                except (ValueError, KeyError):
                    pass
        if not results:
            tail = out.strip().splitlines()[-3:] if out else []
            return fail_all(c, "hidden tests did not run: " + " | ".join(tail)[-200:])
        for test, pts, name in CHECKS:
            r = results.get(test)
            if r is None:
                c.add(name, False, pts, "timeout" if rc == 124 else "not run")
            else:
                c.add(name, r["status"] == "pass", pts, r.get("note", ""))
        return c.finish()
    except Exception as e:  # never crash
        return fail_all(c, f"grader error: {e!r}")
    finally:
        try:
            stop_pg(data, env)
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)
        if sock:
            shutil.rmtree(sock, ignore_errors=True)


if __name__ == "__main__":
    grade(sys.argv[1])
