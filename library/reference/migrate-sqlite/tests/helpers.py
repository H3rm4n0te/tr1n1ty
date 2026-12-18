import contextlib
import io
import os
import shutil
import tempfile
import unittest

from app import cli, db


class DbTestCase(unittest.TestCase):
    """Each test gets a fresh, initialized database and a fixed clock."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="stockroom-test-")
        self.path = os.path.join(self.tmp, "test.db")
        self._old_now = os.environ.get("APP_NOW")
        os.environ["APP_NOW"] = "2026-01-15 09:30:00"
        db.init_db(self.path)
        self.conn = db.open_db(self.path)

    def tearDown(self):
        self.conn.close()
        if self._old_now is None:
            os.environ.pop("APP_NOW", None)
        else:
            os.environ["APP_NOW"] = self._old_now
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cli(self, *argv):
        """Run the CLI in-process; returns (exit_code, stdout, stderr)."""
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            try:
                code = cli.main(["--db", self.path, *argv])
            except SystemExit as ex:
                code = ex.code
        return code, o.getvalue(), e.getvalue()
