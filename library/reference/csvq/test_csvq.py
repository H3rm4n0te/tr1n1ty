"""Automated tests for csvq.py. Run with:  python -m unittest -v"""

import csv
import io
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CSVQ = os.path.join(HERE, "csvq.py")

SAMPLE_CSV = '''id,name,department,salary,start_date,remote
1,Alice Chen,Engineering,125000,2021-03-15,true
2,Bob Martinez,Sales,78000,2019-07-01,false
3,Carla Johnson,Engineering,132000,2018-11-20,true
4,David Kim,Marketing,69000,2022-01-10,true
5,Eve Patel,Sales,81000,2020-05-25,false
6,Frank O'Neil,Engineering,,2023-02-14,false
7,Grace Liu,Marketing,72000,2021-09-30,true
8,"Hank ""The Tank"" Brown",Sales,90500,2017-04-12,false
'''


class CliTestCase(unittest.TestCase):
    """Runs csvq.py in a temp dir containing its own copy of sample.csv."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.sample = os.path.join(cls._tmp.name, "sample.csv")
        with open(cls.sample, "w", newline="", encoding="utf-8") as fh:
            fh.write(SAMPLE_CSV)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def run_cli(self, args, stdin_text=None):
        return subprocess.run(
            [sys.executable, CSVQ, *args],
            input=stdin_text, capture_output=True, text=True, cwd=HERE)

    def parsed(self, stdout):
        return list(csv.reader(io.StringIO(stdout)))


# ---------------------------------------------------------------- info ----

class TestInfo(CliTestCase):
    def test_info_exact_output(self):
        p = self.run_cli(["info", "sample.csv"])
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout, (
            "Rows: 8   Columns: 6\n"
            "id          int     0 empty\n"
            "name        string  0 empty\n"
            "department  string  0 empty\n"
            "salary      int     1 empty\n"
            "start_date  date    0 empty\n"
            "remote      bool    0 empty\n"
        ))

    def test_info_missing_file(self):
        p = self.run_cli(["info", "nope.csv"])
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("nope.csv", p.stderr)


# -------------------------------------------------------------- select ----

class TestSelect(CliTestCase):
    def test_select_exact_output(self):
        p = self.run_cli(["select", "sample.csv", "--cols", "name,salary"])
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout, (
            "name,salary\n"
            "Alice Chen,125000\n"
            "Bob Martinez,78000\n"
            "Carla Johnson,132000\n"
            "David Kim,69000\n"
            "Eve Patel,81000\n"
            "Frank O'Neil,\n"
            "Grace Liu,72000\n"
            '"Hank ""The Tank"" Brown",90500\n'
        ))

    def test_select_quoted_name_round_trips(self):
        rows = list(csv.DictReader(io.StringIO(self.run_cli(
            ["select", "sample.csv", "--cols", "name,salary"]).stdout)))
        self.assertEqual(rows[7]["name"], 'Hank "The Tank" Brown')

    def test_select_preserves_column_order(self):
        p = self.run_cli(["select", "sample.csv", "--cols", "salary,name"])
        self.assertEqual(p.stdout.splitlines()[0], "salary,name")

    def test_select_unknown_column_errors(self):
        p = self.run_cli(["select", "sample.csv", "--cols", "nope"])
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("nope", p.stderr)
        self.assertEqual(p.stdout, "")

    def test_select_missing_option_value(self):
        p = self.run_cli(["select", "sample.csv", "--cols"])
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("Traceback", p.stderr)


# --------------------------------------------------------------- where ----

class TestWhere(CliTestCase):
    def ids(self, condition):
        p = self.run_cli(["where", "sample.csv", condition])
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = self.parsed(p.stdout)
        self.assertEqual(rows[0][0], "id")
        return [r[0] for r in rows[1:]]

    def test_numeric_filter(self):
        self.assertEqual(self.ids("salary > 80000"), ["1", "3", "5", "8"])

    def test_string_filter(self):
        self.assertEqual(self.ids("department == Sales"), ["2", "5", "8"])

    def test_bool_filter(self):
        self.assertEqual(self.ids("remote == true"), ["1", "3", "4", "7"])

    def test_all_operators(self):
        self.assertEqual(self.ids("salary >= 125000"), ["1", "3"])
        self.assertEqual(self.ids("salary < 70000"), ["4"])
        self.assertEqual(self.ids("salary <= 72000"), ["4", "7"])
        self.assertEqual(self.ids("salary != 78000"), ["1", "3", "4", "5", "7", "8"])

    def test_empty_value_rows_excluded(self):
        self.assertNotIn("6", self.ids("salary != 78000"))
        self.assertNotIn("6", self.ids("salary > 0"))

    def test_date_filter(self):
        self.assertEqual(self.ids("start_date >= 2021-01-01"),
                         ["1", "4", "6", "7"])

    def test_output_is_valid_csv_with_quotes(self):
        p = self.run_cli(["where", "sample.csv", "salary > 80000"])
        rows = self.parsed(p.stdout)
        self.assertEqual(rows[0],
                         ["id", "name", "department", "salary", "start_date", "remote"])
        self.assertEqual([r[0] for r in rows[1:]], ["1", "3", "5", "8"])
        self.assertIn('"Hank ""The Tank"" Brown"', p.stdout)

    def test_and_condition(self):  # S4
        self.assertEqual(self.ids("salary > 70000 and remote == true"),
                         ["1", "3", "7"])

    def test_unknown_column_errors(self):
        p = self.run_cli(["where", "sample.csv", "nope > 1"])
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("nope", p.stderr)

    def test_bad_operator_errors(self):
        p = self.run_cli(["where", "sample.csv", "salary ~~ 5"])
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("Traceback", p.stderr)

    def test_missing_condition_errors(self):
        p = self.run_cli(["where", "sample.csv"])
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("Traceback", p.stderr)


# --------------------------------------------------------------- stats ----

class TestStats(CliTestCase):
    def test_stats_exact_output(self):
        p = self.run_cli(["stats", "sample.csv", "--col", "salary"])
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout, (
            "count: 7\n"
            "min: 69000\n"
            "max: 132000\n"
            "mean: 92500.00\n"
            "median: 81000\n"
        ))

    def test_stats_on_text_column_errors(self):
        p = self.run_cli(["stats", "sample.csv", "--col", "name"])
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("Traceback", p.stderr)
        self.assertEqual(p.stdout, "")

    def test_stats_unknown_column_errors(self):
        p = self.run_cli(["stats", "sample.csv", "--col", "nope"])
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("Traceback", p.stderr)

    def test_stats_missing_col_option(self):
        p = self.run_cli(["stats", "sample.csv"])
        self.assertEqual(p.returncode, 2)


# --------------------------------------------------------------- group ----

class TestGroup(CliTestCase):
    def test_group_mean_exact_output(self):
        p = self.run_cli(["group", "sample.csv", "--by", "department",
                          "--agg", "salary:mean"])
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout, (
            "department,salary_mean\n"
            "Engineering,128500.00\n"
            "Marketing,70500.00\n"
            "Sales,83166.67\n"
        ))

    def test_group_count(self):
        p = self.run_cli(["group", "sample.csv", "--by", "department",
                          "--agg", "salary:count"])
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout, (
            "department,salary_count\n"
            "Engineering,2\n"   # Frank's empty salary is ignored
            "Marketing,2\n"
            "Sales,3\n"
        ))

    def test_group_multiple_aggs_sorted_by_group_column(self):
        p = self.run_cli(["group", "sample.csv", "--by", "department",
                          "--agg", "id:count", "--agg", "salary:sum",
                          "--agg", "salary:min", "--agg", "salary:max"])
        self.assertEqual(p.stdout, (
            "department,id_count,salary_sum,salary_min,salary_max\n"
            "Engineering,3,257000.00,125000,132000\n"
            "Marketing,2,141000.00,69000,72000\n"
            "Sales,3,249500.00,78000,90500\n"
        ))

    def test_group_unknown_agg_errors(self):
        p = self.run_cli(["group", "sample.csv", "--by", "department",
                          "--agg", "salary:median"])
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("Traceback", p.stderr)

    def test_group_agg_on_text_column_errors(self):
        p = self.run_cli(["group", "sample.csv", "--by", "department",
                          "--agg", "name:sum"])
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("Traceback", p.stderr)

    def test_group_missing_by_errors(self):
        p = self.run_cli(["group", "sample.csv", "--agg", "salary:mean"])
        self.assertEqual(p.returncode, 2)


# ----------------------------------------------------------------- help ---

class TestHelp(CliTestCase):
    def test_top_level_help(self):
        p = self.run_cli(["--help"])
        self.assertEqual(p.returncode, 0)
        self.assertIn("usage", p.stdout.lower())
        for cmd in ("info", "select", "where", "stats", "group", "sort"):
            self.assertIn(cmd, p.stdout)

    def test_subcommand_help(self):
        for args in (["info", "--help"], ["select", "--help"], ["where", "--help"],
                     ["stats", "--help"], ["group", "--help"], ["sort", "--help"]):
            with self.subTest(args=args):
                p = self.run_cli(args)
                self.assertEqual(p.returncode, 0)
                self.assertIn("usage", p.stdout.lower())

    def test_no_command_errors(self):
        p = self.run_cli([])
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)


# ------------------------------------------------- S1: stdin chaining -----

class TestStdinChaining(CliTestCase):
    def test_where_pipes_into_select(self):
        p1 = self.run_cli(["where", "sample.csv", "remote == true"])
        self.assertEqual(p1.returncode, 0)
        p2 = self.run_cli(["select", "-", "--cols", "name"], stdin_text=p1.stdout)
        self.assertEqual(p2.returncode, 0)
        self.assertEqual(p2.stdout,
                         "name\nAlice Chen\nCarla Johnson\nDavid Kim\nGrace Liu\n")

    def test_stdin_chain_of_three(self):
        p1 = self.run_cli(["where", "sample.csv", "remote == true"])
        p2 = self.run_cli(["select", "-", "--cols", "name,salary"],
                          stdin_text=p1.stdout)
        p3 = self.run_cli(["where", "-", "salary > 80000"], stdin_text=p2.stdout)
        self.assertEqual(p3.stdout, "name,salary\nAlice Chen,125000\nCarla Johnson,132000\n")

    def test_missing_stdin_input_errors_cleanly(self):
        p = self.run_cli(["info", "-"], stdin_text="")
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("Traceback", p.stderr)


# ---------------------------------------------------------- S2: sort ------

class TestSort(CliTestCase):
    def ids(self, args):
        p = self.run_cli(["sort", "sample.csv", *args])
        self.assertEqual(p.returncode, 0, p.stderr)
        return [r[0] for r in self.parsed(p.stdout)[1:]]

    def test_sort_numeric_ascending_empties_last(self):
        self.assertEqual(self.ids(["--by", "salary"]),
                         ["4", "7", "2", "5", "8", "1", "3", "6"])

    def test_sort_numeric_descending_empties_still_last(self):
        self.assertEqual(self.ids(["--by", "salary", "--desc"]),
                         ["3", "1", "8", "5", "2", "7", "4", "6"])

    def test_sort_by_string_column(self):
        self.assertEqual(self.ids(["--by", "name"]),
                         ["1", "2", "3", "4", "5", "6", "7", "8"])

    def test_sort_by_date_column_desc(self):
        self.assertEqual(self.ids(["--by", "start_date", "--desc"]),
                         ["6", "4", "7", "1", "5", "2", "3", "8"])

    def test_sort_output_is_valid_csv(self):
        p = self.run_cli(["sort", "sample.csv", "--by", "salary", "--desc"])
        rows = self.parsed(p.stdout)
        self.assertEqual(rows[0][0], "id")
        self.assertIn('"Hank ""The Tank"" Brown"', p.stdout)

    def test_sort_unknown_column_errors(self):
        p = self.run_cli(["sort", "sample.csv", "--by", "nope"])
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("Traceback", p.stderr)

    def test_sort_missing_by_errors(self):
        p = self.run_cli(["sort", "sample.csv"])
        self.assertEqual(p.returncode, 2)


# --------------------------------------------------- S3: --format table ---

class TestTableFormat(CliTestCase):
    def test_table_format_select(self):
        p = self.run_cli(["select", "sample.csv", "--cols", "name,salary",
                          "--format", "table"])
        self.assertEqual(p.returncode, 0)
        lines = p.stdout.splitlines()
        self.assertEqual(lines[0].split(), ["name", "salary"])
        self.assertEqual(len(lines), 9)
        # names left-aligned at column start, salaries right-aligned at line end
        self.assertTrue(lines[1].startswith("Alice Chen"))
        self.assertTrue(lines[1].endswith("125000"))
        self.assertIn('Hank "The Tank" Brown', p.stdout)  # raw value, no CSV quotes
        self.assertTrue(lines[6].rstrip() == "Frank O'Neil")  # empty salary, no padding

    def test_table_format_group(self):
        p = self.run_cli(["group", "sample.csv", "--by", "department",
                          "--agg", "salary:mean", "--format", "table"])
        self.assertEqual(p.returncode, 0)
        lines = p.stdout.splitlines()
        self.assertEqual(lines[0].split(), ["department", "salary_mean"])
        self.assertIn("128500.00", lines[1])
        self.assertIn("83166.67", lines[3])

    def test_bad_format_value_errors(self):
        p = self.run_cli(["select", "sample.csv", "--cols", "name",
                          "--format", "xml"])
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("Traceback", p.stderr)


if __name__ == "__main__":
    unittest.main()
