import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gcal  # noqa: E402

ALL_DAY = {"start": {"date": "2030-01-02"}, "end": {"date": "2030-01-04"}}


def timed(start, end):
    return {"start": {"dateTime": f"2030-01-{start}:00"}, "end": {"dateTime": f"2030-01-{end}:00"}}


class CalendarTest(unittest.TestCase):
    def test_all_day_end_is_exclusive_in_google_and_inclusive_here(self):
        start, end, all_day = gcal.span(ALL_DAY)
        self.assertEqual((2, 3, True), (start.day, end.day, all_day))
        body = gcal.times(start, end, True)
        self.assertEqual("2030-01-04", body["end"]["date"])
        self.assertIsNone(body["end"]["dateTime"])

    def test_on_day_orders_and_stops_at_midnight(self):
        late = timed("02T22:00", "03T00:00")
        early = timed("02T08:00", "02T09:00")
        self.assertEqual([ALL_DAY, early, late], gcal.on_day([late, early, ALL_DAY], dt.date(2030, 1, 2)))
        self.assertEqual([ALL_DAY], gcal.on_day([late, early, ALL_DAY], dt.date(2030, 1, 3)))


if __name__ == "__main__":
    unittest.main()
