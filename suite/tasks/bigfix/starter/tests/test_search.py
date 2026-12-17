import unittest
from datetime import date, timedelta

from hallbook import search
from hallbook.errors import ValidationError
from hallbook.models import Booking
from hallbook.timeutil import parse_local as L


def make(n, room="HALL-A", start="2026-03-03 08:00", step_hours=1, price=1000):
    out = []
    t = L(start)
    for i in range(n):
        out.append(Booking(f"B{i + 1:04d}", room, "C0001", t, t + timedelta(minutes=30), 1, price,
                           created_at=L("2026-03-01 09:00")))
        t += timedelta(hours=step_hours)
    return out


class Pagination(unittest.TestCase):
    def test_full_pages(self):
        items = make(20)
        p1 = search.paginate(items, 1, 10)
        p2 = search.paginate(items, 2, 10)
        self.assertEqual([b.id for b in p1.items], [f"B{i:04d}" for i in range(1, 11)])
        self.assertEqual([b.id for b in p2.items], [f"B{i:04d}" for i in range(11, 21)])
        self.assertEqual((p1.total_pages, p1.has_next, p2.has_next, p2.has_previous), (2, True, False, True))
        self.assertEqual((p2.first_number, p2.last_number), (11, 20))

    def test_single_short_page(self):
        p = search.paginate(make(4), 1, 10)
        self.assertEqual((len(p.items), p.total, p.total_pages, p.has_next), (4, 4, 1, False))

    def test_empty(self):
        p = search.paginate([], 1, 10)
        self.assertEqual((p.items, p.total_pages, p.first_number, p.last_number), ([], 1, 0, 0))

    def test_page_after_last(self):
        with self.assertRaises(ValidationError):
            search.paginate(make(20), 3, 10)

    def test_bad_page_arguments(self):
        for page, size in ((0, 10), (1, 0), (1, 101), ("x", 10)):
            with self.assertRaises(ValidationError):
                search.paginate(make(3), page, size)

    def test_default_page_size(self):
        p = search.paginate(make(10))
        self.assertEqual((p.page_size, len(p.items), p.total_pages), (10, 10, 1))


class Filtering(unittest.TestCase):
    def test_room_and_status(self):
        items = make(3) + make(2, room="STUDIO")
        items[0].status = "cancelled"
        page = search.search(items, search.BookingFilter(room_id="HALL-A", status="confirmed"))
        self.assertEqual(page.total, 2)

    def test_date_range_is_local_and_inclusive(self):
        items = make(4, start="2026-03-02 21:00", step_hours=24)   # 2nd, 3rd, 4th, 5th at 21:00 local
        flt = search.BookingFilter(first_day=date(2026, 3, 3), last_day=date(2026, 3, 4))
        self.assertEqual([b.id for b in search.search(items, flt).items], ["B0002", "B0003"])

    def test_text(self):
        items = make(3)
        items[1].notes = "Board MEETING"
        self.assertEqual([b.id for b in search.search(items, search.BookingFilter(text="meeting")).items],
                         ["B0002"])

    def test_sort_price_with_tie_break(self):
        items = make(4)
        items[0].price_cents = 500
        items[3].price_cents = 5000
        page = search.search(items, sort="price")
        self.assertEqual([b.id for b in page.items], ["B0004", "B0002", "B0003", "B0001"])

    def test_unknown_sort(self):
        with self.assertRaises(ValidationError):
            search.search(make(2), sort="colour")


if __name__ == "__main__":
    unittest.main()
