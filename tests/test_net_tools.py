"""nettest and fetch (PCM-Forge tools/sh4-toolchain) on the MMI cards: the
binaries are SH4 QNX programs, usb-net copies them to RAM and runs the
internet check, and wifi-sta installs them (pinned) and logs the check at
start-up, with the previous sta-boot.sh kept as an upgradable "older" file."""
from pathlib import Path
import json
import unittest


ROOT = Path(__file__).resolve().parents[1]
USBNET = ROOT / 'modules' / 'usb-net'
PAYLOAD = ROOT / 'modules' / 'wifi-sta' / 'payload'


def is_qnx_sh4(path):
    data = path.read_bytes()
    return (data[:4] == b'\x7fELF' and data[4] == 1 and data[5] == 1      # 32-bit LE
            and int.from_bytes(data[18:20], 'little') == 42                # EM_SH
            and b'/usr/lib/ldqnx.so.2' in data and b'libsocket.so.2' in data)


class Binaries(unittest.TestCase):
    def test_both_modules_carry_the_same_sh4_tools(self):
        for t in ('nettest', 'fetch'):
            with self.subTest(tool=t):
                a, b = USBNET / 'bin' / t, PAYLOAD / t
                self.assertTrue(is_qnx_sh4(a))
                self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_they_are_marked_binary_for_git(self):
        attrs = (ROOT / '.gitattributes').read_text()
        for p in ('modules/wifi-sta/payload/nettest', 'modules/wifi-sta/payload/fetch',
                  'modules/usb-net/bin/nettest', 'modules/usb-net/bin/fetch'):
            self.assertIn(p + ' binary\n', attrs)


class UsbNet(unittest.TestCase):
    def test_the_card_copies_them_and_checks_the_internet(self):
        text = (USBNET / 'scripts' / 'usb_net_run.sh').read_text()
        self.assertIn('for t in nettest fetch; do', text)
        self.assertIn('"${TMPD}/nettest" www.google.com 80 < /dev/null', text)
        meta = json.loads((USBNET / 'module.json').read_text(encoding='utf-8'))
        self.assertIn({'source': 'bin', 'target': 'bin'}, meta['payload_dirs'])


class WifiSta(unittest.TestCase):
    def test_install_pins_them_and_upgrades_the_old_start_up_script(self):
        text = (PAYLOAD / 'sta-install.sh').read_text()
        files = text[text.index("files='") + 7:]
        files = files[:files.index("'")]
        names = [line.split()[0] for line in files.splitlines()]
        self.assertIn('nettest', names)
        self.assertIn('fetch', names)
        older = text[text.index("older='") + 7:]
        older = older[:older.index("'")]
        # the sta-boot.sh installed before the tools: an install upgrades it
        self.assertIn('sta-boot.sh 4201762923 4507', older.splitlines())

    def test_start_up_logs_the_internet_check_after_a_good_start(self):
        text = (PAYLOAD / 'sta-boot.sh').read_text()
        tail = text[text.index('log "sta-mode.sh start exit $rc'):]
        self.assertIn('if [ "$rc" = 0 ] && [ -x "$home/nettest" ]; then', tail)
        self.assertIn('"$home/nettest" www.google.com 80', tail)
        self.assertIn('internet check exit $nt', tail)


if __name__ == '__main__':
    unittest.main()
