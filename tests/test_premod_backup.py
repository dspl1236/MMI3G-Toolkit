"""premod-backup: copies lsd.sh, engdefs and /HBpersistence to the card.
Host-only: the unit's files are stand-ins.

Set MMI_TEST_SHELL to a Korn/POSIX shell to exercise a specific
interpreter (defaults to /bin/sh)."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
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

    def run_it(self, extra_path=None, path=None, budget='5', extra_env=None):
        prefix = f'{extra_path}:' if extra_path else ''
        env = {'PATH': path or f'{prefix}/usr/bin:/bin', 'MMI_COPY_BUDGET': budget}
        env.update(extra_env or {})
        out = subprocess.run([os.environ.get('MMI_TEST_SHELL', '/bin/sh'), str(self.script), str(self.sd)],
                             capture_output=True, text=True, timeout=60, env=env)
        backups = [p for p in (self.sd / 'var' / 'premod-backup').iterdir() if p.is_dir()]
        self.assertEqual(len(backups), 1, backups)
        return out, backups[0]

    def fake_cp(self, body):
        """A cp on PATH: the body runs first, with $last = the destination."""
        cp = self.bin / 'cp'
        cp.write_text('#!/bin/sh\nfor last; do :; done\n' + body + '\nexec /bin/cp "$@"\n')
        cp.chmod(0o755)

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

    def corrupting_cp(self, only=None, once=False):
        """A cp that copies, then appends to the copy: every file, or only
        files matching `only`; with `once`, only the first time."""
        mark = Path(self.tmp.name) / 'corrupted-once'
        when = f'case "$1" in {only}) ;; *) exit 0 ;; esac\n' if only else ''
        if once:
            when += f'[ -f "{mark}" ] && exit 0\ntouch "{mark}"\n'
        cp = self.bin / 'cp'
        cp.write_text('#!/bin/sh\nfor last; do :; done\n/bin/cp "$@" || exit $?\n'
                      + when + 'echo tampered >> "$last"\nexit 0\n')
        cp.chmod(0o755)

    def padded_cksum(self):
        """QNX's cksum pads the size column; this one does the same."""
        real = shutil.which('cksum')
        self.assertTrue(real, 'no cksum on this host')
        cksum = self.bin / 'cksum'
        cksum.write_text(f'#!/bin/sh\n{real} "$@" | while read -r s b rest; do\n'
                         '    printf \'%s %10s%s\\n\' "$s" "$b" "${rest:+ $rest}"\ndone\n')
        cksum.chmod(0o755)

    def test_a_copy_that_differs_fails_the_run(self):
        self.corrupting_cp()
        out, backup = self.run_it(extra_path=self.bin)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertIn('RESULT: FAILED (3)\n', log)
        # the reason names the first file that differs, with both checksums,
        # after one more try
        self.assertRegex(log, rf'FAILED: {self.unit}/lsd/lsd\.sh -> lsd\.sh \(copy differs: lsd\.sh '
                              r'\(source \d+ \d+, copy \d+ \d+\);')
        self.assertIn('(copy differs: engdefs/Main.esd (source ', log)
        self.assertIn('(copy differs: HBpersistence/DBGModeActive (source ', log)
        self.assertIn('  retry: lsd.sh (the copy differs from the source)\n', log)
        self.assertFalse(list(backup.glob('.*')), 'no working lists left on the card')

    def test_a_bad_copy_is_copied_once_more(self):
        self.corrupting_cp(only='*a.fsc', once=True)
        out, backup = self.run_it(extra_path=self.bin)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertIn('  retry: HBpersistence/FSC/a.fsc (the copy differs from the source)\n', log)
        self.assertTrue(log.endswith('RESULT: OK\n'), log)
        self.assertEqual((backup / 'HBpersistence' / 'FSC' / 'a.fsc').read_bytes(), b'\x00\x01')

    def test_a_file_changed_while_copied_is_copied_again(self):
        # Issue #59: DataPST.db, a live database, changed during the backup.
        db = self.unit / 'efs-persist' / 'DataPST.db'
        db.write_bytes(b'SQLite format 3\x00' + b'\x01' * 64)
        mark = Path(self.tmp.name) / 'changed-once'
        self.fake_cp(f'case "$1" in *DataPST.db) [ -f "{mark}" ] || '
                     f'{{ echo change >> "$1"; touch "{mark}"; }} ;; esac')
        out, backup = self.run_it(extra_path=self.bin)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertEqual(log.count('  retry: HBpersistence/DataPST.db (changed while copying)\n'), 1, log)
        self.assertTrue(log.endswith('RESULT: OK\n'), log)
        self.assertEqual((backup / 'HBpersistence' / 'DataPST.db').read_bytes(), db.read_bytes())
        self.assertIn(' ./DataPST.db\n', (backup / 'checksums.txt').read_text())

    def test_a_file_that_changes_on_every_copy_has_its_own_reason(self):
        db = self.unit / 'efs-persist' / 'DataPST.db'
        db.write_bytes(b'SQLite format 3\x00')
        self.fake_cp('case "$1" in *DataPST.db) echo change >> "$1" ;; esac')
        out, backup = self.run_it(extra_path=self.bin)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertEqual(log.count('  retry: HBpersistence/DataPST.db (changed while copying)\n'), 2, log)
        self.assertIn(f'FAILED: {self.unit}/HBpersistence -> HBpersistence '
                      '(source kept changing: HBpersistence/DataPST.db (3 tries);', log)
        self.assertNotIn('copy differs', log)
        self.assertTrue(log.endswith('RESULT: FAILED (1)\n'), log)
        # the walk went on, and the files that were verified are listed
        checksums = (backup / 'checksums.txt').read_text()
        self.assertIn(' ./FSC/a.fsc\n', checksums)
        self.assertNotIn('DataPST.db', checksums)

    def test_padded_cksum_output_stays_out_of_the_lists(self):
        self.padded_cksum()
        out, backup = self.run_it(extra_path=self.bin)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertRegex(log, rf'ok: {self.unit}/HBpersistence -> HBpersistence \(3 files, 3 bytes, \d+ s\)\n')
        checksums = (backup / 'checksums.txt').read_text()
        self.assertIn(' ./FSC/a.fsc\n', checksums)
        self.assertNotIn('  ', checksums)

    def test_padded_cksum_output_stays_out_of_a_reason(self):
        self.padded_cksum()
        self.corrupting_cp(only='*a.fsc')
        out, backup = self.run_it(extra_path=self.bin)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertRegex(log, r'\(copy differs: HBpersistence/FSC/a\.fsc \(source \d+ 2, copy \d+ \d+\);')

    def test_files_removed_or_added_during_the_walk(self):
        # A file the unit removes after the walk listed it is noted, not a
        # failure; one it adds to a folder already listed is left out.
        persist = self.unit / 'efs-persist'
        (persist / 'zz_gone.log').write_text('soon gone\n')
        self.fake_cp(f'case "$1" in *DBGModeActive) rm -f "{persist}/zz_gone.log"; '
                     f'echo new > "{persist}/new_after.txt" ;; esac')
        out, backup = self.run_it(extra_path=self.bin)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertIn('  gone: HBpersistence/zz_gone.log (removed while backing up)\n', log)
        self.assertFalse((backup / 'HBpersistence' / 'zz_gone.log').exists())
        self.assertFalse((backup / 'HBpersistence' / 'new_after.txt').exists())
        self.assertRegex(log, rf'ok: {self.unit}/HBpersistence -> HBpersistence \(3 files, 3 bytes, \d+ s\)\n')
        self.assertTrue(log.endswith('RESULT: OK\n'), log)

    def test_ok_lines_give_files_bytes_and_seconds(self):
        out, backup = self.run_it()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertIn('copy budget: 5 s per file, up to 3 copies of a file the unit changes\n', log)
        lsd = len((self.unit / 'lsd' / 'lsd.sh').read_bytes())
        self.assertRegex(log, rf'ok: {self.unit}/lsd/lsd\.sh -> lsd\.sh \(1 file, {lsd} bytes, \d+ s\)\n')
        # DBGModeActive (0 bytes), .hidden (1) and FSC/a.fsc (2); links and boardbook left out
        self.assertRegex(log, rf'ok: {self.unit}/HBpersistence -> HBpersistence \(3 files, 3 bytes, \d+ s\)\n')

    def test_a_stuck_copy_times_out_and_leaves_no_writer(self):
        # Issue #59: a 3G Basic's slow card ran past the budget, and the copy
        # went on writing after the module had reported FAILED. Here one file
        # never finishes: its cp writes on until it is stopped.
        slow = self.unit / 'efs-persist' / 'syslog' / 'slow.log'
        slow.parent.mkdir()
        slow.write_text('log\n')
        pidfile = Path(self.tmp.name) / 'writer.pid'
        self.fake_cp('case "$1" in *slow.log) echo $$ > "$WRITER_PID"; '
                     'while :; do echo x >> "$last"; sleep 0.2; done ;; esac')
        start = time.time()
        out, backup = self.run_it(extra_path=self.bin, budget='2', extra_env={'WRITER_PID': str(pidfile)})
        self.assertLess(time.time() - start, 20)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertIn('  timeout: HBpersistence/syslog/slow.log did not copy within 2 s\n', log)
        self.assertIn(f'FAILED: {self.unit}/HBpersistence -> HBpersistence '
                      '(timeout: HBpersistence/syslog/slow.log did not copy within 2 s;', log)
        self.assertIn(f'ok: {self.unit}/lsd/lsd.sh -> lsd.sh', log)
        self.assertIn(f'ok: {self.unit}/engdefs -> engdefs', log)
        self.assertTrue(log.endswith('RESULT: FAILED (1)\n'), log)
        # the writer is gone, and its file stops growing
        writer = int(pidfile.read_text())
        with self.assertRaises(ProcessLookupError):
            os.kill(writer, 0)
        copy = backup / 'HBpersistence' / 'syslog' / 'slow.log'
        size = copy.stat().st_size
        time.sleep(1)
        self.assertEqual(copy.stat().st_size, size, 'something still writes to the card')

    def test_a_copy_error_is_named_and_the_rest_still_copied(self):
        self.fake_cp('case "$1" in *a.fsc) echo "cp: cannot read" >&2; exit 1 ;; esac')
        out, backup = self.run_it(extra_path=self.bin)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        log = (backup / 'backup.log').read_text()
        self.assertIn('  copy error: HBpersistence/FSC/a.fsc (cp exit 1)\n', log)
        self.assertIn('(copy error: HBpersistence/FSC/a.fsc (cp exit 1);', log)
        self.assertTrue(log.endswith('RESULT: FAILED (1)\n'), log)
        # the walk went on after the error
        self.assertTrue((backup / 'HBpersistence' / '.hidden').is_file())
        self.assertTrue((backup / 'HBpersistence' / 'DBGModeActive').is_file())


if __name__ == '__main__':
    unittest.main()
