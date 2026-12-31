import unittest
from datetime import date
from decimal import Decimal

import matchbook


def row(line, amount, reference, currency=""):
    made = {"line": line, "date": date(2026, 3, 2), "amount": Decimal(amount),
            "reference": reference}
    if currency:
        made["currency"] = currency
    return made


class LetterTests(unittest.TestCase):
    def test_references_in_other_letters_still_differ(self):
        for one, two in (("Аренда", "Зарплата"), ("Å-1001", "Ä-1001"), ("Miete", "Аренда")):
            matches = matchbook.match([row(2, "50", one)], [row(2, "50", two)])[0]
            self.assertEqual(matches, [], (one, two))

    def test_case_and_punctuation_still_do_not_matter(self):
        for one, two in (("faktura åä-7", "FAKTURA ÅÄ 7"), ("Straße 12", "STRASSE-12"),
                         ("Mu\u0308ller 5", "M\u00fcller 5")):
            matches = matchbook.match([row(2, "50", one)], [row(2, "50", two)])[0]
            self.assertEqual([m["rule"] for m in matches], ["reference and amount"], (one, two))
