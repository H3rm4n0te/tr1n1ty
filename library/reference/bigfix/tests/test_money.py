import unittest

from hallbook import money
from hallbook.errors import ValidationError


class ParseAmount(unittest.TestCase):
    def test_parses_decimal_strings(self):
        self.assertEqual(money.parse_amount("80"), 8000)
        self.assertEqual(money.parse_amount("80.5"), 8050)
        self.assertEqual(money.parse_amount(" 1,250.99 "), 125099)
        self.assertEqual(money.parse_amount("0.07"), 7)

    def test_rejects_bad_amounts(self):
        for bad in ("", "abc", "-1", "1.234", "NaN"):
            with self.assertRaises(ValidationError, msg=bad):
                money.parse_amount(bad)

    def test_rejects_ints(self):
        with self.assertRaises(ValidationError):
            money.parse_amount(80)


class Formatting(unittest.TestCase):
    def test_format_cents(self):
        self.assertEqual(money.format_cents(8050), "80.50")
        self.assertEqual(money.format_cents(5), "0.05")
        self.assertEqual(money.format_cents(-5), "-0.05")
        self.assertEqual(money.format_money(123456), "$1234.56")

    def test_format_bp(self):
        self.assertEqual(money.format_bp(1250), "12.50%")
        self.assertEqual(money.format_bp(10000), "100.00%")


class Rounding(unittest.TestCase):
    def test_div_half_up(self):
        self.assertEqual(money.div_half_up(5, 2), 3)
        self.assertEqual(money.div_half_up(7, 2), 4)
        self.assertEqual(money.div_half_up(4, 3), 1)
        self.assertEqual(money.div_half_up(-5, 2), -3)

    def test_apply_bp(self):
        self.assertEqual(money.apply_bp(16000, 1500), 2400)
        self.assertEqual(money.apply_bp(1001, 500), 50)     # 50.05
        self.assertEqual(money.apply_bp(1010, 500), 51)     # 50.5 -> 51

    def test_prorate(self):
        self.assertEqual(money.prorate(8000, 60), 8000)
        self.assertEqual(money.prorate(8000, 90), 12000)
        self.assertEqual(money.prorate(1000, 1), 17)        # 16.67

    def test_parse_percent(self):
        self.assertEqual(money.parse_percent("15"), 1500)
        self.assertEqual(money.parse_percent("12.5%"), 1250)
        for bad in ("0", "101", "x", "1.234"):
            with self.assertRaises(ValidationError, msg=bad):
                money.parse_percent(bad)


if __name__ == "__main__":
    unittest.main()
