import contextlib
import io
import unittest

import matchbook


class GithubFlagTest(unittest.TestCase):
    def test_annotations_are_not_mixed_into_json(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
            matchbook.main(["bank.csv", "ledger.csv", "--github", "--json"])
        self.assertEqual(stopped.exception.code, 2)

if __name__ == "__main__":
    unittest.main()
