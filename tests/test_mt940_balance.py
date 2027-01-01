import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import matchbook

STATEMENT = """:20:S
:25:NL00TEST0123456789
:60F:C260101EUR1000,00
:61:2601050105C100,00NTRFINV-1
:62F:C260105EUR{closing}
"""


def warnings(closing):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "s.sta"
        path.write_text(STATEMENT.format(closing=closing), encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            matchbook.read_mt940(path)
        return err.getvalue()


class BalanceTest(unittest.TestCase):
    def test_only_a_gap_is_reported(self):
        self.assertEqual(warnings("1100,00"), "")
        self.assertIn("do not add up", warnings("1250,00"))


if __name__ == "__main__":
    unittest.main()
