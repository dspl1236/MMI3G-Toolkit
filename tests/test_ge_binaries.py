"""ge-binaries: copies the unit's GEMMI files to the card.
Host-only: the unit's files are stand-ins.

Set MMI_TEST_SHELL to a Korn/POSIX shell to exercise a specific
interpreter (defaults to /bin/sh)."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'modules' / 'ge-binaries' / 'scripts' / 'ge_binaries.sh'
NAV_GEMMI = '/mnt/nav/gemmi'
EFS_GEMMI = '/mnt/efs-system/gemmi'
NAV_FILES = ('libembeddedearth.so', 'gemmi_final', 'drivers.ini')


class GeBinariesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.sd = root / 'sd'
        self.sd.mkdir()
        self.unit = root / 'unit'
        self.bin = root / 'bin'
        self.bin.mkdir()
        self.scripts = root / 'scripts'
        self.scripts.mkdir()
        nav = self.unit / NAV_GEMMI.lstrip('/')
        nav.mkdir(parents=True)
        for name in NAV_FILES:
            (nav / name).write_bytes(b'\x7fELF ' + name.encode())
        (self.unit / 'sw_trainname.txt').write_text('HN+_US_AU3G_P0925   \n')
        self.write_tool('mkdir', 'case "$1" in -p) echo "mkdir: -p fails on the unit card" >&2; exit 1;; esac; exec /bin/mkdir "$@"')
        for tool in ('ifconfig', 'route'):
            self.write_tool(tool, f'echo {tool} output')
        text = SOURCE.read_text()
        for original in (NAV_GEMMI, EFS_GEMMI, '/dev/shmem/sw_trainname.txt'):
            self.assertIn(original, text)
        text = text.replace(NAV_GEMMI, f'{self.unit}{NAV_GEMMI}')
        text = text.replace(EFS_GEMMI, f'{self.unit}{EFS_GEMMI}')
        text = text.replace('/dev/shmem/sw_trainname.txt', f'{self.unit}/sw_trainname.txt')
        self.script = self.scripts / 'ge_binaries.sh'
        self.script.write_text(text)

    def write_tool(self, name, body):
        tool = self.bin / name
        tool.write_text(f'#!/bin/sh\n{body}\n')
        tool.chmod(0o755)

    def run_it(self):
        env = {'PATH': f'{self.bin}:/usr/bin:/bin', 'MMI_COMMAND_BUDGET': '5', 'LARGE_COPY_BUDGET': '5',
               'PROBE_BUDGET': '5'}
        out = subprocess.run([os.environ.get('MMI_TEST_SHELL', '/bin/sh'), str(self.script), str(self.sd)],
                             capture_output=True, text=True, timeout=60, env=env)
        copies = list((self.sd / 'var' / 'ge-binaries').iterdir())
        self.assertEqual(len(copies), 1, copies)
        return out, copies[0]

    def test_copies_each_file_into_its_volume_folder_with_its_sum(self):
        out, copies = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        for name in NAV_FILES:
            copy = copies / 'nav' / name
            self.assertEqual(copy.read_bytes(), b'\x7fELF ' + name.encode())
        checksums = (copies / 'checksums.txt').read_text().splitlines()
        self.assertEqual(len(checksums), len(NAV_FILES), checksums)
        self.assertRegex(checksums[0], r'^\d+ \d+ /.*/libembeddedearth\.so$')
        report = (copies / 'report.log').read_text()
        self.assertIn('train: HN+_US_AU3G_P0925   \n', report)
        self.assertIn(f'absent: {self.unit}{EFS_GEMMI}\n', report)
        self.assertIn('ifconfig output\n', report)
        self.assertTrue(report.endswith('RESULT: OK\n'), report)

    def test_a_copy_that_differs_fails_the_run(self):
        self.write_tool('cp', '/bin/cp "$@" && for last; do :; done; echo tampered >> "$last"')
        out, copies = self.run_it()
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn(f'RESULT: FAILED ({len(NAV_FILES)})\n', (copies / 'report.log').read_text())

    def test_runs_the_probe_beside_it_with_the_card_path(self):
        (self.scripts / 'ge_probe.sh').write_text('echo "$SDPATH" > "$SDPATH/probe-ran"\n')
        self.write_tool('ksh', 'exec /bin/sh "$@"')
        out, _ = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual((self.sd / 'probe-ran').read_text().strip(), str(self.sd))
        self.assertIn('ge_probe.sh exit 0', out.stdout)

    def test_without_the_probe_nothing_else_runs(self):
        out, _ = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertNotIn('ge_probe.sh', out.stdout)


if __name__ == '__main__':
    unittest.main()
