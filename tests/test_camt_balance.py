import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import matchbook

BALANCE = ('<Bal><Tp><CdOrPrtry><Cd>{code}</Cd></CdOrPrtry></Tp><Amt Ccy="EUR">{amount}</Amt>'
           '<CdtDbtInd>CRDT</CdtDbtInd></Bal>')


def warnings(closing):
    document = ('<Document><BkToCstmrStmt><Stmt><Acct><Id><IBAN>NL00TEST0123456789</IBAN></Id></Acct>'
                + BALANCE.format(code="OPBD", amount="1000.00") + BALANCE.format(code="CLBD", amount=closing)
                + '<Ntry><Amt Ccy="EUR">100.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts>BOOK</Sts>'
                '<BookgDt><Dt>2026-01-05</Dt></BookgDt></Ntry></Stmt></BkToCstmrStmt></Document>')
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "s.xml"
        path.write_text(document, encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            matchbook.read_camt(path)
        return err.getvalue()


class BalanceTest(unittest.TestCase):
    def test_only_a_gap_is_reported(self):
        self.assertEqual(warnings("1100.00"), "")
        self.assertIn("do not add up", warnings("1250.00"))


if __name__ == "__main__":
    unittest.main()
