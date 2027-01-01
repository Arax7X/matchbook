import unittest
from decimal import Decimal

import matchbook


class AmountSignsTest(unittest.TestCase):
    def test_narrow_space_and_minus_sign(self):
        self.assertEqual(matchbook.parse_amount("1\u202f100,00", ","), Decimal("1100.00"))
        self.assertEqual(matchbook.parse_amount("\u22125.00"), Decimal("-5.00"))


if __name__ == "__main__":
    unittest.main()
