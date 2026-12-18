import unittest

from ledger import Invoice
from ledger.money import format_cents


class InvoiceTests(unittest.TestCase):
    def test_single_whole_amount(self):
        inv = Invoice().add("Thing", 2, "5.00")
        self.assertEqual(inv.summary(), {"subtotal": "10.00", "tax": "0.00", "total": "10.00"})

    def test_discount(self):
        inv = Invoice().add("Gadget", 1, "250.00", 10)
        self.assertEqual(inv.subtotal_cents(), 22500)

    def test_ny_tax(self):
        inv = Invoice(region="ny").add("Thing", 1, "100.00")
        self.assertEqual(inv.summary()["tax"], "4.00")

    def test_three_items(self):
        inv = Invoice().add("Widget", 3, "19.99")
        self.assertEqual(inv.summary()["total"], "59.97")

    def test_format_negative(self):
        self.assertEqual(format_cents(-5), "-0.05")


if __name__ == "__main__":
    unittest.main()
