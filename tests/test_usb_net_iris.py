"""usb-net: the mode can be chosen (usb-net/options on the card, written by the web
builder and by build_sd.py --usb-net-mode), static takes your own address, netmask
and gateway, and the iris mode maps to Iris's fixed car side: 10.42.0.2/24, gateway
10.42.0.1, DNS 1.1.1.1 (Iris has no DNS server of its own).

The mode handling at the top of usb_net_run.sh is run in a POSIX shell, and the
web helpers under node; each test is skipped where its runtime is missing."""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / 'modules' / 'usb-net'
RUN = MOD / 'scripts' / 'usb_net_run.sh'
WEB = ROOT / 'docs' / 'app' / 'index.html'
SH = shutil.which('sh') or shutil.which('bash')
NODE = shutil.which('node')

sys.path.insert(0, str(ROOT / 'builder'))
import build_sd  # noqa: E402


def _extract_function():
    spec = importlib.util.spec_from_file_location(
        'mmi3g_usbnet_parity_helpers', Path(__file__).resolve().parent / 'test_web_run_sh_parity.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.extract_function


def module_modes():
    meta = json.loads((MOD / 'module.json').read_text(encoding='utf-8'))
    return [v['value'] for v in meta['options']['mode']['values']]


def web_modes_js():
    src = WEB.read_text(encoding='utf-8')
    m = re.search(r'const USB_NET_MODES = \[.*?\n\];', src, re.S)
    assert m, 'USB_NET_MODES not found in the web builder'
    return m.group(0)


@unittest.skipIf(SH is None, 'no POSIX shell')
class ScriptModeTests(unittest.TestCase):
    def parse(self, usbroot, *args):
        """Run usb_net_run.sh's argument and option handling; return its settings."""
        text = RUN.read_text(encoding='utf-8')
        head = text[text.index('USBROOT="$1"'):text.index('DRVPATH=""')]
        tail = '\necho "$MODE|$STATIC_IP|$STATIC_MASK|$STATIC_GW|$DNS|$OPT_NOTE"\n'
        out = subprocess.run([SH, '-c', head + tail, 'usb_net_run.sh', usbroot, *args],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.rstrip('\n').split('|')

    def mode(self, usbroot, *args):
        return self.parse(usbroot, *args)[0]

    def card(self, options=None):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        if options is not None:
            (Path(d) / 'usb-net').mkdir()
            (Path(d) / 'usb-net' / 'options').write_text(options, encoding='utf-8', newline='\n')
        return d.replace('\\', '/')

    def test_no_argument_and_no_file_is_dhcp(self):
        self.assertEqual(self.mode(self.card()), 'dhcp')

    def test_the_card_file_picks_the_mode(self):
        for mode in ('static', 'lte', 'iris'):
            self.assertEqual(self.mode(self.card('# made by the web builder\nmode=%s\n' % mode)), mode)

    def test_an_argument_wins_over_the_file(self):
        self.assertEqual(self.mode(self.card('mode=iris\n'), 'static'), 'static')

    def test_static_takes_your_address_from_the_card(self):
        card = self.card('mode=static\nip=192.168.1.50\nmask=255.255.0.0\ngateway=192.168.1.1\n')
        self.assertEqual(self.parse(card), ['static', '192.168.1.50', '255.255.0.0', '192.168.1.1', '', ''])

    def test_static_without_fields_is_the_old_default(self):
        self.assertEqual(self.parse(self.card('mode=static\n')),
                         ['static', '172.16.42.1', '255.255.255.0', '', '', ''])

    def test_bad_values_fall_back_and_are_reported(self):
        got = self.parse(self.card('mode=static\nip=10.0.0.300\nmask=255.255.255\ngateway=10.0.0.1.1\n'))
        self.assertEqual(got[:5], ['static', '172.16.42.1', '255.255.255.0', '', ''])
        for word in ('ip', 'mask', 'gateway'):
            self.assertIn(word, got[5])

    def test_iris_ignores_the_static_fields(self):
        card = self.card('mode=iris\nip=192.168.1.50\ngateway=192.168.1.1\n')
        self.assertEqual(self.parse(card), ['iris', '10.42.0.2', '255.255.255.0', '10.42.0.1', '1.1.1.1', ''])

    def test_an_unknown_mode_falls_back_to_dhcp(self):
        self.assertEqual(self.mode(self.card('mode=bogus\n')), 'dhcp')
        self.assertEqual(self.mode(self.card(), 'boot-iris'), 'dhcp')


class IrisProfileTests(unittest.TestCase):
    def test_static_and_iris_set_the_address_route_and_dns(self):
        text = RUN.read_text(encoding='utf-8')
        branch = text[text.index('if [ "$MODE" = "static" ] || [ "$MODE" = "iris" ]'):text.index('dhcp.client -i')]
        self.assertIn('ifconfig "$IFACE" "$STATIC_IP" netmask "$STATIC_MASK" up', branch)
        self.assertIn('route add default "$STATIC_GW"', branch)
        self.assertIn('N="${DNS:-$STATIC_GW}"', branch)
        self.assertIn('ln -sP /dev/shmem/mmi_resolv.conf /etc/resolv.conf', branch)
        self.assertIn('no gateway: local network only', branch)

    def test_module_json_offers_iris(self):
        meta = json.loads((MOD / 'module.json').read_text(encoding='utf-8'))
        vals = {v['value']: v for v in meta['options']['mode']['values']}
        self.assertIn('10.42.0.2', vals['iris']['label'])
        self.assertIn('1.1.1.1', vals['iris']['label'])

    def test_builder_modes_match_the_module(self):
        self.assertEqual(list(build_sd.USB_NET_MODES), module_modes())

    def test_builder_writes_the_options_file(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        path = build_sd.write_usb_net_options(d, 'iris')
        self.assertEqual(Path(path).read_bytes(), b'# usb-net options (made by build_sd.py)\nmode=iris\n')
        path = build_sd.write_usb_net_options(d, 'static', '192.168.1.50', None, '192.168.1.1')
        self.assertEqual(Path(path).read_bytes(), b'# usb-net options (made by build_sd.py)\nmode=static\n'
                         b'ip=192.168.1.50\nmask=255.255.255.0\ngateway=192.168.1.1\n')
        with self.assertRaises(ValueError):
            build_sd.write_usb_net_options(d, 'boot-iris')
        with self.assertRaises(ValueError):
            build_sd.write_usb_net_options(d, 'static', '192.168.1.500')
        with self.assertRaises(ValueError):
            build_sd.write_usb_net_options(d, 'dhcp', '192.168.1.50')

    def test_module_json_has_the_static_fields(self):
        opts = json.loads((MOD / 'module.json').read_text(encoding='utf-8'))['options']
        for key in ('ip', 'mask', 'gateway'):
            self.assertEqual(opts[key]['show_when'], {'mode': ['static']})

    def test_readme_names_the_mode_and_keeps_not_tested(self):
        readme = (MOD / 'README.md').read_text(encoding='utf-8')
        self.assertIn('**iris**', readme)
        self.assertIn('not tested in\nan MMI 3G+ yet', readme)


@unittest.skipIf(NODE is None, 'node is not installed')
class WebOptionsTests(unittest.TestCase):
    def run_js(self, body):
        extract = _extract_function()
        src = WEB.read_text(encoding='utf-8')
        js = web_modes_js() + '\n' + '\n'.join(
            extract(src, n) for n in ('usbNetIpv4', 'usbNetFormState', 'renderUsbNetOptions'))
        script = textwrap.dedent(f'''
            const vm = require('node:vm');
            const sandbox = {{}};
            vm.createContext(sandbox);
            vm.runInContext({json.dumps(js)} + '\\nthis.USB_NET_MODES = USB_NET_MODES;', sandbox);
            const out = vm.runInContext('(() => {{ ' + {json.dumps(body)} + ' }})()', sandbox);
            process.stdout.write(JSON.stringify(out));
        ''')
        r = subprocess.run([NODE, '-'], input=script, text=True, encoding='utf-8',
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_web_modes_match_the_module(self):
        self.assertEqual(self.run_js('return USB_NET_MODES.map((m) => m.value);'), module_modes())

    def test_web_writes_the_same_mode_line(self):
        self.assertEqual(self.run_js('return renderUsbNetOptions("iris");'),
                         '# usb-net options (made by the web builder)\nmode=iris\n')
        self.assertEqual(self.run_js('try { renderUsbNetOptions("x"); return "no"; } catch (e) { return "threw"; }'),
                         'threw')

    def test_web_writes_the_static_fields(self):
        self.assertEqual(
            self.run_js('return renderUsbNetOptions({ mode: "static", ip: " 192.168.1.50", mask: "255.255.255.0", gw: "192.168.1.1 " });'),
            '# usb-net options (made by the web builder)\nmode=static\nip=192.168.1.50\nmask=255.255.255.0\ngateway=192.168.1.1\n')
        self.assertEqual(
            self.run_js('return renderUsbNetOptions({ mode: "static", ip: "10.0.0.2", mask: "255.0.0.0", gw: "" });'),
            '# usb-net options (made by the web builder)\nmode=static\nip=10.0.0.2\nmask=255.0.0.0\n')

    def test_web_flags_bad_static_fields(self):
        got = self.run_js('return usbNetFormState({ mode: "static", ip: "10.0.0.300", mask: "255.255.255.0", gw: "x" });')
        self.assertTrue(got['ip'] and got['gw'] and not got['mask'])
        self.assertEqual(len(got['issues']), 2)
        self.assertEqual(self.run_js('return usbNetFormState({ mode: "iris", ip: "bad" }).issues.length;'), 0)

    def test_web_bundle_and_panel_are_wired(self):
        src = WEB.read_text(encoding='utf-8')
        self.assertIn('"usb-net"]);', src[src.index('const ITEMS_WITH_SETTINGS'):][:120])
        self.assertIn('path: "usb-net/options"', src)
        self.assertIn('wifiFiles, usbNet);', src)
        self.assertIn('issues.push({ key: "usb-net"', src)
        self.assertIn('h(UsbNetOptions,', src)
        self.assertIn('--usb-net-mode', src)


if __name__ == '__main__':
    unittest.main()
