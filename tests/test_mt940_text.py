import tempfile
import unittest
from pathlib import Path

import matchbook


def text_of(details):
    statement = (":20:X\n:25:123\n:60F:C261201EUR0,00\n:61:261201C100,00NTRFNONREF\n:86:"
                 + details + "\n:62F:C261201EUR100,00\n-\n")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "statement.sta"
        path.write_bytes(statement.replace("\n", "\r\n").encode())
        return matchbook.read_mt940(path)[0]["text"]


def found(details):
    bank = [{"reference": "", "text": text_of(details)}]
    matchbook.use_text(bank, [{"reference": "INV-001"}])
    return bank[0]["reference"]


class Mt940TextTest(unittest.TestCase):
    def test_a_reference_cut_by_the_line_length(self):
        first = "Payment for the services of December, see our invoice number INV-0"
        first = first[-65:]
        self.assertEqual(found(first + "\n01 thank you"), "INV-001")

    def test_german_numbered_parts(self):
        self.assertEqual(found("166?00SEPA?20INV-001?32ACME GMBH"), "INV-001")
        self.assertEqual(found("166?00SEPA?20SVWZ+Rechnung INV-?21001?32ACME"), "INV-001")
        self.assertEqual(found("166?00SEPA?20EREF+INV-001?21SVWZ+Danke"), "INV-001")

    def test_the_bank_code_is_not_payment_text(self):
        self.assertEqual(text_of("166?20Rent?3010020030?31123456"), "Rent")

    def test_dutch_codes(self):
        self.assertEqual(found("/TRTP/SEPA/IBAN/NL00X/REMI/INV-001/EREF/NOTPROVIDED"), "INV-001")
        self.assertEqual(found("/EREF/x//REMI/USTD//INV-001/"), "INV-001")

    def test_short_lines_stay_apart(self):
        self.assertEqual(text_of("Invoice INV-001\nthank you"), "Invoice INV-001 thank you")


if __name__ == "__main__":
    unittest.main()
