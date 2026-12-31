import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import matchbook


class MarkdownTest(unittest.TestCase):
    def test_open_entries_become_a_table(self):
        with tempfile.TemporaryDirectory() as folder:
            bank, ledger = Path(folder) / "bank.csv", Path(folder) / "ledger.csv"
            bank.write_text("date,amount,reference\n2026-01-05,10.00,A|1\n", encoding="utf-8")
            ledger.write_text("date,amount,reference\n2026-01-05,20.00,B-2\n", encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                status = matchbook.main([str(bank), str(ledger), "--markdown"])
        lines = out.getvalue().splitlines()
        self.assertEqual(status, 1)
        self.assertIn("| bank | 2 | 2026-01-05 | 10.00 | A\\|1 |", lines)
        self.assertEqual(lines[-1], "0 matched, 1 open in bank, 1 open in ledger")


if __name__ == "__main__":
    unittest.main()
