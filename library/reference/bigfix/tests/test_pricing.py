import shutil
import tempfile
import unittest
from datetime import date

from hallbook.app import App
from hallbook.errors import NotFoundError, PolicyError, ValidationError
from hallbook.timeutil import parse_local as L


class PricingTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.app = App(self.dir, now=L("2026-03-01 09:00"))
        self.app.room_service.add("HALL-A", "Main hall", 200, "80.00", cleanup_minutes=30)
        self.app.room_service.add("STUDIO", "Studio", 20, "25.50")
        self.std = self.app.customer_service.add("Std", "std@example.com").id
        self.silver = self.app.customer_service.add("Silver", "silver@example.com", "silver").id
        self.gold = self.app.customer_service.add("Gold", "gold@example.com", "gold").id
        self.app.promo_service.add("SPRING10", "10", date(2026, 3, 1), date(2026, 3, 31))

    def quote(self, cust, start, end, room="HALL-A", promo=None):
        return self.app.booking_service.quote(room, cust, L(start), L(end), promo)

    def test_weekday_base_price(self):
        q = self.quote(self.std, "2026-03-03 10:00", "2026-03-03 12:00")
        self.assertEqual((q.minutes, q.base_cents, q.surcharge_cents, q.total_cents), (120, 16000, 0, 16000))

    def test_prorated_minutes(self):
        q = self.quote(self.std, "2026-03-03 10:00", "2026-03-03 11:45", room="STUDIO")
        self.assertEqual(q.base_cents, 4463)          # 25.50 * 1.75 = 44.625 -> 44.63

    def test_weekend_surcharge(self):
        q = self.quote(self.std, "2026-03-07 10:00", "2026-03-07 12:00")
        self.assertEqual((q.surcharge_cents, q.total_cents), (2400, 18400))

    def test_weekend_by_local_start(self):
        # Friday 20:00 local is Saturday 01:00 UTC -> no surcharge
        q = self.quote(self.std, "2026-03-06 20:00", "2026-03-06 22:00")
        self.assertEqual(q.surcharge_cents, 0)

    def test_tiers(self):
        self.assertEqual(self.quote(self.silver, "2026-03-03 10:00", "2026-03-03 12:00").total_cents, 15200)
        self.assertEqual(self.quote(self.gold, "2026-03-03 10:00", "2026-03-03 12:00").total_cents, 14400)

    def test_readme_example(self):
        q = self.quote(self.silver, "2026-03-07 10:00", "2026-03-07 12:00", promo="SPRING10")
        self.assertEqual((q.base_cents, q.surcharge_cents, q.tier_discount_cents, q.promo_discount_cents,
                          q.total_cents), (16000, 2400, 920, 1748, 15732))

    def test_evening_booking_crossing_midnight(self):
        q = self.quote(self.std, "2026-03-03 22:00", "2026-03-04 02:00")
        self.assertEqual((q.minutes, q.total_cents), (240, 32000))

    def test_promo_outside_dates(self):
        with self.assertRaises(PolicyError):
            self.quote(self.std, "2026-04-01 10:00", "2026-04-01 12:00", promo="SPRING10")

    def test_unknown_promo(self):
        with self.assertRaises(NotFoundError):
            self.quote(self.std, "2026-03-03 10:00", "2026-03-03 12:00", promo="NOPE1")

    def test_time_rules(self):
        for start, end in (("2026-03-03 10:00", "2026-03-03 10:15"),
                           ("2026-03-03 10:10", "2026-03-03 11:00"),
                           ("2026-03-03 10:00", "2026-03-06 10:15"),
                           ("2026-03-03 12:00", "2026-03-03 10:00")):
            with self.assertRaises(ValidationError, msg=(start, end)):
                self.quote(self.std, start, end)

    def test_rate_change_keeps_old_prices(self):
        b = self.app.booking_service.create("HALL-A", self.std, L("2026-03-03 10:00"), L("2026-03-03 12:00"))
        self.app.room_service.set_rate("HALL-A", "100.00")
        self.assertEqual(self.app.booking_service.get(b.id).price_cents, 16000)
        self.assertEqual(self.quote(self.std, "2026-03-04 10:00", "2026-03-04 12:00").total_cents, 20000)


if __name__ == "__main__":
    unittest.main()
