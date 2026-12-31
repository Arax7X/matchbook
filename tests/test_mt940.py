import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import matchbook

STATEMENT = """{1:F01BANKNL2AXXXX0000000000}{2:I940BANKNL2AXXXXN}{4:
:20:STMT1
:25:NL00TEST0123456789
:28C:1/1
:60F:C260101EUR1000,00
:61:2601050105C100,00NTRFINV-1001//BANK1
:86:Payment from a customer
:61:2601060106D25,5NCHGNONREF
:86:Fee for invoice INV-2002
second line
:61:2601070107RC10,00NTRFINV-3003
:62F:C260107EUR1064,50
-}
"""


class Mt940Test(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "statement.sta"
            path.write_bytes(text.replace("\n", "\r\n").encode())
            self.assertTrue(matchbook.is_mt940(path))
            return matchbook.read_mt940(path)

    def test_amounts_references_and_text(self):
        rows = self.read(STATEMENT)
        self.assertEqual([row["amount"] for row in rows], [Decimal("100.00"), Decimal("-25.5"), Decimal("-10.00")])
        self.assertEqual([row["reference"] for row in rows], ["INV-1001", "", "INV-3003"])
        self.assertEqual(rows[1]["text"], "Fee for invoice INV-2002 second line")
        self.assertEqual({row["currency"] for row in rows}, {"EUR"})
        self.assertEqual(str(rows[0]["date"]), "2026-01-05")

    def test_two_accounts_and_a_broken_line_are_refused(self):
        with self.assertRaisesRegex(ValueError, "more than one account"):
            self.read(STATEMENT + STATEMENT.replace("0123456789", "9876543210"))
        with self.assertRaisesRegex(ValueError, "cannot read"):
            self.read(STATEMENT.replace(":61:2601050105C100,00NTRFINV-1001//BANK1", ":61:oops"))


if __name__ == "__main__":
    unittest.main()
