"""can-diag stops straight away unless the card asks for it: the experiment's
premise did not hold (no diagnostic tester in the navigation process or the
IOC). Host-only: the script runs against a temporary card folder.

Set MMI_TEST_SHELL to a Korn/POSIX shell to exercise a specific
interpreter (defaults to /bin/sh)."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'modules' / 'can-diag' / 'scripts' / 'can_diag.sh'


class CanDiagGuardTests(unittest.TestCase):
    def test_it_stops_without_the_opt_in_file(self):
        with tempfile.TemporaryDirectory() as card:
            out = subprocess.run([os.environ.get('MMI_TEST_SHELL', '/bin/sh'), str(SCRIPT), card],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn('can-diag: not run', out.stdout)
            log = (Path(card) / 'can_diag.log').read_text()
            self.assertIn('can-diag-run-anyway', log)
            self.assertNotIn('Deploying Binaries', log)
            self.assertEqual(sorted(p.name for p in Path(card).iterdir()), ['can_diag.log'])


if __name__ == '__main__':
    unittest.main()
