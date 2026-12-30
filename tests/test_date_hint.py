import unittest

import matchbook


class DateHintTests(unittest.TestCase):
    def test_the_error_names_the_option_to_use(self):
        with self.assertRaises(ValueError) as caught:
            matchbook.parse_date("01-12-2026")
        self.assertIn("--date-format %d-%m-%Y", str(caught.exception))
        self.assertIn("(month first)", str(caught.exception))
        with self.assertRaises(ValueError) as caught:
            matchbook.parse_date("yesterday")
        self.assertIn("2026-12-31", str(caught.exception))
