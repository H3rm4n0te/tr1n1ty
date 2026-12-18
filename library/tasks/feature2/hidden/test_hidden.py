"""Hidden tests for suite2/feature2 (query language). Dropped in as tests/test_hidden_zz.py at grade time."""
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from tracker import storage
from tracker.cli import main
from tracker.errors import TrackerError

try:
    from tracker.errors import QueryError
except ImportError:  # keeps the other tests loadable
    QueryError = None

KEYS = ["id", "title", "status", "priority", "assignee", "tags", "created", "due"]
ROWS = [
    (1, "Login page crashes on submit", "open", 1, "alice", ["bug", "ui"], "2026-10-01", "2026-11-15"),
    (2, "Add CSV export", "in_progress", 3, "bob", ["feature"], "2026-10-03", "2026-12-01"),
    (3, "Fix typo in README", "done", 5, "", ["docs"], "2026-10-05", None),
    (4, "Crash when DB is empty", "open", 2, "alice", ["bug", "backend"], "2026-10-10", "2026-11-30"),
    (5, "Dark mode", "open", 4, "carol", ["feature", "ui"], "2026-10-12", None),
    (6, 'Upgrade "requests" library', "in_progress", 2, "bob", ["backend", "deps"], "2026-10-20", "2026-12-01"),
    (7, "Path C:\\temp breaks import", "open", 3, "", ["bug"], "2026-11-02", "2026-12-15"),
    (8, "Speed up search", "done", 1, "carol", ["backend", "perf"], "2026-11-05", None),
    (9, "login: remember me", "open", 2, "Alice", ["feature", "ui"], "2026-11-10", "2026-11-20"),
]
ISSUES = [dict(zip(KEYS, r)) for r in ROWS]
OLD_STORE = {"version": 1, "next_id": 10, "issues": ISSUES}               # written by tracker 1.4 (no "queries")
NEW_STORE = {"version": 1, "next_id": 10, "issues": ISSUES, "queries": {}}
ALL = list(range(1, 10))
HEADER = "  ID  Status       Pri  Due         Assignee  Tags            Title"


class Base(unittest.TestCase):
    store = NEW_STORE

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "db.json")
        with open(self.db, "w") as f:
            json.dump(self.store, f, indent=2)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def ids(self, text):
        return [i.id for i in storage.load(self.db).find(text)]

    def check(self, cases):
        for text, want in cases:
            self.assertEqual(self.ids(text), want, msg=text)

    def err(self, text, message, column):
        self.assertIsNotNone(QueryError, "tracker.errors.QueryError missing")
        with self.assertRaises(QueryError, msg=text) as cm:
            storage.load(self.db).find(text)
        e = cm.exception
        self.assertIsInstance(e, TrackerError)
        self.assertEqual((e.message, e.column), (message, column), msg=text)
        self.assertEqual(str(e), f"{message} at column {column}", msg=text)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                rc = main(["--db", self.db, *args])
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue(), err.getvalue()

    def rows(self, out):
        lines = out.splitlines()
        self.assertEqual(lines[0], HEADER)
        return [int(l.split()[0]) for l in lines[1:]]


class HiddenApi(Base):
    def test_basic_comparisons(self):
        self.check([("status=open", [1, 4, 5, 7, 9]), ("priority<=2", [1, 4, 6, 8, 9]), ("priority>3", [3, 5]),
                    ("id!=3", [1, 2, 4, 5, 6, 7, 8, 9]), ("id>=8", [8, 9]), ("priority = 2", [4, 6, 9]),
                    ('priority="2"', [4, 6, 9]), ("priority>-1", ALL), ("status=in_progress", [2, 6]),
                    ("\tstatus\n=\r\nopen ", [1, 4, 5, 7, 9]), ("priority<2", [1, 8]), ("priority>=4", [3, 5])])

    def test_string_operators(self):
        self.check([("title~LOGIN", [1, 9]), ("assignee=alice", [1, 4]), ("assignee~ALI", [1, 4, 9]),
                    ('assignee=""', [3, 7]), ('assignee!=""', [1, 2, 4, 5, 6, 8, 9]),
                    ('title="Dark mode"', [5]), ('title="dark mode"', []), ("status!=done", [1, 2, 4, 5, 6, 7, 9]),
                    ('title~""', ALL), ("title~CRASH", [1, 4])])

    def test_tags_has(self):
        self.check([("tags has bug", [1, 4, 7]), ('tags has "ui" and not tags has bug', [5, 9]),
                    ("tags has BUG", []), ("tags has back", []), ("tags has backend", [4, 6, 8])])

    def test_dates_and_missing_due(self):
        self.check([("created>=2026-11-01", [7, 8, 9]), ("created<2026-10-05", [1, 2]),
                    ("created=2026-10-12", [5]), ("due<2026-12-01", [1, 4, 9]),
                    ("due<=2026-12-01", [1, 2, 4, 6, 9]), ("due!=2026-12-01", [1, 4, 7, 9]),
                    ("due>2026-11-20", [2, 4, 6, 7]), ("due=none", [3, 5, 8]), ('due!="none"', [1, 2, 4, 6, 7, 9]),
                    ("not due<2026-12-01", [2, 3, 5, 6, 7, 8]), ('due="2026-12-01"', [2, 6])])

    def test_precedence_and_parentheses(self):
        self.check([("status=open or status=done and priority=1", [1, 4, 5, 7, 8, 9]),
                    ("(status=open or status=done) and priority=1", [1, 8]),
                    ("not status=open and priority=2", [6]),
                    ("not (status=open and priority=2)", [1, 2, 3, 5, 6, 7, 8]),
                    ("status=done or priority=1 and tags has ui", [1, 3, 8]),
                    ("not not status=done", [3, 8]),
                    ("priority=1 or priority=5 or priority=4 and status=open", [1, 3, 5, 8]),
                    ("((status=open))", [1, 4, 5, 7, 9]),
                    ("(priority=1 or priority=2)and(tags has ui)", [1, 9]),
                    ("not (tags has bug or tags has ui) and status!=done", [2, 6])])

    def test_escapes_and_keyword_values(self):
        self.check([('title~"\\"requests\\""', [6]), ('title~"C:\\\\temp"', [7]),
                    ('title="Upgrade \\"requests\\" library"', [6]), ("title~or", [2, 7]),
                    ("status=open and title~or", [7]), ("title~not", []), ('title~"login:"', [9]),
                    ("title~login:", [9]), ('title~"\\t"', []), ("title~has or title~and", [])])

    def test_sort(self):
        self.check([("sort:priority", [1, 8, 4, 6, 9, 2, 7, 5, 3]), ("sort:-priority", [3, 5, 2, 7, 4, 6, 9, 1, 8]),
                    ("sort:due", [1, 9, 4, 2, 6, 7, 3, 5, 8]), ("sort:-due", [7, 2, 6, 4, 9, 1, 3, 5, 8]),
                    ("sort:assignee", [3, 7, 9, 1, 4, 2, 6, 5, 8]), ("sort:-title", [9, 6, 8, 7, 1, 3, 5, 4, 2]),
                    ("status=open sort:-created", [9, 7, 5, 4, 1]), ("sort:-id", [9, 8, 7, 6, 5, 4, 3, 2, 1]),
                    ("tags has ui sort:status", [1, 5, 9])])

    def test_limit_and_empty(self):
        self.check([("limit:3", [1, 2, 3]), ("status=open sort:-created limit:2", [9, 7]),
                    ("limit:2 sort:-priority", [3, 5]), ("limit:0", []), ("", ALL), ("   ", ALL),
                    ("limit:100", ALL), ("sort:-id limit:1", [9]), ("tags has bug limit:007", [1, 4, 7])])


class HiddenErrors(Base):
    def test_errors_syntax(self):
        for text, msg, col in [
                ("status=open @", "unexpected character '@'", 13), ("!status=open", "unexpected character '!'", 1),
                ("title='x'", "unexpected character '''", 7), ('title~"abc', "unterminated string", 7),
                ('title~"abc\\', "unterminated string", 7), ('title~"a\\qb"', "invalid escape '\\q'", 9),
                ("status=open ) @", "unexpected character '@'", 15),
                ("status=open and", "unexpected end of query", 16), ("status=open )", "unexpected token ')'", 13),
                ("status=open priority=1", "unexpected token 'priority'", 13),
                ("(status=open", "unexpected end of query", 13), ("and status=open", "unexpected token 'and'", 1),
                ("status=open and or priority=1", "unexpected token 'or'", 17),
                ("status open", "unexpected token 'open'", 8), ("status=", "unexpected end of query", 8),
                ("status=(open)", "unexpected token '('", 8), ('"open"=status', "unexpected token '\"open\"'", 1),
                ("status=open and sort:due", "unexpected token 'sort:due'", 17),
                ("sort:due status=open", "unexpected token 'status'", 10), ("not", "unexpected end of query", 4),
                ("()", "unexpected token ')'", 2)]:
            self.err(text, msg, col)

    def test_errors_types_and_modifiers(self):
        for text, msg, col in [
                ("size=1", "unknown field 'size'", 1), ("Status=open", "unknown field 'Status'", 1),
                ("status=open or bogus", "unknown field 'bogus'", 16), ("size~x", "unknown field 'size'", 1),
                ("priority~2", "operator '~' not allowed for field 'priority'", 9),
                ("title<x", "operator '<' not allowed for field 'title'", 6),
                ("tags=bug", "operator '=' not allowed for field 'tags'", 5),
                ("title has x", "operator 'has' not allowed for field 'title'", 7),
                ("priority~x", "operator '~' not allowed for field 'priority'", 9),
                ("priority=high", "invalid integer 'high'", 10), ("priority=2.5", "invalid integer '2.5'", 10),
                ('priority="1 "', "invalid integer '1 '", 10), ("due<tomorrow", "invalid date 'tomorrow'", 5),
                ("due<2026-02-30", "invalid date '2026-02-30'", 5), ("created=none", "invalid date 'none'", 9),
                ("due<none", "invalid date 'none'", 5), ("due=2026-1-05", "invalid date '2026-1-05'", 5),
                ("sort:size", "invalid sort field 'size'", 1), ("status=open sort:-tags", "invalid sort field 'tags'", 13),
                ("sort:", "invalid sort field ''", 1), ("limit:-1", "invalid limit '-1'", 1),
                ("limit:x", "invalid limit 'x'", 1), ("sort:id sort:-id", "duplicate modifier 'sort'", 9),
                ("limit:1 sort:id limit:2", "duplicate modifier 'limit'", 17)]:
            self.err(text, msg, col)

    def test_errors_cli(self):
        self.assertEqual(self.cli("find", "priority~2"),
                         (2, "", "error: operator '~' not allowed for field 'priority' at column 9\n"))
        self.assertEqual(self.cli("find", "status=open )"), (2, "", "error: unexpected token ')' at column 13\n"))
        self.assertEqual(self.cli("query", "save", "broken", "status=open and"),
                         (2, "", "error: unexpected end of query at column 16\n"))
        self.assertNotIn("broken", json.load(open(self.db)).get("queries", {}))
        self.assertEqual(self.cli("query", "list")[:2], (0, "no saved queries\n"))
        self.assertEqual(self.cli("status", "42", "done"), (1, "", "error: no issue #42\n"))


class HiddenCli(Base):
    def test_cli_find_output(self):
        rc, out, err = self.cli("find", "tags has bug and status=open")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, "\n".join([
            HEADER,
            "   1  open           1  2026-11-15  alice     bug,ui          Login page crashes on submit",
            "   4  open           2  2026-11-30  alice     bug,backend     Crash when DB is empty",
            "   7  open           3  2026-12-15  -         bug             Path C:\\temp breaks import"]) + "\n")
        self.assertEqual(self.cli("find", "title~zzz"), (0, "no issues\n", ""))

    def test_cli_sort_limit(self):
        rc, out, _ = self.cli("find", "sort:-due limit:3")
        self.assertEqual((rc, self.rows(out)), (0, [7, 2, 6]))
        rc, out, _ = self.cli("find", "status!=done sort:assignee limit:4")
        self.assertEqual(self.rows(out), [7, 9, 1, 4])
        rc, out, _ = self.cli("find", "")
        self.assertEqual(self.rows(out), ALL)

    def test_cli_saved_queries_persist(self):
        text = "priority<=2 and status!=done sort:-priority"
        self.assertEqual(self.cli("query", "save", "urgent", text), (0, "saved query urgent\n", ""))
        data = json.load(open(self.db))
        self.assertEqual((data["version"], data["queries"]), (1, {"urgent": text}))
        self.assertEqual(data["issues"], ISSUES)
        rc, out, _ = self.cli("query", "run", "urgent")
        self.assertEqual((rc, self.rows(out)), (0, [4, 6, 9, 1]))
        self.assertEqual(out, self.cli("find", text)[1])
        # other saves keep the queries
        self.assertEqual(self.cli("add", "New one", "--priority", "1", "--created", "2026-12-01")[0], 0)
        self.assertEqual(self.cli("status", "4", "done")[0], 0)
        self.assertEqual(json.load(open(self.db))["queries"], {"urgent": text})
        self.assertEqual(self.rows(self.cli("query", "run", "urgent")[1]), [6, 9, 1, 10])
        # replace
        self.assertEqual(self.cli("query", "save", "urgent", "id=3")[0], 0)
        self.assertEqual(self.rows(self.cli("query", "run", "urgent")[1]), [3])
        self.assertEqual(storage.load(self.db).queries(), {"urgent": "id=3"})

    def test_cli_query_list_delete_errors(self):
        self.assertEqual(self.cli("query", "list"), (0, "no saved queries\n", ""))
        self.assertEqual(self.cli("query", "save", "b-x", "tags has ui")[0], 0)
        self.assertEqual(self.cli("query", "save", "a_1", 'title~"a b"')[0], 0)
        self.assertEqual(self.cli("query", "list"), (0, 'a_1: title~"a b"\nb-x: tags has ui\n', ""))
        self.assertEqual(self.cli("query", "delete", "b-x"), (0, "deleted query b-x\n", ""))
        self.assertEqual(self.cli("query", "list")[1], 'a_1: title~"a b"\n')
        self.assertEqual(json.load(open(self.db))["queries"], {"a_1": 'title~"a b"'})
        self.assertEqual(self.cli("query", "run", "nope"), (1, "", "error: unknown query 'nope'\n"))
        self.assertEqual(self.cli("query", "delete", "b-x"), (1, "", "error: unknown query 'b-x'\n"))
        self.assertEqual(self.cli("query", "save", "Bad", "id=1"), (1, "", "error: invalid query name 'Bad'\n"))
        self.assertEqual(self.cli("query", "save", "1x", "id=1"), (1, "", "error: invalid query name '1x'\n"))
        self.assertEqual(list(json.load(open(self.db))["queries"]), ["a_1"])


class HiddenCompat(Base):
    store = OLD_STORE

    def test_old_store_file(self):
        t = storage.load(self.db)
        self.assertEqual(t.queries(), {})
        self.assertEqual([i.id for i in t.find("status=open")], [1, 4, 5, 7, 9])
        self.assertEqual(self.cli("query", "list"), (0, "no saved queries\n", ""))
        self.assertEqual(self.rows(self.cli("list")[1]), ALL)
        self.assertEqual(self.cli("assign", "3", "bob")[0], 0)
        data = json.load(open(self.db))
        self.assertEqual((data["version"], data["queries"], data["next_id"]), (1, {}, 10))
        self.assertEqual(self.cli("query", "save", "late", "due<2026-12-01")[0], 0)
        self.assertEqual(self.rows(self.cli("query", "run", "late")[1]), [1, 4, 9])


if __name__ == "__main__":
    unittest.main()
