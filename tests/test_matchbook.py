import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

import matchbook

EXAMPLES = Path(__file__).parent.parent / "examples"


def row(line, amount, reference="", day=1):
    return {"line": line, "date": date(2026, 1, day), "amount": Decimal(amount),
            "reference": reference}


class Matchbook(unittest.TestCase):
    def test_example(self):
        matches, bank, ledger = matchbook.match(
            matchbook.read(EXAMPLES / "bank.csv"), matchbook.read(EXAMPLES / "ledger.csv"))
        self.assertEqual(len(matches), 3)
        self.assertEqual([r["line"] for r in bank], [5])
        self.assertEqual([r["line"] for r in ledger], [6])

    def test_two_possible_entries_are_left_open(self):
        matches, _, _ = matchbook.match([row(2, "10")], [row(2, "10"), row(3, "10")])
        self.assertEqual(matches, [])

    def test_two_payments_for_one_entry_are_left_open(self):
        matches, _, _ = matchbook.match([row(2, "10"), row(3, "10")], [row(2, "10")])
        self.assertEqual(matches, [])

    def test_different_references_are_left_open(self):
        self.assertEqual(matchbook.match([row(2, "10", "A1")], [row(2, "10", "B2")])[0], [])

    def test_open_entries_are_written_safely(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "open.csv"
            matchbook.write_open(path, [row(2, "-5", "=1+1")], [])
            self.assertIn("bank,2,2026-01-01,-5,'=1+1", path.read_text(encoding="utf-8-sig"))

    def test_dates_too_far_apart(self):
        self.assertEqual(matchbook.match([row(2, "10", day=1)], [row(2, "10", day=9)])[0], [])

    def test_amounts_are_read_strictly(self):
        self.assertEqual(matchbook.parse_amount("1,234.50"), Decimal("1234.50"))
        self.assertEqual(matchbook.parse_amount("-1.234,50", ","), Decimal("-1234.50"))
        for bad in ("1,23", "12,34.0", "", "1e5", "NaN"):
            with self.assertRaises(ValueError):
                matchbook.parse_amount(bad)

    def test_bad_row_names_its_line(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "b.csv"
            path.write_text("Date;Amount;Reference\n2026-01-01;x;a\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line 2"):
                matchbook.read(path)

    def test_repeated_column_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.csv"
            path.write_text("supplier,number,date,amount,amount,reference\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "twice"):
                matchbook.read(path)


if __name__ == "__main__":
    unittest.main()
