import tempfile
import unittest
from pathlib import Path

import matchbook

BODY = ":20:X\r\n:25:123\r\n:60F:C261201EUR0,00\r\n:61:261201C100,00NTRFINV-001\r\n:62F:C261201EUR100,00\r\n-\r\n"


class Mt940PreambleTest(unittest.TestCase):
    def test_lines_before_the_first_field(self):
        for preamble in (":940:\r\n", "ABNANL2A\r\n940\r\nABNANL2A\r\n"):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "statement.sta"
                path.write_bytes((preamble + BODY).encode())
                self.assertTrue(matchbook.is_mt940(path))
                self.assertEqual(matchbook.read_mt940(path)[0]["reference"], "INV-001")


if __name__ == "__main__":
    unittest.main()
