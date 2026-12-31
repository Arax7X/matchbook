import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import matchbook


class BankColumnTests(unittest.TestCase):
    def test_the_two_files_may_name_their_columns_differently(self):
        with tempfile.TemporaryDirectory() as folder:
            bank, ledger = Path(folder) / "bank.csv", Path(folder) / "ledger.csv"
            bank.write_text("Booked,Value,Memo\n01/12/2026,5.00,INV1\n")
            ledger.write_text("date,amount,reference\n2026-12-01,5.00,INV1\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = matchbook.main([str(bank), str(ledger), "--bank-date-column", "Booked",
                                       "--bank-amount-column", "Value", "--bank-reference-column", "Memo",
                                       "--bank-date-format", "%d/%m/%Y"])
        self.assertEqual(code, 0, out.getvalue())
        self.assertIn("1 matched", out.getvalue())
