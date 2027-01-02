import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import matchbook


class UntilTest(unittest.TestCase):
    def test_later_entries_are_left_out_but_can_still_settle(self):
        with tempfile.TemporaryDirectory() as folder:
            bank, ledger = Path(folder) / "b.csv", Path(folder) / "l.csv"
            bank.write_text("date,amount,reference\n2027-02-01,10,INV1\n2027-02-02,99,X\n", encoding="utf-8")
            ledger.write_text("date,amount,reference\n2027-01-31,10,INV1\n2027-02-02,99,Y\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(matchbook.main([str(bank), str(ledger), "--until", "2027-01-31"]), 0)
        self.assertIn("1 matched, 0 open in bank, 0 open in ledger", out.getvalue())

if __name__ == "__main__":
    unittest.main()
