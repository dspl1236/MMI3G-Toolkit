"""quick-health: the short read-only report. Host-only: the QNX tools and the
unit's files are stand-ins, and no network is touched.

Set MMI_TEST_SHELL to a Korn/POSIX shell to exercise a specific
interpreter (defaults to /bin/sh)."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'modules' / 'quick-health' / 'scripts' / 'quick_health.sh'
PLATFORM_SH = SOURCE.parents[3] / 'core' / 'platform.sh'


def host_tools_without(folder, *names):
    """folder/<tool> links to the host's tools, leaving out the named ones."""
    folder.mkdir()
    for d in ('/usr/bin', '/bin', '/usr/sbin', '/sbin'):
        if os.path.isdir(d):
            for name in os.listdir(d):
                if name not in names and not os.path.lexists(folder / name):
                    os.symlink(os.path.join(d, name), folder / name)
    return folder

DF = '''/dev/sdcard10t12        15549952      7584  15542368       1%  /mnt/sdcard10t12
/dev/hd0t187.2            176664     13821    162843       8%  /mnt/persistence
/dev/hd0t77             28836624  23638711   5197913      82%  /mnt/nav/
/dev/fs0p3                 29440      3645     25794      13%  /mnt/efs-persist
/mnt/gracenode/boar       562504    562504         0     100%  /mnt/efs-persist
/dev/fs0p2                 37632     35919      1712      96%  /mnt/efs-system
'''
ROUTES = '''Routing tables

Internet:
Destination        Gateway            Flags    Refs      Use    Mtu  Interface
default            10.1.2.1           UG          0        0      -  en6
10.0.0/24          link#3             UC          0        0      -  mam0
'''
IFCONFIG = '''lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 33192
\tinet 127.0.0.1 netmask 0xff000000
en6: flags=80000843<UP,BROADCAST,RUNNING,SIMPLEX,SHIM> mtu 1500
\taddress: 02:00:00:00:00:01
\tinet 10.1.2.50 netmask 0xffffff00 broadcast 10.1.2.255
'''


class QuickHealthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        r = self.root = Path(self.tmp.name)
        self.sd = r / 'sd'
        self.sd.mkdir()
        (self.sd / 'toolkit-card.txt').write_text(
            'MMI3G-Toolkit card\nbuilt: 2026-11-28 20:00 UTC\nbuilder: web\nmodules: quick-health\n')
        self.bin = r / 'bin'
        self.bin.mkdir()
        self.unit = r / 'unit'
        for d in ('shmem', 'etc', 'HBpersistence', 'persistence/wifi-sta', 'efs-persist/wifi-sta/gem'):
            (self.unit / d).mkdir(parents=True)
        (self.unit / 'shmem' / 'sw_trainname.txt').write_text('HN+R_US_AU_K0942_3\n')
        (self.unit / 'etc' / 'pci-3g_9411.cfg').write_text('')
        (self.unit / 'HBpersistence' / 'DBGModeActive').write_text('')
        self.calls = r / 'calls'
        self.tool('df', '#!/bin/sh\ncat <<"EOF"\n' + DF + 'EOF\n')
        self.tool('netstat', '#!/bin/sh\ncat <<"EOF"\n' + ROUTES + 'EOF\n')
        self.tool('ifconfig', '#!/bin/sh\nprintf "%s" "$IFCONFIG_OUT"\n')
        self.tool('uname', '#!/bin/sh\necho 6.3.2\n')
        # ping: the gateway and 1.1.1.1 answer, the name lookup does not.
        self.tool('ping', '#!/bin/sh\necho "ping $*" >> "$CALLS"\ncase "$*" in *kh.google.com*) exit 2;; esac\nexit 0\n')
        text = SOURCE.read_text()
        for original, replacement in (
                ('/dev/shmem/sw_trainname.txt', f'{self.unit}/shmem/sw_trainname.txt'),
                ('/etc/pci-3g_*.cfg', f'{self.unit}/etc/pci-3g_*.cfg'),
                ('/HBpersistence/DBGModeActive', f'{self.unit}/HBpersistence/DBGModeActive'),
                ('STA=/mnt/persistence/wifi-sta/sta-mode.sh', f'STA={self.unit}/persistence/wifi-sta/sta-mode.sh'),
                ('/mnt/efs-persist/wifi-sta/gem/client-at-start-up', f'{self.unit}/efs-persist/wifi-sta/gem/client-at-start-up'),
                ('/bin/ksh "${STA}"', os.environ.get('MMI_TEST_SHELL', '/bin/sh') + ' "${STA}"')):
            self.assertIn(original, text)
            text = text.replace(original, replacement)
        self.script = r / 'quick_health.sh'
        self.script.write_text(text)

    def tool(self, name, body):
        p = self.bin / name
        p.write_text(body)
        p.chmod(0o755)

    def wifi(self, status='OK', boot=True):
        (self.unit / 'persistence' / 'wifi-sta' / 'sta-mode.sh').write_text(
            'echo "sta: status %s"\necho "sta: lease: 10.1.2.50/24"\n'
            'echo "sta:   engine=running reason=- rx=32x4096"\n' % status)
        if boot:
            (self.unit / 'efs-persist' / 'wifi-sta' / 'gem' / 'client-at-start-up').write_text('')

    def run_it(self, **env):
        e = {'PATH': f'{self.bin}:/usr/bin:/bin', 'CALLS': str(self.calls), 'IFCONFIG_OUT': IFCONFIG,
             'MMI_CMD_BUDGET': '2', **env}
        start = time.time()
        out = subprocess.run([os.environ.get('MMI_TEST_SHELL', '/bin/sh'), str(self.script), str(self.sd)],
                             capture_output=True, text=True, timeout=60, env=e)
        self.elapsed = time.time() - start
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        reports = list((self.sd / 'var' / 'health').glob('health-*.txt'))
        self.assertEqual(len(reports), 1, reports)
        return out, reports[0].read_text()

    def test_a_healthy_unit_reports_every_line(self):
        self.wifi()
        out, report = self.run_it()
        self.assertEqual(report.splitlines()[0], '# MMI3G-Toolkit quick health')
        for line in ('card built: 2026-11-28 20:00 UTC', 'train: HN+R_US_AU_K0942_3', 'variant: 9411',
                     'qnx: 6.3.2', 'gem: marker present',
                     'hdd (/mnt/persistence): 162843 KB free, 8% used',
                     'efs-system: 1712 KB free, 96% used',
                     'efs-persist: 25794 KB free, 13% used',
                     'navigation (/mnt/nav): 5197913 KB free, 82% used',
                     'default route: 10.1.2.1 via en6',
                     'gateway ping: ok', 'internet ping (1.1.1.1): ok',
                     'name lookup (kh.google.com): no answer',
                     'wifi client: installed, joins at start-up',
                     'wifi client status: OK', 'wifi client lease: 10.1.2.50/24',
                     'wifi client engine: running',
                     'interface en6: UP,BROADCAST,RUNNING,SIMPLEX,SHIM', '  address 10.1.2.50',
                     'RESULT: done'):
            self.assertIn(line + '\n', report, report)
        # The same summary goes to the card's log.
        self.assertIn('[quick-health] gem: marker present', out.stdout)
        self.assertIn('[quick-health] report: ', out.stdout)
        # Read only: the report is the only file it wrote.
        written = sorted(p.relative_to(self.sd).as_posix() for p in self.sd.rglob('*') if p.is_file())
        self.assertEqual(written[0], 'toolkit-card.txt')
        self.assertEqual(len(written), 2)
        self.assertNotIn('02:00:00:00:00:01', report)   # the MAC is not copied

    def test_no_route_and_no_wifi_client(self):
        self.tool('netstat', '#!/bin/sh\necho "Routing tables"\n')
        (self.unit / 'HBpersistence' / 'DBGModeActive').unlink()
        out, report = self.run_it()
        for line in ('gem: marker absent', 'default route: none', 'gateway ping: no default route',
                     'internet ping (1.1.1.1): no default route', 'wifi client: not installed', 'RESULT: done'):
            self.assertIn(line + '\n', report, report)
        self.assertFalse(self.calls.exists())   # nothing to ping without a route

    def test_a_3g_basic_without_sed(self):
        # A 3G Basic 9302 (issue #59): no sed, no sw_trainname.txt (platform.sh,
        # on every card, finds the train in sloginfo), and pci-3g_9302.cfg.
        (self.unit / 'shmem' / 'sw_trainname.txt').unlink()
        (self.unit / 'etc' / 'pci-3g_9411.cfg').unlink()
        (self.unit / 'etc' / 'pci-3g_9302.cfg').write_text('')
        common = self.sd / 'scripts' / 'common'
        common.mkdir(parents=True)
        (common / 'platform.sh').write_bytes(PLATFORM_SH.read_bytes())
        self.tool('sloginfo', '#!/bin/sh\necho "x 5 10000 0 pid 86047: +++ Train BBT_EU_P0029_D1     "\n')
        self.wifi()
        tools = host_tools_without(self.root / 'tools', 'sed', 'awk', 'gawk', 'mawk', 'nawk')
        out, report = self.run_it(PATH=f'{self.bin}:{tools}')
        for line in ('card built: 2026-11-28 20:00 UTC', 'train: BBT_EU_P0029_D1', 'variant: 9302',
                     'hdd (/mnt/persistence): 162843 KB free, 8% used',
                     'efs-persist: 25794 KB free, 13% used',
                     'navigation (/mnt/nav): 5197913 KB free, 82% used',
                     'default route: 10.1.2.1 via en6', 'gateway ping: ok',
                     'wifi client status: OK', 'wifi client lease: 10.1.2.50/24',
                     'wifi client engine: running',
                     'interface lo0: UP,LOOPBACK,RUNNING,MULTICAST', '  address 127.0.0.1',
                     'interface en6: UP,BROADCAST,RUNNING,SIMPLEX,SHIM', '  address 10.1.2.50',
                     'RESULT: done'):
            self.assertIn(line + '\n', report, report)
        for text in (report, out.stdout, out.stderr):
            self.assertNotRegex(text, r'not found')
        self.assertIn('[quick-health] variant: 9302\n', out.stdout)
        self.assertNotIn('02:00:00:00:00:01', report)

    def test_a_hanging_ping_is_stopped(self):
        self.tool('ping', '#!/bin/sh\nexec sleep 30\n')
        self.wifi(status='PARTIAL: no lease;', boot=False)
        out, report = self.run_it(MMI_CMD_BUDGET='1')
        self.assertIn('gateway ping: no answer\n', report)
        self.assertIn('wifi client: installed, car access point at start-up\n', report)
        self.assertIn('wifi client status: PARTIAL: no lease;\n', report)
        self.assertIn('RESULT: done\n', report)
        self.assertLess(self.elapsed, 25)


if __name__ == '__main__':
    unittest.main()
