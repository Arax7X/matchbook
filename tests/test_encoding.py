import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "\u0141ukasz"


class NarrowOutputTests(unittest.TestCase):
    def arguments(self, folder):
        for name, row in (("bank.csv", "2026-01-01,10.00"), ("ledger.csv", "2026-03-01,11.00")):
            (folder / name).write_text(f"date,amount,reference\n{row},{NAME}\n", encoding="utf-8")
        return ["bank.csv", "ledger.csv"]

    def test_a_name_the_output_cannot_hold_does_not_end_the_run(self):
        # cp1252 is what redirected output is written in on many Windows machines.
        with tempfile.TemporaryDirectory() as temporary:
            arguments = self.arguments(Path(temporary))
            done = subprocess.run(
                [sys.executable, str(ROOT / "matchbook.py"), *arguments], cwd=temporary,
                env={**os.environ, "PYTHONIOENCODING": "cp1252"}, capture_output=True, timeout=60)
        self.assertNotIn(b"Traceback", done.stderr)
        self.assertIn(b"\\u0141", done.stdout)


if __name__ == "__main__":
    unittest.main()
