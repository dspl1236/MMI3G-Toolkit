"""Scripts started from GEM buttons save to the Toolkit card (issue #59): the
slot holding toolkit-card.txt. A 3G Basic can carry its navigation on the
other SD card, so there a script without the Toolkit card writes nothing.
Host-only: the card slots are folders, and mount is a stand-in.

Set MMI_TEST_SHELL to a Korn/POSIX shell to exercise a specific
interpreter (defaults to /bin/sh)."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
PLATFORM_SH = REPO / 'core' / 'platform.sh'
CODING_DUMP = REPO / 'modules' / 'long-coding' / 'scripts' / 'coding_dump.sh'
SYSLOG = REPO / 'modules' / 'gauges-dashboard' / 'scripts' / 'syslog.sh'
SLOTS_FS = '/fs/sda1 /fs/sda0 /fs/sd1 /fs/sd0'
SLOTS_MNT = '/mnt/sdcard10t12 /mnt/sdcard20t12 /mnt/sdcard10t11 /mnt/sdcard20t11'
BASIC_CHECK = '[ -f /etc/pci-3g_9302.cfg ]'


class ReportCardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        # Slot 1 holds another card (on a 3G Basic, perhaps the navigation
        # card), slot 2 the Toolkit card; slot 0 is empty.
        self.empty = self.root / 'slot0'
        self.other = self.root / 'slot1'
        self.toolkit = self.root / 'slot2'
        self.other.mkdir()
        self.toolkit.mkdir()
        (self.toolkit / 'toolkit-card.txt').write_text('MMI3G-Toolkit card\n')
        self.slots = f'{self.empty} {self.other} {self.toolkit}'
        self.efs = self.root / 'efs'
        (self.efs / 'scripts' / 'common').mkdir(parents=True)
        self.platform(basic=False)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        for name in ('mount', 'sloginfo'):
            (self.bin / name).write_text('#!/bin/sh\necho "%s stand-in"\n' % name)
            (self.bin / name).chmod(0o755)

    def platform(self, basic):
        """platform.sh as installed on the unit; basic makes it a 3G Basic 9302."""
        text = PLATFORM_SH.read_text()
        self.assertIn(BASIC_CHECK, text)
        if basic:
            marker = self.root / 'pci-3g_9302.cfg'
            marker.write_text('')
            text = text.replace(BASIC_CHECK, f'[ -f {marker} ]')
        (self.efs / 'scripts' / 'common' / 'platform.sh').write_text(text)

    def run_script(self, source, slots):
        text = source.read_text()
        self.assertIn(slots, text)
        script = self.root / source.name
        script.write_text(text.replace(slots, self.slots))
        env = {'PATH': f'{self.bin}:/usr/bin:/bin', 'SDPATH': str(self.efs)}
        return subprocess.run([os.environ.get('MMI_TEST_SHELL', '/bin/sh'), str(script)],
                              capture_output=True, text=True, timeout=60, env=env)

    def saved(self, card):
        return sorted(p.relative_to(card).as_posix() for p in card.rglob('*')
                      if p.is_file() and p.name != 'toolkit-card.txt')

    def test_the_coding_report_goes_to_the_toolkit_card(self):
        out = self.run_script(CODING_DUMP, SLOTS_FS)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        saved = self.saved(self.toolkit)
        self.assertEqual(len(saved), 1, saved)
        self.assertTrue(saved[0].startswith('var/coding/coding-context-'), saved)
        self.assertEqual(self.saved(self.other), [])

    def test_a_gauges_log_goes_to_the_toolkit_card(self):
        out = self.run_script(SYSLOG, SLOTS_MNT)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn('Syslog saved', out.stdout)
        self.assertTrue(any(p.startswith('var/logs/syslog-') for p in self.saved(self.toolkit)))
        self.assertEqual(self.saved(self.other), [])

    def test_without_a_toolkit_card_other_units_use_the_first_card(self):
        (self.toolkit / 'toolkit-card.txt').unlink()
        out = self.run_script(SYSLOG, SLOTS_MNT)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue(any(p.startswith('var/logs/syslog-') for p in self.saved(self.other)))

    def test_a_3g_basic_without_the_toolkit_card_writes_nothing(self):
        (self.toolkit / 'toolkit-card.txt').unlink()
        self.platform(basic=True)
        for source, slots in ((CODING_DUMP, SLOTS_FS), (SYSLOG, SLOTS_MNT)):
            with self.subTest(script=source.name):
                out = self.run_script(source, slots)
                self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
                self.assertIn('No Toolkit card found: insert the card you built and try again', out.stdout)
                self.assertEqual(self.saved(self.other), [])
                self.assertEqual(self.saved(self.toolkit), [])

    def test_a_3g_basic_with_the_toolkit_card_saves_there(self):
        self.platform(basic=True)
        out = self.run_script(SYSLOG, SLOTS_MNT)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue(any(p.startswith('var/logs/syslog-') for p in self.saved(self.toolkit)))
        self.assertEqual(self.saved(self.other), [])


if __name__ == '__main__':
    unittest.main()
