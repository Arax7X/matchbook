import unittest

import matchbook
from test_letters import row


class MixedCurrencySumTests(unittest.TestCase):
    def test_amounts_in_two_currencies_are_not_added_up(self):
        ledger = [row(2, "100", "BATCH 7", "EUR"), row(3, "200", "BATCH 7", "USD")]
        self.assertEqual(matchbook.match([row(2, "300", "BATCH 7")], ledger)[0], [])
