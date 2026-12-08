"""The web builder's Check card tab: its parsers, the summary of a card and
the share report (whose redaction must hide keys, passwords, the VIN, SIM
numbers and MAC addresses). The functions run in node, as the page runs
them. The card fixtures are synthetic, shaped like real cards' logs."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_extract_function():
    spec = importlib.util.spec_from_file_location(
        'mmi3g_web_check_card_helpers', Path(__file__).resolve().parent / 'test_web_run_sh_parity.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.extract_function


extract_function = _load_extract_function()
FUNCTIONS = ('parseCardStampText', 'parseInstallLog', 'parseSysinfoReport', 'parseHealthReport',
             'redactForShare', 'checkCardSummary', 'checkCardShareText', 'checkCardWants')

STAMP = 'MMI3G-Toolkit card\nbuilt: 2026-11-27 18:49 UTC\nbuilder: web (manifest 2026-11-27, main)\nmodules: system-info wifi-sta\n'
HEADER = ('============================================\n MMI3G-Toolkit Installer\n'
          ' Thu Jan 01 00:58:07 UTC 1970\n Train: HN+R_US_AU_K0942_3\n'
          '============================================\n\n')
WIFI_OK = HEADER + (
    '[MODULE] Installing wifi-sta...\n'
    '[wifi-sta] last boot.log line: sta-mode.sh start exit 0 (0 OK, 2 refused or FAIL, 3 PARTIAL).\n'
    '[wifi-sta] RESULT: OK, installed.\n[OK] wifi-sta standalone script executed\n[OK] wifi-sta installed\n\n'
    '============================================\n Installation Complete\n Modules installed: 1\n')
UNFINISHED = HEADER + '[INFO] SD-only module set\n\n[MODULE] Installing system-info...\nsection 12\n\n'
FAILED = HEADER + (
    '[MODULE] Installing wifi-sta...\n[wifi-sta] FAILED: /lib/dll/devnp-mv8688uap.so is 1 2, not supported\n'
    '[wifi-sta] RESULT: FAILED. Steps before this one stay done\n[FAIL] wifi-sta reported a failure (exit 2)\n'
    '[FAIL] wifi-sta did not install\n\n Installation FAILED: see the [FAIL] lines above\n'
    '[FAIL] the card did not finish cleanly; see the lines above\n')
OLD_CARD = HEADER + '[MODULE] Installing gem-activator...\n[OK] gem-activator standalone script executed\n\n Installation Complete\n'
SYSINFO_STOPPED = ('#  MMI-Toolkit System Information Report\n=====\n  1. SYSTEM IDENTITY\n=====\n'
                   '--- Software Train ---\nHN+R_US_AU_K0942_3\n=====\n  12. CREDENTIAL SWEEP\n=====\n')
SYSINFO_DONE = SYSINFO_STOPPED + '=====\n  21. VARIANT, HDD AND SHARED MEMORY\n=====\n#  End of System Information Report\n'
HEALTH = ('# MMI3G-Toolkit quick health\nunit clock: x\ntrain: HN+R_US_AU_K0942_3\ngem: enabled\n'
          'gateway ping: ok\nwifi client status: OK\ninterface en6: UP,RUNNING\n  address 10.1.2.50\nRESULT: done\n')


class CheckCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = shutil.which('node')
        if cls.node is None:
            raise unittest.SkipTest('node is not installed')
        source = (REPO_ROOT / 'docs' / 'app' / 'index.html').read_text(encoding='utf-8')
        cls.js = '\n'.join(extract_function(source, name) for name in FUNCTIONS)

    def run_js(self, body):
        script = self.js + '\nconst __out = (function () {' + body + '})();\nprocess.stdout.write(JSON.stringify(__out));\n'
        r = subprocess.run([self.node, '-'], input=script, capture_output=True, text=True, encoding='utf-8', check=True)
        return json.loads(r.stdout)

    def summary(self, texts, paths=None, manifest='2026-11-28'):
        paths = sorted(set(list(texts) + (paths or [])))
        return self.run_js('return checkCardSummary(%s, %s, %s);' % (json.dumps(texts), json.dumps(paths), json.dumps(manifest)))

    def test_install_log_outcomes(self):
        runs = self.run_js('return [%s, %s, %s, %s].map(parseInstallLog);' % tuple(
            json.dumps(t) for t in (WIFI_OK, UNFINISHED, FAILED, OLD_CARD)))
        ok, unfinished, failed, old = runs
        self.assertEqual((ok['train'], ok['end'], ok['modules'][0]['outcome'], ok['modules'][0]['result']),
                         ('HN+R_US_AU_K0942_3', 'complete', 'ok', 'OK, installed.'))
        self.assertEqual(ok['modules'][0]['problems'], [])       # "refused or FAIL" is status text
        self.assertEqual((unfinished['end'], unfinished['modules'][0]['outcome']), ('unfinished', 'unfinished'))
        self.assertEqual(unfinished['modules'][0]['tail'], ['section 12'])
        self.assertEqual((failed['end'], failed['cardFailed'], failed['modules'][0]['outcome']), ('failed', True, 'failed'))
        self.assertTrue(any('not supported' in p for p in failed['modules'][0]['problems']))
        self.assertEqual(old['modules'][0]['outcome'], 'ran')    # an older card's verdict line

    def test_sysinfo_and_health_reports(self):
        stopped, done, health = self.run_js('return [parseSysinfoReport(%s), parseSysinfoReport(%s), parseHealthReport(%s)];'
                                            % (json.dumps(SYSINFO_STOPPED), json.dumps(SYSINFO_DONE), json.dumps(HEALTH)))
        self.assertEqual((stopped['complete'], stopped['last']['n'], stopped['train']), (False, 12, 'HN+R_US_AU_K0942_3'))
        self.assertEqual((done['complete'], done['last']['n']), (True, 21))
        self.assertTrue(health['ok'] and health['complete'])
        self.assertIn(['gem', 'enabled'], health['fields'])
        self.assertEqual(health['interfaces'], ['interface en6: UP,RUNNING', 'address 10.1.2.50'])

    def test_a_whole_card(self):
        s = self.summary({'toolkit-card.txt': STAMP, 'var/install-19700101-005807.log': WIFI_OK,
                          'var/install-19700101-000733.log': UNFINISHED,
                          'var/sysinfo/sysinfo-epoch-1.txt': SYSINFO_STOPPED,
                          'var/health/health-20261128-1.txt': HEALTH},
                         ['var/backup/shadow', 'var/backup/passwd', 'wifi-sta/hotspot.conf', 'run.sh'])
        self.assertEqual(s['stamp']['modules'], ['system-info', 'wifi-sta'])
        self.assertEqual(s['stampAge'], 'older')
        self.assertEqual([r['file'] for r in s['runs']],
                         ['var/install-19700101-005807.log', 'var/install-19700101-000733.log'])   # newest first
        self.assertEqual(len(s['sysinfo']), 1)
        self.assertEqual(len(s['health']), 1)
        self.assertEqual([x['path'] for x in s['sensitive']],
                         ['wifi-sta/hotspot.conf', 'var/backup/shadow', 'var/backup/passwd'])
        self.assertEqual(s['notes'], [])

    def test_a_folder_that_is_not_a_card_and_a_card_that_never_ran(self):
        self.assertIn('No toolkit card files', self.summary({}, ['photo.jpg'])['notes'][0])
        self.assertIn('has not run in a car yet', self.summary({'toolkit-card.txt': STAMP})['notes'][0])
        self.assertEqual(self.summary({'toolkit-card.txt': STAMP}, manifest='2026-11-27')['stampAge'], 'current')

    def test_only_the_needed_files_are_read(self):
        wants = self.run_js('return %s.map(checkCardWants);' % json.dumps([
            'toolkit-card.txt', 'var/install-1.log', 'var/sysinfo/sysinfo-1.txt', 'var/health/health-1.txt',
            'var/backup/shadow', 'var/backup/passwd', 'wifi-sta/hotspot.conf', 'var/sysinfo/epoch-1/syslog.txt']))
        self.assertEqual(wants, [True, True, True, True, False, False, False, False])

    def test_redaction_hides_every_kind_of_secret(self):
        secrets = ('psk=0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef\n'
                   'wpa_passphrase=hunter22\npassword: s3cret\nssid="HomeNet"\n'
                   'root:$1$abc$defghijklmnop:0:0\nVIN WAUZZZ4G1CN012345 here\n'
                   'mac 00:1c:d7:43:72:86 and 00-1C-D7-43-72-87\nICCID 89014103211118510720\nIMSI 310260123456789\n'
                   'key=4f2a\n')
        out = self.run_js('return redactForShare(%s);' % json.dumps(secrets))
        for leaked in ('0123456789abcdef', 'hunter22', 's3cret', 'HomeNet', '$1$abc', 'WAUZZZ4G1CN012345',
                       '00:1c:d7', '00-1C-D7', '89014103211118510720', '310260123456789', '4f2a'):
            self.assertNotIn(leaked, out, out)
        for kept in ('<VIN>', '<MAC>', '<SIM ID>', '<IMSI/IMEI>', 'root:<password line hidden>'):
            self.assertIn(kept, out, out)
        # Ordinary log text survives.
        plain = 'train: HN+R_US_AU_K0942_3\nkey_sets=2 connects=1\nwifi-sta: RESULT: OK, installed.\n'
        self.assertEqual(self.run_js('return redactForShare(%s);' % json.dumps(plain)), plain)

    def test_the_share_report_summarises_and_is_redacted(self):
        unfinished = HEADER + '[MODULE] Installing wifi-sta...\n[wifi-sta] joined ssid="HomeNet" psk=abc12345\n'
        text = self.run_js('return checkCardShareText(checkCardSummary(%s, [], "2026-11-28"));' % json.dumps({
            'toolkit-card.txt': STAMP, 'var/install-19700101-000001.log': unfinished,
            'var/sysinfo/sysinfo-epoch-1.txt': SYSINFO_STOPPED, 'var/health/health-1.txt': HEALTH}))
        self.assertIn('wifi-sta: unfinished', text)
        self.assertIn('stopped in section 12 of 22 (CREDENTIAL SWEEP)', text)
        self.assertIn('  gem: enabled', text)
        self.assertNotIn('HomeNet', text)
        self.assertNotIn('abc12345', text)


if __name__ == '__main__':
    unittest.main()
