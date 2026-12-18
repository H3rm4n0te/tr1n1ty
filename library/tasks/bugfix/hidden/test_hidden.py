import unittest

from ledger import Invoice
from ledger.money import to_cents, format_cents


class HiddenMoney(unittest.TestCase):
    def test_to_cents_exact(self):
        for text, cents in [("19.99", 1999), ("0.29", 29), ("4.35", 435), ("1", 100), ("1.5", 150),
                            ("0.07", 7), ("1234.56", 123456), (" 2.10 ", 210)]:
            self.assertEqual(to_cents(text), cents, text)

    def test_to_cents_rejects_empty(self):
        with self.assertRaises(ValueError):
            to_cents("")

    def test_format(self):
        self.assertEqual(format_cents(123450), "1234.50")


class HiddenRounding(unittest.TestCase):
    def test_tax_half_up_tx(self):
        # 6.25% of 0.40 = 2.5 cents -> 3
        self.assertEqual(Invoice(region="tx").add("x", 1, "0.40").tax_cents(), 3)
        self.assertEqual(Invoice(region="tx").add("x", 1, "0.08").tax_cents(), 1)

    def test_tax_half_up_ca(self):
        # 7.25% of 2.00 = 14.5 cents -> 15
        self.assertEqual(Invoice(region="ca").add("x", 1, "2.00").tax_cents(), 15)

    def test_discount_half_up(self):
        # 10% of 10.05 = 100.5 cents -> 101 discount
        self.assertEqual(Invoice().add("x", 1, "10.05", 10).subtotal_cents(), 1005 - 101)

    def test_normal_rounding_unchanged(self):
        self.assertEqual(Invoice(region="ca").add("x", 1, "19.99").tax_cents(), 145)   # 144.93
        self.assertEqual(Invoice(region="tx").add("x", 1, "0.24").tax_cents(), 2)      # 1.5 -> 2
        self.assertEqual(Invoice(region="ny").add("x", 1, "0.10").tax_cents(), 0)      # 0.4 -> 0


class HiddenEndToEnd(unittest.TestCase):
    def test_sample_invoice(self):
        inv = Invoice(region="ca").add("Widget", 3, "19.99").add("Gadget", 1, "250.00", 10)
        # subtotal 59.97 + 225.00 = 284.97 ; tax 7.25% = 20.660325 -> 20.66
        self.assertEqual(inv.summary(), {"subtotal": "284.97", "tax": "20.66", "total": "305.63"})

    def test_unknown_region(self):
        with self.assertRaises(ValueError):
            Invoice(region="zz").add("x", 1, "1.00").tax_cents()


if __name__ == "__main__":
    unittest.main()
