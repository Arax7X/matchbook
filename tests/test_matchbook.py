import contextlib
import io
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


def camt(*entries, extra=""):
    return ('<?xml version="1.0" encoding="UTF-8"?>' + extra +
            '<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"><BkToCstmrStmt>'
            '<Stmt><Acct><Id><IBAN>NL00TEST</IBAN></Id></Acct>' + "".join(entries) +
            '</Stmt></BkToCstmrStmt></Document>')


def entry(amount, direction="CRDT", status="<Cd>BOOK</Cd>", text="", end_to_end="NOTPROVIDED",
          currency="EUR"):
    return (f'<Ntry><Amt Ccy="{currency}">{amount}</Amt><CdtDbtInd>{direction}</CdtDbtInd>'
            f'<Sts>{status}</Sts><BookgDt><Dt>2026-01-01</Dt></BookgDt><NtryDtls><TxDtls>'
            f'<Refs><EndToEndId>{end_to_end}</EndToEndId></Refs>'
            f'<RmtInf><Ustrd>{text}</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>')


def statement(folder, content):
    path = Path(folder) / "s.xml"
    path.write_text(content, encoding="utf-8")
    return path


class Camt(unittest.TestCase):
    def read(self, content):
        with tempfile.TemporaryDirectory() as folder:
            return matchbook.read_camt(statement(folder, content))

    def test_signs_status_and_references(self):
        rows = self.read(camt(entry("10.50"), entry("3", "DBIT", "BOOK", end_to_end="A-1"),
                              entry("9", status="<Cd>PDNG</Cd>")))
        self.assertEqual([(r["amount"], r["reference"]) for r in rows],
                         [(Decimal("10.50"), ""), (Decimal("-3"), "A-1")])

    def test_reference_is_taken_from_text_only_when_one_fits(self):
        ledger = [row(2, "10", "INV-1001"), row(3, "10", "INV-1002"), row(4, "10", "INV-100")]
        bank = self.read(camt(entry("10", text="Payment inv-1001, thanks"),
                              entry("10", text="INV-1001 and INV-1002"),
                              entry("10", text="INV-100-2"),
                              entry("10", text="INV-9999")))
        matchbook.use_text(bank, ledger)
        self.assertEqual([r["reference"] for r in bank],
                         ["INV-1001", "INV-1001 and INV-1002", "INV-100-2", "INV-9999"])

    def test_payer_number_gives_way_to_our_invoice_in_the_text(self):
        ledger = [row(2, "10", "INV-1001"), row(3, "10", "77")]
        bank = self.read(camt(entry("10", end_to_end="000000001", text="Invoice INV-1001"),
                              entry("10", end_to_end="77", text="Invoice INV-1001"),
                              entry("10", end_to_end="X-9", text="no invoice here")))
        matchbook.use_text(bank, ledger)
        self.assertEqual([r["reference"] for r in bank], ["INV-1001", "77", "X-9"])

    def test_text_naming_another_invoice_stays_open(self):
        bank = self.read(camt(entry("10", text="INV-9999")))
        ledger = [row(2, "10", "INV-1001")]
        matchbook.use_text(bank, ledger)
        self.assertEqual(matchbook.match(bank, ledger)[0], [])

    def test_batch_with_different_references_has_none(self):
        two = entry("10", end_to_end="A").replace(
            "</NtryDtls>", "<TxDtls><Refs><EndToEndId>B</EndToEndId></Refs></TxDtls></NtryDtls>")
        self.assertEqual(self.read(camt(two))[0]["reference"], "")

    def test_refused_files(self):
        other = "</Stmt><Stmt><Acct><Id><IBAN>NL99OTHER</IBAN></Id></Acct></Stmt>"
        for content, message in (
                (camt(entry("1"), entry("1", currency="USD")), "currency"),
                (camt(entry("1")).replace("</Stmt>", other), "account"),
                (camt(entry("1,00")), "not an amount"),
                (camt(entry("1", "XXXX")), "CdtDbtInd"),
                (camt(entry("1"), extra='<!DOCTYPE d [<!ENTITY a "b">]>'), "DOCTYPE"),
                ("<Document><CstmrCdtTrfInitn/></Document>", "not a camt.053"),
                ("<Document>", "not readable XML"),
                ('<?xml version="1.0" encoding="nope"?><a/>', "not readable XML")):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                self.read(content)

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            xml = statement(folder, camt(entry("10", text="INV-1001")))
            ledger = Path(folder) / "l.csv"
            ledger.write_text("date,amount,reference\n2026-01-01,10.00,INV-1001\n", encoding="utf-8")
            self.assertEqual(matchbook.main([str(xml), str(ledger)]), 0)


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

class Totals(unittest.TestCase):
    def test_open_totals(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as folder:
            bank, ledger = Path(folder) / "bank.csv", Path(folder) / "ledger.csv"
            bank.write_text("date,amount,reference\n2026-01-01,10.00,A1\n")
            ledger.write_text("date,amount,reference\n2026-01-01,4.00,B2\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                matchbook.main([str(bank), str(ledger)])
        self.assertIn("difference 6.00", out.getvalue())

class Matched(unittest.TestCase):
    def test_pairs_are_written(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as folder:
            bank = Path(folder) / "bank.csv"
            bank.write_text("date,amount,reference\n2026-01-01,10.00,A1\n")
            target = Path(folder) / "matched.csv"
            with contextlib.redirect_stdout(io.StringIO()):
                matchbook.main([str(bank), str(bank), "--matched-csv", str(target)])
            self.assertIn("reference and amount", target.read_text(encoding="utf-8-sig"))

class Tolerance(unittest.TestCase):
    def test_fee_is_accepted_only_with_reference(self):
        bank = [row(1, "99.50", "INV-1"), row(2, "49.50")]
        ledger = [row(1, "100.00", "INV-1"), row(2, "50.00")]
        matches, open_bank, _ = matchbook.match(bank, ledger, tolerance=Decimal("1"))
        self.assertEqual([m["rule"] for m in matches], ["reference, amount differs by -0.50"])
        self.assertEqual(len(open_bank), 1)
        self.assertEqual(matchbook.match(bank, ledger)[0], [])

class Summary(unittest.TestCase):
    def test_only_totals_are_printed(self):
        import contextlib, io, tempfile, matchbook
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.csv"
            path.write_text("date,amount,reference\n2026-01-02,5.00,INV1\n")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                matchbook.main([str(path), str(path), "--summary"])
            self.assertEqual(out.getvalue(), "1 matched, 0 open in bank, 0 open in ledger\n")

class BadAmount(unittest.TestCase):
    def test_usage_error_instead_of_crash(self):
        import contextlib, io, matchbook
        for text in ("abc", "NaN", "Infinity"):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                matchbook.main(["a.csv", "b.csv", "--tolerance", text])
            self.assertEqual(raised.exception.code, 2)


class NeverForced(unittest.TestCase):
    def test_a_line_two_payments_could_take_stays_open(self):
        bank = [row(2, "100", day=5), row(3, "100", day=1)]
        ledger = [row(2, "100", day=3), row(3, "100", day=8)]
        self.assertEqual(matchbook.match(bank, ledger)[0], [])

    def test_blank_lines_do_not_shift_line_numbers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "b.csv")
            path.write_text("date,amount,reference\n2026-03-05,100,A\n\n2026-03-06,7,B\n")
            self.assertEqual([r["line"] for r in matchbook.read(path)], [2, 4])


class DateFormat(unittest.TestCase):
    def test_day_first_dates(self):
        import contextlib, io, tempfile, os, matchbook
        with tempfile.TemporaryDirectory() as folder:
            bank, ledger = os.path.join(folder, "b.csv"), os.path.join(folder, "l.csv")
            for path in (bank, ledger):
                with open(path, "w") as handle:
                    handle.write("date;amount;reference\n31-12-2026;10,00;INV-1\n")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(matchbook.main([bank, ledger, "--decimal", ","]), 2)
                self.assertEqual(matchbook.main(
                    [bank, ledger, "--decimal", ",", "--date-format", "%d-%m-%Y"]), 0)


class Currencies(unittest.TestCase):
    def test_another_currency_is_never_matched(self):
        with tempfile.TemporaryDirectory() as folder:
            ledger = Path(folder) / "l.csv"
            ledger.write_text("date,amount,reference,currency\n2026-01-01,100.00,INV1,usd\n",
                              encoding="utf-8")
            bank = statement(folder, camt(entry("100.00", end_to_end="INV1")))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(matchbook.main([str(bank), str(ledger)]), 1)
        self.assertIn("0 matched", out.getvalue())
        self.assertIn("open totals EUR: bank 100.00, ledger 0", out.getvalue())
        self.assertIn("open totals USD: bank 0, ledger 100.00", out.getvalue())

    def test_a_row_without_currency_still_matches(self):
        bank = [{**row(2, "5", "A"), "currency": "EUR"}]
        self.assertEqual(len(matchbook.match(bank, [row(2, "5", "A")])[0]), 1)


class ToleranceDirection(unittest.TestCase):
    def test_money_out_is_not_money_in(self):
        for bank, ledger in (("-0.40", "0.40"), ("0.40", "-0.40")):
            found = matchbook.match([row(2, bank, "A1")], [row(2, ledger, "A1")], 3, Decimal("1"))
            self.assertEqual(found[0], [])
        found = matchbook.match([row(2, "-9.50", "C1")], [row(2, "-10", "C1")], 3, Decimal("1"))
        self.assertEqual(len(found[0]), 1)


class CurrencyColumn(unittest.TestCase):
    def run_with(self, *extra):
        with tempfile.TemporaryDirectory() as folder:
            bank, ledger = Path(folder) / "b.csv", Path(folder) / "l.csv"
            bank.write_text("date,amount,reference,Ccy\n2026-01-01,100,INV1,EUR\n", encoding="utf-8")
            ledger.write_text("date,amount,reference,Ccy\n2026-01-01,100,INV1,USD\n", encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                status = matchbook.main([str(bank), str(ledger), *extra])
            return status, out.getvalue() + err.getvalue()

    def test_another_header_keeps_currencies_apart(self):
        status, out = self.run_with("--currency-column", "Ccy")
        self.assertEqual(status, 1)
        self.assertIn("0 matched", out)

    def test_a_header_that_is_not_there_is_an_error(self):
        status, out = self.run_with("--currency-column", "Valuta")
        self.assertEqual(status, 2)
        self.assertIn("missing column(s): Valuta", out)


class ExtraValues(unittest.TestCase):
    def test_an_unquoted_separator_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.csv"
            path.write_text("date,amount,reference\n2026-01-01,1,234.50,INV-1\n")
            with self.assertRaisesRegex(ValueError, "line 2: more values"):
                matchbook.read(path)
            # A separator left at the end of a line is harmless.
            path.write_text("date,amount,reference\n2026-01-01,1.00,INV-1,,\n")
            self.assertEqual(matchbook.read(path)[0]["amount"], Decimal("1.00"))


class CurrencyInFiles(unittest.TestCase):
    def test_open_and_matched_entries_say_their_currency(self):
        usd = dict(row(2, "10", "A1"), currency="USD")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "out.csv"
            matchbook.write_open(path, [usd], [])
            self.assertIn("bank,2,2026-01-01,10,A1,USD", path.read_text(encoding="utf-8-sig"))
            # A ledger line without a currency takes that of the payment.
            matchbook.write_matched(path, matchbook.match([usd], [row(3, "10", "A1")])[0])
            self.assertIn("A1,reference and amount,USD", path.read_text(encoding="utf-8-sig"))


class PaidOutAndIn(unittest.TestCase):
    def test_two_columns_make_one_signed_amount(self):
        with tempfile.TemporaryDirectory() as folder:
            bank, ledger = Path(folder) / "bank.csv", Path(folder) / "ledger.csv"
            bank.write_text("date,Money out,Money in,reference\n"
                            "2026-01-01,12.50,,A1\n2026-01-01,-3.00,,A2\n2026-01-01,0.00,7.00,A3\n")
            ledger.write_text("date,amount,reference\n2026-01-01,-12.50,A1\n"
                              "2026-01-01,-3.00,A2\n2026-01-01,7.00,A3\n")
            flags = ["--paid-out-column", "Money out", "--paid-in-column", "Money in"]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(matchbook.main([str(bank), str(ledger), *flags]), 0)
            for bad in ("2026-01-01,,,A1", "2026-01-01,1.00,2.00,A1"):
                bank.write_text(f"date,Money out,Money in,reference\n{bad}\n")
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(matchbook.main([str(bank), str(ledger), *flags]), 2)


if __name__ == "__main__":
    unittest.main()
