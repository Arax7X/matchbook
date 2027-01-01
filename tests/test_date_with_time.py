import datetime
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import matchbook


def load(text):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "file.csv"
        path.write_bytes(text.encode("utf-8"))
        return matchbook.read(path)


class DateWithTime(unittest.TestCase):
    def test_the_time_is_left_out(self):
        for stamp in ("2026-01-01 00:00:00", "2026-01-01T23:30:00.000+01:00", "2026-01-01 9:05"):
            rows = load("date,amount,reference\n" + stamp + ",5.00,A\n")
            self.assertEqual(rows[0]["date"], datetime.date(2026, 1, 1), stamp)

if __name__ == "__main__":
    unittest.main()
