import contextlib
import io
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import matchbook

BANK = "date,amount,reference,Type\n2026-01-05,100.00,INV-1,Debit\n2026-01-06,40.00,INV-2,CR\n"
LEDGER = "date,amount,reference\n2026-01-05,-100.00,INV-1\n2026-01-06,40.00,INV-2\n"


def run(bank, *extra):
    with tempfile.TemporaryDirectory() as folder:
        one, two = Path(folder, "bank.csv"), Path(folder, "ledger.csv")
        one.write_text(bank, encoding="utf-8")
        two.write_text(LEDGER, encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = matchbook.main([str(one), str(two), *extra])
        return code, out.getvalue(), err.getvalue()


class DirectionColumn(unittest.TestCase):
    def test_a_debit_is_money_out(self):
        code, out, _ = run(BANK, "--bank-direction-column", "type")
        self.assertEqual(code, 0, out)
        self.assertIn("2 matched", out)

    def test_an_unknown_mark_stops_the_run(self):
        code, _, err = run(BANK.replace("Debit", "Fee"), "--bank-direction-column", "Type")
        self.assertEqual(code, 2)
        self.assertIn("line 2", err)

    def test_a_negative_credit_stops_the_run(self):
        code, _, err = run(BANK.replace("40.00,INV-2", "-40.00,INV-2"), "--bank-direction-column", "Type")
        self.assertEqual(code, 2)

    def test_a_missing_column_is_named(self):
        code, _, err = run(BANK, "--bank-direction-column", "Sign")
        self.assertIn("Sign", err)
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
