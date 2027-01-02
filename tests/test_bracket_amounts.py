import unittest
from decimal import Decimal

import matchbook


class BracketAmounts(unittest.TestCase):
    def test_brackets_mean_minus(self):
        self.assertEqual(matchbook.parse_amount("(1,250.00)"), Decimal("-1250.00"))
        self.assertEqual(matchbook.parse_amount("(12,50)", ","), Decimal("-12.50"))

    def test_brackets_with_a_sign_are_refused(self):
        for text in ("(-5.00)", "(5.00", "()"):
            with self.assertRaises(ValueError, msg=text):
                matchbook.parse_amount(text)


if __name__ == "__main__":
    unittest.main()
