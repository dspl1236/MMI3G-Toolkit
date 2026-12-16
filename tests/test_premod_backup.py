"""premod-backup: copies lsd.sh, engdefs and /HBpersistence to the card.
Host-only: the unit's files are stand-ins.

Set MMI_TEST_SHELL to a Korn/POSIX shell to exercise a specific
interpreter (defaults to /bin/sh)."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'modules' / 'premod-backup' / 'scripts' / 'premod_backup.sh'


class PremodBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.sd = root / 'sd'
        self.sd.mkdir()
        self.unit = root / 'unit'
        self.bin = root / 'bin'
        self.bin.mkdir()
        self.make_unit()
        text = SOURCE.read_text()
        for original, replacement in (
                ('/mnt/efs-system/lsd/lsd.sh', f'{self.unit}/lsd/lsd.sh'),
                ('/mnt/efs-system/engdefs', f'{self.unit}/engdefs'),
                ('=/HBpersistence', f'={self.unit}/HBpersistence'),
                ('/dev/shmem/sw_trainname.txt', f'{self.unit}/sw_trainname.txt')):
            self.assertIn(original, text)
            text = text.replace(original, replacement)
        self.script = root / 'premod_backup.sh'
        self.script.write_text(text)

    def make_unit(self):
        """/HBpersistence is a link to efs-persist, as on an HN+ P0925 unit."""
        persist = self.unit / 'efs-persist'
        for folder in ('lsd', 'engdefs', 'efs-persist/FSC', 'efs-persist/boardbook'):
            (self.unit / folder).mkdir(parents=True)
        (self.unit / 'HBpersistence').symlink_to(persist)
        (self.unit / 'lsd' / 'lsd.sh').write_text('#!/bin/ksh\necho factory\n')
        (self.unit / 'engdefs' / 'Main.esd').write_text('screen Main\n')
        (persist / 'DBGModeActive').write_text('')
        (persist / '.hidden').write_text('x')
        (persist / 'FSC' / 'a.fsc').write_bytes(b'\x00\x01')
        (persist / 'boardbook' / 'manual.html').write_text('<html>')
        (persist / 'engdefs').symlink_to(self.unit / 'engdefs')
        (persist / 'Splashscreen.png').symlink_to(self.unit / 'lsd' / 'lsd.sh')
        (self.unit / 'sw_trainname.txt').write_text('HN+R_US_AU_K0942_3\n')

    def run_it(self, extra_path=None, path=None):
        prefix = f'{extra_path}:' if extra_path else ''
        env = {'PATH': path or f'{prefix}/usr/bin:/bin', 'MMI_COPY_BUDGET': '5'}
        out = subprocess.run([os.environ.get('MMI_TEST_SHELL', '/bin/sh'), str(self.script), str(self.sd)],
                             capture_output=True, text=True, timeout=60, env=env)
        backups = list((self.sd / 'var' / 'premod-backup').iterdir())
        self.assertEqual(len(backups), 1, backups)
        return out, backups[0]

    def test_copies_every_file_and_records_checksums(self):
        out, backup = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertEqual((backup / 'lsd.sh').read_text(), '#!/bin/ksh\necho factory\n')
        self.assertEqual((backup / 'engdefs' / 'Main.esd').read_text(), 'screen Main\n')
        self.assertEqual((backup / 'HBpersistence' / 'FSC' / 'a.fsc').read_bytes(), b'\x00\x01')
        self.assertTrue((backup / 'HBpersistence' / '.hidden').is_file())
        checksums = (backup / 'checksums.txt').read_text()
        for name in ('./FSC/a.fsc', './.hidden', './Main.esd'):
            self.assertIn(name, checksums)
        log = (backup / 'backup.log').read_text()
        self.assertIn('train: HN+R_US_AU_K0942_3\n', log)
        self.assertTrue(log.endswith('RESULT: OK\n'), log)
        self.assertIn('[premod-backup] RESULT: OK', out.stdout)

    def test_a_3g_basic_without_sed(self):
        # A 3G Basic 9302 (issue #59): no sed, and no sw_trainname.txt, so the
        # train comes from sloginfo through platform.sh (on every card).
        (self.unit / 'sw_trainname.txt').unlink()
        common = self.sd / 'scripts' / 'common'
        common.mkdir(parents=True)
        (common / 'platform.sh').write_bytes((SOURCE.parents[3] / 'core' / 'platform.sh').read_bytes())
        root = Path(self.tmp.name)
        stubs = root / 'stubs'
        stubs.mkdir()
        (stubs / 'sloginfo').write_text('#!/bin/sh\necho "x 5 10000 0 pid 86047: +++ Train BBT_EU_P0029_D1     "\n')
        (stubs / 'sloginfo').chmod(0o755)
        tools = root / 'tools'
        tools.mkdir()
        for d in ('/usr/bin', '/bin', '/usr/sbin', '/sbin'):
            if os.path.isdir(d):
                for name in os.listdir(d):
                    if name not in ('sed', 'awk', 'gawk', 'mawk', 'nawk') and not os.path.lexists(tools / name):
                        os.symlink(os.path.join(d, name), tools / name)
        out, backup = self.run_it(path=f'{stubs}:{tools}')
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertIn('train: BBT_EU_P0029_D1\n', log)
        self.assertTrue(log.endswith('RESULT: OK\n'), log)
        checksums = (backup / 'checksums.txt').read_text().splitlines()
        self.assertTrue(checksums, 'no checksums written')
        self.assertTrue(all(line.split(' ', 1)[0] in ('lsd.sh', 'engdefs', 'HBpersistence')
                            for line in checksums), checksums)
        self.assertIn('[premod-backup] train: BBT_EU_P0029_D1\n', out.stdout)
        self.assertIn('[premod-backup] RESULT: OK\n', out.stdout)
        self.assertNotIn('not found', out.stdout + out.stderr + log)

    def test_links_are_listed_not_copied(self):
        out, backup = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        persist_copy = backup / 'HBpersistence'
        self.assertFalse((persist_copy / 'engdefs').exists())
        self.assertFalse((persist_copy / 'Splashscreen.png').exists())
        links = (backup / 'links.txt').read_text()
        self.assertIn(f'-> {self.unit}/engdefs', links)
        self.assertIn('Splashscreen.png ->', links)
        self.assertTrue(all(line.startswith('HBpersistence ') for line in links.splitlines()), links)

    def test_boardbook_is_skipped(self):
        out, backup = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertFalse((backup / 'HBpersistence' / 'boardbook').exists())
        self.assertIn('skipped: HBpersistence/boardbook\n', (backup / 'backup.log').read_text())

    def test_absent_source_is_reported_not_failed(self):
        (self.unit / 'engdefs' / 'Main.esd').unlink()
        (self.unit / 'engdefs').rmdir()
        out, backup = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn(f'absent: {self.unit}/engdefs\n', (backup / 'backup.log').read_text())

    def test_a_copy_that_differs_fails_the_run(self):
        corrupting_cp = self.bin / 'cp'
        corrupting_cp.write_text('#!/bin/sh\n/bin/cp "$@" && for last; do :; done; '
                                 '[ -f "$last" ] && echo tampered >> "$last"; exit 0\n')
        corrupting_cp.chmod(0o755)
        out, backup = self.run_it(extra_path=self.bin)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertIn('FAILED: ', log)
        self.assertIn('RESULT: FAILED (3)\n', log)


if __name__ == '__main__':
    unittest.main()
