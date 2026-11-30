"""per3-reader: the committed jar is what the unit's J9 can load, and the
request directories agree between the bundle and the scripts.

The unit's VM is IBM J9 2.3 with the Foundation 1.0 class library: the jar must
be class version 46.0 (build.sh), must hold the start hook
de.audi.tghu.dsitrace.TraceConfigurator, and must not hold any firmware-named
class (it sits first on -Xbootclasspath and would shadow the framework's)."""
from pathlib import Path
import json
import re
import unittest
import zipfile


REPO_ROOT = Path(__file__).resolve().parents[1]
MODULE = REPO_ROOT / 'modules' / 'per3-reader'
RESTORE = REPO_ROOT / 'modules' / 'per3-reader-restore'
JAR = MODULE / 'per3-reader.jar'


class Per3ReaderJar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(JAR) as z:
            cls.classes = {
                n: z.read(n) for n in z.namelist() if n.endswith('.class')
            }

    def test_jar_has_the_start_hook_and_the_reader(self):
        for name in ('de/audi/tghu/dsitrace/TraceConfigurator.class',
                     'de/dspl/per3reader/Per3Reader.class',
                     'de/dspl/per3reader/TriggerLoop.class'):
            self.assertIn(name, self.classes)
        self.assertNotIn('de/dspl/per3reader/Activator.class', self.classes)

    def test_every_class_is_version_46_0(self):
        for name, data in self.classes.items():
            with self.subTest(cls=name):
                self.assertEqual(data[:4], b'\xca\xfe\xba\xbe')
                minor = int.from_bytes(data[4:6], 'big')
                major = int.from_bytes(data[6:8], 'big')
                self.assertEqual((major, minor), (46, 0))

    def test_only_our_packages_are_packaged(self):
        for name in self.classes:
            with self.subTest(cls=name):
                ours = (name.startswith('de/dspl/per3reader/')
                        and name.count('/') == 3) or \
                    name.startswith('de/audi/tghu/dsitrace/TraceConfigurator')
                self.assertTrue(ours, f'{name}: stub, test or firmware-named class in the jar')

    def test_no_api_the_unit_lacks(self):
        # StringBuilder, Integer.valueOf(int) and Long.valueOf(long) are absent
        # from the unit's Foundation 1.0 class library.
        for name, data in self.classes.items():
            with self.subTest(cls=name):
                self.assertNotIn(b'java/lang/StringBuilder', data)
                self.assertNotIn(b'(I)Ljava/lang/Integer;', data)
                self.assertNotIn(b'(J)Ljava/lang/Long;', data)


class Per3ReaderScripts(unittest.TestCase):
    def java_dirs(self):
        src = (MODULE / 'src/de/dspl/per3reader/TriggerLoop.java').read_text(encoding='utf-8')
        block = re.search(r'String\[\] DIRS = \{(.*?)\};', src, re.S).group(1)
        return re.findall(r'"([^"]+)"', block)

    def test_read_script_looks_where_the_bundle_does(self):
        text = (MODULE / 'scripts/per3_read.sh').read_text(encoding='utf-8')
        loop = re.search(r'for _d in ([^;]+); do', text).group(1).split()
        self.assertEqual(loop, self.java_dirs())

    def test_installer_makes_the_request_directory_on_its_card(self):
        text = (MODULE / 'scripts/per3_install.sh').read_text(encoding='utf-8')
        self.assertIn('mkdir -p "${SDPATH}/per3req"', text)
        self.assertEqual(
            [d for d in self.java_dirs() if d.startswith('/mnt/sdcard')],
            ['/mnt/sdcard10t12/per3req', '/mnt/sdcard20t12/per3req'])

    def test_read_script_waits_in_whole_seconds(self):
        text = (MODULE / 'scripts/per3_read.sh').read_text(encoding='utf-8')
        code = '\n'.join(l for l in text.splitlines() if not l.strip().startswith('#'))
        self.assertNotRegex(code, r'\bsleep 0\b')
        self.assertIn('sleep 1', code)
        self.assertGreaterEqual(int(re.search(r'TIMEOUT_S=(\d+)', code).group(1)), 8)

    def test_install_and_restore_check_harmans_jar(self):
        harman = 'HARMAN_CKSUM="3265465785 598809"'
        self.assertIn(harman, (MODULE / 'scripts/per3_install.sh').read_text(encoding='utf-8'))
        self.assertIn(harman, (RESTORE / 'scripts/per3_restore.sh').read_text(encoding='utf-8'))

    def test_install_stops_on_an_unknown_tracer(self):
        # The hook was checked against K0942_3 only: on other firmware the
        # installer must stop unless the card opts in.
        text = (MODULE / 'scripts/per3_install.sh').read_text(encoding='utf-8')
        branch = text[text.index('[ERROR] ${TARGET} (cksum ${ORIG_SUM}) is not Harman'):]
        branch = branch[:branch.index('fi\n')]
        self.assertIn('exit 1', branch)
        self.assertIn('per3-any-firmware', text)
        meta = json.loads((MODULE / 'module.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['compatible'], ['MMI3G+'])

    def test_restore_is_its_own_card(self):
        meta = json.loads((RESTORE / 'module.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['run_script'], 'per3_restore.sh')
        self.assertTrue(meta['standalone'])
        self.assertFalse(meta['installs_to_flash'])
        self.assertTrue(meta['exit_code_reports_failure'])
        # The install card must not also carry the restore script (a card does one or the other).
        self.assertFalse((MODULE / 'scripts/per3_restore.sh').exists())


if __name__ == '__main__':
    unittest.main()
