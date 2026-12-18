import os, subprocess, sys, tempfile, unittest
from datetime import date

EDGE_SALES = 'date,product,qty,amount\n2025-12-31,Kettle,1,10.005\n31/12/2025,Kettle,1,"1,234.5"\n2026-13-01,Toaster,1,5\n2026-01-01, Toaster ,2,  $20  \n2026-01-02,Blender,1,20.00\n2026-01-03,Mixer,1,20\n'
EDGE_RETURNS = 'date,product,reason,refund\n2026-01-01,Kettle, LATE ,1\n2026-01-02,Toaster,late,2.5\n2026-01-03,Mixer,Broken,3.5\n2026-01-04,Mixer,broken,$0.5\n2026-01-05,Mixer,zzz,7\n'
GOLD = [
 {
  "args": [
   "sales",
   "data/sales.csv"
  ],
  "rc": 0,
  "out": "Month    Units  Revenue\n-------  -----  -------\n2026-01      4  1149.84\n2026-02      6   435.98\n2026-03      6   298.93\nTOTAL       16  1884.75\n",
  "err": "warning: skipping bad date 'not-a-date'\nwarning: skipping bad amount 'oops'\n"
 },
 {
  "args": [
   "sales",
   "data/sales.csv",
   "--csv"
  ],
  "rc": 0,
  "out": "month,units,revenue\n2026-01,4,1149.84\n2026-02,6,435.98\n2026-03,6,298.93\n",
  "err": "warning: skipping bad date 'not-a-date'\nwarning: skipping bad amount 'oops'\n"
 },
 {
  "args": [
   "returns",
   "data/returns.csv"
  ],
  "rc": 0,
  "out": "Reason        Count  Refunded\n------------  -----  --------\ndamaged           3   1049.96\nchanged mind      2    138.99\nwrong item        1     89.00\nTOTAL             6   1277.95\n",
  "err": "warning: skipping bad amount ''\n"
 },
 {
  "args": [
   "returns",
   "data/returns.csv",
   "--csv"
  ],
  "rc": 0,
  "out": "reason,count,refunded\ndamaged,3,1049.96\nchanged mind,2,138.99\nwrong item,1,89.00\n",
  "err": "warning: skipping bad amount ''\n"
 },
 {
  "args": [
   "top",
   "data/sales.csv"
  ],
  "rc": 0,
  "out": "1. Kettle (1309.65)\n2. Blender (356.00)\n3. Toaster (120.09)\n",
  "err": "warning: skipping bad date 'not-a-date'\nwarning: skipping bad amount 'oops'\n"
 },
 {
  "args": [
   "top",
   "data/sales.csv",
   "10"
  ],
  "rc": 0,
  "out": "1. Kettle (1309.65)\n2. Blender (356.00)\n3. Toaster (120.09)\n4. Mixer (99.00)\n",
  "err": "warning: skipping bad date 'not-a-date'\nwarning: skipping bad amount 'oops'\n"
 },
 {
  "args": [
   "sales",
   "EDGE/edge_sales.csv"
  ],
  "rc": 0,
  "out": "Month    Units  Revenue\n-------  -----  -------\n2025-12      2  1244.51\n2026-01      4    60.00\nTOTAL        6  1304.51\n",
  "err": "warning: skipping bad date '2026-13-01'\n"
 },
 {
  "args": [
   "sales",
   "EDGE/edge_sales.csv",
   "--csv"
  ],
  "rc": 0,
  "out": "month,units,revenue\n2025-12,2,1244.51\n2026-01,4,60.00\n",
  "err": "warning: skipping bad date '2026-13-01'\n"
 },
 {
  "args": [
   "returns",
   "EDGE/edge_returns.csv"
  ],
  "rc": 0,
  "out": "Reason  Count  Refunded\n------  -----  --------\nbroken      2      4.00\nlate        2      3.50\nzzz         1      7.00\nTOTAL       5     14.50\n",
  "err": ""
 },
 {
  "args": [
   "returns",
   "EDGE/edge_returns.csv",
   "--csv"
  ],
  "rc": 0,
  "out": "reason,count,refunded\nbroken,2,4.00\nlate,2,3.50\nzzz,1,7.00\n",
  "err": ""
 },
 {
  "args": [
   "top",
   "EDGE/edge_sales.csv",
   "2"
  ],
  "rc": 0,
  "out": "1. Kettle (1244.51)\n2. Blender (20.00)\n",
  "err": "warning: skipping bad date '2026-13-01'\n"
 },
 {
  "args": [
   "bogus",
   "x"
  ],
  "rc": 2,
  "out": "",
  "err": "Shop reports. Usage:\npython3 reports.py sales data/sales.csv [--csv]\npython3 reports.py returns data/returns.csv [--csv]\npython3 reports.py top data/sales.csv [N]\n"
 }
]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class HiddenBehaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        open(os.path.join(cls.tmp, "edge_sales.csv"), "w").write(EDGE_SALES)
        open(os.path.join(cls.tmp, "edge_returns.csv"), "w").write(EDGE_RETURNS)

    def check(self, idxs):
        for i in idxs:
            g = GOLD[i]
            args = [a.replace("EDGE", self.tmp) for a in g["args"]]
            p = subprocess.run([sys.executable, "reports.py", *args], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual((p.returncode, p.stdout), (g["rc"], g["out"]), g["args"])
            # leading spaces ignored: Python 3.13+ dedents docstrings (the usage text), 3.12 does not
            norm = lambda e: "\n".join(l.strip() for l in e.replace(self.tmp, "EDGE").splitlines())
            self.assertEqual(norm(p.stderr), norm(g["err"]), g["args"])

    def test_sample_outputs_identical(self):
        self.check(range(0, 6))

    def test_edge_outputs_identical(self):
        self.check(range(6, 11))

    def test_usage_error_identical(self):
        self.check([11])


class HiddenApi(unittest.TestCase):
    def test_old_api_still_importable(self):
        import reports
        self.assertEqual(reports.top_products("data/sales.csv", 2).splitlines()[1], "2. Blender (356.00)")
        self.assertIn("TOTAL", reports.returns_report("data/returns.csv"))

    def test_parse_date(self):
        from shopreport.parsing import parse_date
        self.assertEqual(parse_date("2026-03-05"), date(2026, 3, 5))
        self.assertEqual(parse_date(" 21/02/2026 "), date(2026, 2, 21))
        self.assertIsNone(parse_date("2026-13-01"))
        self.assertIsNone(parse_date("nope"))

    def test_parse_amount(self):
        from shopreport.parsing import parse_amount
        self.assertEqual(parse_amount("$1,059.90"), 1059.90)
        self.assertEqual(parse_amount(" 20 "), 20.0)
        self.assertIsNone(parse_amount("oops"))
        self.assertIsNone(parse_amount(""))

    def test_render_table(self):
        from shopreport.render import render_table
        out = render_table(["Name", "N"], [["a", "1"], ["bbb", "22"]])
        self.assertEqual(out.splitlines()[0].split(), ["Name", "N"])
        self.assertEqual(len(out.splitlines()), 4)


if __name__ == "__main__":
    unittest.main()
