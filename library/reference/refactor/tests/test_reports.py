import unittest

import reports


class SmokeTests(unittest.TestCase):
    def test_sales_csv_header(self):
        self.assertEqual(reports.sales_report("data/sales.csv", "csv").splitlines()[0], "month,units,revenue")

    def test_top_one(self):
        self.assertEqual(reports.top_products("data/sales.csv", 1), "1. Kettle (1309.65)")


if __name__ == "__main__":
    unittest.main()
