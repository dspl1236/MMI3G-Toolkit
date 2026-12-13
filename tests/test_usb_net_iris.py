"""usb-net: the mode can be chosen (usb-net/options on the card, written by the web
builder and by build_sd.py --usb-net-mode), and the iris mode maps to Iris's fixed
car side: 10.42.0.2/24, gateway 10.42.0.1, DNS 1.1.1.1 (Iris has no DNS server of
its own).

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
    def mode(self, usbroot, *args):
        """Run usb_net_run.sh's argument and mode handling and print MODE."""
        text = RUN.read_text(encoding='utf-8')
        head = text[text.index('USBROOT="$1"'):text.index('DRVPATH=""')]
        out = subprocess.run([SH, '-c', head + '\necho "$MODE"\n', 'usb_net_run.sh', usbroot, *args],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip()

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

    def test_an_unknown_mode_falls_back_to_dhcp(self):
        self.assertEqual(self.mode(self.card('mode=bogus\n')), 'dhcp')
        self.assertEqual(self.mode(self.card(), 'boot-iris'), 'dhcp')


class IrisProfileTests(unittest.TestCase):
    def test_iris_branch_sets_the_fixed_car_side(self):
        text = RUN.read_text(encoding='utf-8')
        branch = text[text.index('elif [ "$MODE" = "iris" ]'):text.index('dhcp.client -i')]
        self.assertIn('ifconfig "$IFACE" 10.42.0.2 netmask 255.255.255.0 up', branch)
        self.assertIn('route add default 10.42.0.1', branch)
        self.assertIn('nameserver 1.1.1.1', branch)
        self.assertNotIn('nameserver 10.42.0.1', branch)
        self.assertIn('ln -sP /dev/shmem/mmi_resolv.conf /etc/resolv.conf', branch)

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
        with self.assertRaises(ValueError):
            build_sd.write_usb_net_options(d, 'boot-iris')

    def test_readme_names_the_mode_and_keeps_not_tested(self):
        readme = (MOD / 'README.md').read_text(encoding='utf-8')
        self.assertIn('**iris**', readme)
        self.assertIn('not tested in\nan MMI 3G+ yet', readme)


@unittest.skipIf(NODE is None, 'node is not installed')
class WebOptionsTests(unittest.TestCase):
    def run_js(self, body):
        extract = _extract_function()
        src = WEB.read_text(encoding='utf-8')
        js = web_modes_js() + '\n' + extract(src, 'renderUsbNetOptions')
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

    def test_web_bundle_and_panel_are_wired(self):
        src = WEB.read_text(encoding='utf-8')
        self.assertIn('"usb-net"]);', src[src.index('const ITEMS_WITH_SETTINGS'):][:120])
        self.assertIn('path: "usb-net/options"', src)
        self.assertIn('wifiFiles, usbNetMode);', src)
        self.assertIn('h(UsbNetOptions,', src)
        self.assertIn('--usb-net-mode', src)


if __name__ == '__main__':
    unittest.main()
