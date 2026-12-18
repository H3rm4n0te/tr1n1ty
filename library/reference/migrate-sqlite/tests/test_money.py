import unittest

from app import money
from app.errors import ValidationError


class MoneyTests(unittest.TestCase):
    def test_parse_simple(self):
        self.assertEqual(money.parse_price("19.99"), 1999)
        self.assertEqual(money.parse_price("5"), 500)
        self.assertEqual(money.parse_price("12.5"), 1250)
        self.assertEqual(money.parse_price("0.07"), 7)

    def test_parse_rejects_garbage(self):
        for bad in ("abc", "", "-1", "nan", "inf", "1.005", "1e3", "١٢"):
            with self.assertRaises(ValidationError):
                money.parse_price(bad)

    def test_fmt(self):
        self.assertEqual(money.fmt(300), "3.00")
        self.assertEqual(money.fmt(1950), "19.50")
        self.assertEqual(money.fmt(0), "0.00")
        self.assertEqual(money.fmt(7), "0.07")

    def test_line_total(self):
        self.assertEqual(money.fmt(money.line_total(3, 999)), "29.97")

    def test_add(self):
        self.assertEqual(money.fmt(money.add([10, 20])), "0.30")
        self.assertEqual(money.add([]), 0)

    def test_cents_from_float(self):
        cases = {19.999: 2000, 0.1 + 0.2: 30, 2.675: 268, 1.005: 101, 0.125: 13, 10.0: 1000, 0.005: 1,
                 99999.995: 10000000, 4.35: 435, 0.29: 29}
        for value, cents in cases.items():
            self.assertEqual(money.cents_from_float(value), cents, value)
