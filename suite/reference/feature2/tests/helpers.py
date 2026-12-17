import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from tracker.cli import main

SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "sample.json")


class CliCase(unittest.TestCase):
    """Gives each test a private copy of data/sample.json and a cli() helper."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "db.json")
        shutil.copy(SAMPLE, self.db)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                rc = main(["--db", self.db, *args])
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue(), err.getvalue()
