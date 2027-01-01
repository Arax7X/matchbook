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


class TrailingMinus(unittest.TestCase):
    def test_minus_after_the_number(self):
        rows = load("date,amount,reference\n2026-01-01,5.00-,A\n")
        self.assertEqual(rows[0]["amount"], Decimal("-5.00"))

if __name__ == "__main__":
    unittest.main()
