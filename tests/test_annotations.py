import unittest

import matchbook


class AnnotationTest(unittest.TestCase):
    def test_the_line_is_marked_and_text_cannot_start_a_command(self):
        row = {"line": 4, "amount": 5, "currency": "EUR", "reference": "a\n::error::x"}
        self.assertEqual(matchbook.annotation("a,b.csv", row),
                         "::warning file=a%2Cb.csv,line=4::open: 5 EUR a%0A::error::x")

    def test_an_entry_number_is_not_a_line(self):
        row = {"line": 4, "unit": "entry", "amount": 5, "reference": "r"}
        self.assertEqual(matchbook.annotation("s.xml", row), "::warning file=s.xml::open: 5 r")

if __name__ == "__main__":
    unittest.main()
