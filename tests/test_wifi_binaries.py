"""wifi-binaries: copies the factory files wifi-sta checks to the card.
Host-only: the unit's files are stand-ins.

Set MMI_TEST_SHELL to a Korn/POSIX shell to exercise a specific
interpreter (defaults to /bin/sh)."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'modules' / 'wifi-binaries' / 'scripts' / 'wifi_binaries.sh'
UNIT_FILES = ('/lib/dll/devnp-mv8688uap.so', '/usr/sbin/dhcp.client', '/etc/dhcp/dhcp-up')


class WifiBinariesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.sd = root / 'sd'
        self.sd.mkdir()
        self.unit = root / 'unit'
        self.bin = root / 'bin'
        self.bin.mkdir()
        for unit_file in UNIT_FILES:
            stand_in = self.unit / unit_file.lstrip('/')
            stand_in.parent.mkdir(parents=True, exist_ok=True)
            stand_in.write_bytes(b'\x7fELF ' + unit_file.encode())
        (self.unit / 'sw_trainname.txt').write_text('HN+_US_AU3G_P0925   \n')
        self.write_tool('use', 'echo "NAME=${2##*/}"')
        text = SOURCE.read_text()
        for original in UNIT_FILES + ('/dev/shmem/sw_trainname.txt',):
            self.assertIn(original, text)
        for unit_file in UNIT_FILES:
            text = text.replace(unit_file, f'{self.unit}{unit_file}')
        text = text.replace('/dev/shmem/sw_trainname.txt', f'{self.unit}/sw_trainname.txt')
        self.script = root / 'wifi_binaries.sh'
        self.script.write_text(text)

    def write_tool(self, name, body):
        tool = self.bin / name
        tool.write_text(f'#!/bin/sh\n{body}\n')
        tool.chmod(0o755)

    def run_it(self):
        env = {'PATH': f'{self.bin}:/usr/bin:/bin', 'MMI_COMMAND_BUDGET': '5'}
        out = subprocess.run([os.environ.get('MMI_TEST_SHELL', '/bin/sh'), str(self.script), str(self.sd)],
                             capture_output=True, text=True, timeout=60, env=env)
        copies = list((self.sd / 'var' / 'wifi-binaries').iterdir())
        self.assertEqual(len(copies), 1, copies)
        return out, copies[0]

    def test_copies_each_file_with_its_sum_and_build_info(self):
        out, copies = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        for unit_file in UNIT_FILES:
            name = unit_file.rsplit('/', 1)[1]
            self.assertEqual((copies / name).read_bytes(), b'\x7fELF ' + unit_file.encode())
            self.assertEqual((copies / f'{name}.use.txt').read_text(), f'NAME={name}\n')
        checksums = (copies / 'checksums.txt').read_text().splitlines()
        self.assertEqual(len(checksums), 3, checksums)
        self.assertTrue(checksums[0].endswith('/lib/dll/devnp-mv8688uap.so'), checksums)
        self.assertRegex(checksums[0], r'^\d+ \d+ /')
        report = (copies / 'report.log').read_text()
        self.assertIn('train: HN+_US_AU3G_P0925   \n', report)
        self.assertTrue(report.endswith('RESULT: OK\n'), report)

    def test_absent_file_is_reported_not_failed(self):
        (self.unit / 'etc' / 'dhcp' / 'dhcp-up').unlink()
        out, copies = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn(f'absent: {self.unit}/etc/dhcp/dhcp-up\n', (copies / 'report.log').read_text())

    def test_a_copy_that_differs_fails_the_run(self):
        self.write_tool('cp', '/bin/cp "$@" && for last; do :; done; echo tampered >> "$last"')
        out, copies = self.run_it()
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn('RESULT: FAILED (3)\n', (copies / 'report.log').read_text())

    def test_missing_use_tool_still_copies(self):
        (self.bin / 'use').unlink()
        out, copies = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue((copies / 'dhcp.client').is_file())


if __name__ == '__main__':
    unittest.main()
