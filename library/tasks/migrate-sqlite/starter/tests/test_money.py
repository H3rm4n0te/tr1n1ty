import unittest

from app import money
from app.errors import ValidationError


class MoneyTests(unittest.TestCase):
    def test_parse_simple(self):
        self.assertEqual(money.parse_price("19.99"), 19.99)
        self.assertEqual(money.parse_price("5"), 5.0)

    def test_parse_rejects_garbage(self):
        for bad in ("abc", "", "-1", "nan", "inf"):
            with self.assertRaises(ValidationError):
                money.parse_price(bad)

    def test_fmt(self):
        self.assertEqual(money.fmt(3), "3.00")
        self.assertEqual(money.fmt(19.5), "19.50")
        self.assertEqual(money.fmt(0), "0.00")

    def test_line_total(self):
        self.assertEqual(money.fmt(money.line_total(3, 9.99)), "29.97")

    def test_add(self):
        self.assertEqual(money.fmt(money.add([0.1, 0.2])), "0.30")
        self.assertEqual(money.add([]), 0)
