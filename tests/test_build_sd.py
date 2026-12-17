import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = REPO_ROOT / 'builder' / 'build_sd.py'


def load_builder_module():
    spec = importlib.util.spec_from_file_location('mmi3g_build_sd', BUILD_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BuildSdCliTests(unittest.TestCase):
    def run_builder(self, *args):
        return subprocess.run(
            [sys.executable, str(BUILD_SCRIPT), *args],
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )

    def test_list_modules(self):
        result = self.run_builder('--list')

        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn('Available modules:', result.stdout)
        self.assertIn('system-info', result.stdout)
        self.assertIn('lte-setup', result.stdout)

    def test_build_single_module_smoke(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / 'sdcard'
            result = self.run_builder('-m', 'system-info', '-o', str(output_dir))

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertTrue((output_dir / 'copie_scr.sh').is_file())
            self.assertTrue((output_dir / 'run.sh').is_file())
            self.assertTrue((output_dir / 'uninstall.sh').is_file())
            self.assertTrue((output_dir / 'bin' / 'showScreen').is_file())
            self.assertTrue((output_dir / 'lib' / 'running.png').is_file())
            self.assertTrue((output_dir / 'lib' / 'done.png').is_file())
            for name in ('bin/mmi_splash', 'lib/failed.png', 'lib/running.bin',
                         'lib/done.bin', 'lib/failed.bin'):
                self.assertTrue((output_dir / name).is_file(), name)
            self.assertTrue((output_dir / 'scripts' / 'sysinfo_dump.sh').is_file())
            self.assertTrue((output_dir / 'scripts' / 'common' / 'platform.sh').is_file())

    def test_generated_copie_scr_round_trips_to_plaintext_template(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / 'sdcard'
            result = self.run_builder('-m', 'system-info', '-o', str(output_dir))

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

            builder = load_builder_module()
            encoded = (output_dir / 'copie_scr.sh').read_bytes()
            decoded = builder.MMI3GCipher().process(encoded)
            expected = (REPO_ROOT / 'core' / 'copie_scr_plain.sh').read_bytes()
            self.assertEqual(decoded, expected)

    def test_release_asset_download_skips_complete_existing_file(self):
        builder = load_builder_module()
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir)
            dest = output_dir / 'gemmi' / 'existing.bin'
            dest.parent.mkdir(parents=True)
            dest.write_bytes(b'abc')

            with mock.patch.object(builder.urllib.request, 'urlopen') as urlopen:
                downloaded, skipped, failed = builder.download_release_assets(
                    {
                        'base_url': 'https://example.invalid/',
                        'files': [
                            {
                                'name': 'existing.bin',
                                'path': 'gemmi/existing.bin',
                                'size': 3,
                            },
                        ],
                    },
                    str(output_dir),
                )

            self.assertEqual((downloaded, skipped, failed), (0, 1, []))
            urlopen.assert_not_called()

    def test_release_asset_download_retries_and_writes_part_file_atomically(self):
        builder = load_builder_module()
        response = mock.Mock()
        response.read.return_value = b'payload'

        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir)
            with mock.patch.dict('os.environ', {'MMI3G_ASSET_RETRIES': '2'}), \
                    mock.patch.object(builder.time, 'sleep'), \
                    mock.patch.object(
                        builder.urllib.request,
                        'urlopen',
                        side_effect=[TimeoutError('timed out'), response],
                    ):
                downloaded, skipped, failed = builder.download_release_assets(
                    {
                        'base_url': 'https://example.invalid/',
                        'files': [
                            {
                                'name': 'payload.bin',
                                'path': 'gemmi/payload.bin',
                                'size': 7,
                            },
                        ],
                    },
                    str(output_dir),
                )

            self.assertEqual((downloaded, skipped, failed), (1, 0, []))
            self.assertEqual((output_dir / 'gemmi' / 'payload.bin').read_bytes(), b'payload')
            self.assertFalse((output_dir / 'gemmi' / 'payload.bin.part').exists())

    def test_release_zip_extracts_into_target_directory(self):
        builder = load_builder_module()
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, 'w') as zf:
            zf.writestr('drivers.ini', 'driver-config')
            zf.writestr('models/cursor.png', b'png')

        response = mock.Mock()
        response.read.return_value = archive.getvalue()

        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir)
            with mock.patch.object(builder.urllib.request, 'urlopen', return_value=response):
                count = builder.extract_release_zip(
                    {
                        'url': 'https://example.invalid/payload.zip',
                        'target': 'gemmi',
                        'size': len(archive.getvalue()),
                    },
                    str(output_dir),
                )

            self.assertEqual(count, 2)
            self.assertEqual((output_dir / 'gemmi' / 'drivers.ini').read_text(), 'driver-config')
            self.assertEqual((output_dir / 'gemmi' / 'models' / 'cursor.png').read_bytes(), b'png')

    def test_release_zip_url_uses_cli_url_not_web_url(self):
        builder = load_builder_module()

        self.assertEqual(
            builder.release_zip_url(
                {
                    'url': 'https://example.invalid/release.zip',
                    'web_url': 'https://pages.example.invalid/payload.zip',
                },
            ),
            'https://example.invalid/release.zip',
        )

    def test_release_zip_rejects_unsafe_target(self):
        builder = load_builder_module()

        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(builder.ModuleConfigError):
                builder.extract_release_zip(
                    {
                        'url': 'https://example.invalid/payload.zip',
                        'target': '../gemmi',
                    },
                    tmpdir,
                )

    def test_release_zip_rejects_unsafe_archive_path(self):
        builder = load_builder_module()
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, 'w') as zf:
            zf.writestr('../evil.sh', 'bad')

        response = mock.Mock()
        response.read.return_value = archive.getvalue()

        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir)
            with mock.patch.object(builder.urllib.request, 'urlopen', return_value=response):
                with self.assertRaises(builder.ModuleConfigError):
                    builder.extract_release_zip(
                        {
                            'url': 'https://example.invalid/payload.zip',
                            'size': len(archive.getvalue()),
                        },
                        str(output_dir),
                    )

            self.assertFalse((output_dir / 'evil.sh').exists())

    def test_release_zip_strip_components(self):
        builder = load_builder_module()
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, 'w') as zf:
            zf.writestr('payload/drivers.ini', 'driver-config')
            zf.writestr('payload/models/cursor.png', b'png')

        response = mock.Mock()
        response.read.return_value = archive.getvalue()

        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir)
            with mock.patch.object(builder.urllib.request, 'urlopen', return_value=response):
                count = builder.extract_release_zip(
                    {
                        'url': 'https://example.invalid/payload.zip',
                        'target': 'gemmi',
                        'strip_components': 1,
                        'size': len(archive.getvalue()),
                    },
                    str(output_dir),
                )

            self.assertEqual(count, 2)
            self.assertEqual((output_dir / 'gemmi' / 'drivers.ini').read_text(), 'driver-config')
            self.assertFalse((output_dir / 'gemmi' / 'payload' / 'drivers.ini').exists())

    def test_prerequisite_module_is_auto_included(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / 'sdcard'
            result = self.run_builder('-m', 'can-scanner', '-o', str(output_dir))

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertIn('Auto-including prerequisite module(s):', result.stdout)
            self.assertIn('gem-activator (required by can-scanner)', result.stdout)
            self.assertTrue((output_dir / 'engdefs' / 'ToolkitMain.esd').is_file())
            self.assertTrue((output_dir / 'engdefs' / 'ScannerPer3Low.esd').is_file())
            self.assertTrue((output_dir / 'lib' / 'gem_enabled.png').is_file())
            self.assertTrue((output_dir / 'lib' / 'gem_disabled.png').is_file())

            run_sh = (output_dir / 'run.sh').read_text(encoding='utf-8')
            self.assertLess(
                run_sh.index('Installing gem-activator'),
                run_sh.index('Installing can-scanner'),
            )

    def test_uninstall_builder_smoke(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / 'uninstall'
            result = self.run_builder('--uninstall', '-o', str(output_dir))

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            run_sh = output_dir / 'run.sh'
            uninstall_sh = output_dir / 'uninstall.sh'
            self.assertTrue((output_dir / 'copie_scr.sh').is_file())
            self.assertTrue(run_sh.is_file())
            self.assertTrue(uninstall_sh.is_file())
            self.assertEqual(run_sh.read_text(encoding='utf-8'), uninstall_sh.read_text(encoding='utf-8'))
            self.assertNotIn(b'\r\n', run_sh.read_bytes())

    def test_target_platform_rejects_incompatible_module(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = self.run_builder(
                '-m', 'lte-setup',
                '--target-platform', 'MMI3G',
                '-o', str(Path(tmpdir) / 'sdcard'),
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn('not compatible with MMI3G', result.stdout)

    def test_all_with_target_platform_excludes_incompatible_ready_modules(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / 'sdcard'
            result = self.run_builder(
                '--all',
                '--target-platform', 'MMI3G',
                '-o', str(output_dir),
            )

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertFalse((output_dir / 'scripts' / 'lte_setup.sh').exists())

    def test_target_platform_list_filters_modules(self):
        result = self.run_builder('--list', '--target-platform', 'MMI3G')

        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn('system-info', result.stdout)
        self.assertNotIn('lte-setup', result.stdout)

    def test_standalone_module_build_contains_expected_runner(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / 'sdcard'
            result = self.run_builder(
                '-m', 'lte-setup',
                '--target-platform', 'RNS-850',
                '-o', str(output_dir),
            )

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertTrue((output_dir / 'scripts' / 'lte_setup.sh').is_file())
            self.assertTrue((output_dir / 'scripts' / 'lte_restore.sh').is_file())
            self.assertTrue((output_dir / 'scripts' / 'lte_status.sh').is_file())

            run_sh = (output_dir / 'run.sh').read_text(encoding='utf-8')
            self.assertIn('ksh "${SDPATH}/scripts/lte_setup.sh" "${SDPATH}"', run_sh)
            self.assertIn('scripts/common/platform.sh', run_sh)

    def test_google_earth_p0824_deploy_card_includes_donor_script(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / 'sdcard'
            result = self.run_builder(
                '-m', 'google-earth-p0824-deploy',
                '--target-platform', 'RNS-850',
                '-o', str(output_dir),
            )

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertTrue((output_dir / 'scripts' / 'ge_p0824_deploy.sh').is_file())
            for payload_file in (
                'drivers.cfg',
                'gemmi_final',
                'libembeddedearth.so',
                'libmessaging.so',
                'mapStylesWrite',
                'run_gemmi.sh',
            ):
                self.assertTrue((output_dir / 'gemmi' / payload_file).is_file(), payload_file)

            run_sh = (output_dir / 'run.sh').read_text(encoding='utf-8')
            self.assertIn('ksh "${SDPATH}/scripts/ge_p0824_deploy.sh" "${SDPATH}"', run_sh)
            self.assertIn('SCRIPTDIR="${EFSDIR}/scripts/GoogleEarth"', run_sh)

    def test_an_sd_only_card_does_not_remount_efs_system(self):
        # system-info runs from the card and installs nothing to flash (it also
        # carries the old network check's reachability tests since 2026-11-27).
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / 'sdcard'
            result = self.run_builder(
                '-m', 'system-info',
                '--target-platform', 'RNS-850',
                '-o', str(output_dir),
            )

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertTrue((output_dir / 'scripts' / 'sysinfo_dump.sh').is_file())

            run_sh = (output_dir / 'run.sh').read_text(encoding='utf-8')
            self.assertIn('ksh "${SDPATH}/scripts/sysinfo_dump.sh" "${SDPATH}"', run_sh)
            self.assertIn('SD-only module set; efs-system will not be remounted', run_sh)
            self.assertNotIn('SCRIPTDIR="${EFSDIR}/scripts/SystemInfo"', run_sh)
            self.assertNotIn('cp -v "${SDPATH}/scripts/sysinfo_dump.sh"', run_sh)
            self.assertNotIn('mount -uw ${EFSDIR}', run_sh)

    def test_google_earth_gemmi_wrappers_card_includes_legacy_scripts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / 'sdcard'
            result = self.run_builder(
                '-m', 'google-earth-gemmi-wrappers',
                '--target-platform', 'RNS-850',
                '-o', str(output_dir),
            )

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            for script in (
                'activateGEMMI.sh',
                'deactivateGEMMI.sh',
                'deleteCacheGEMMI.sh',
                'gemmi_wrapper_install.sh',
                'getCacheStatus.sh',
                'getInfoGEMMI.sh',
                'restartGEMMI.sh',
                'shutdownGEMMI.sh',
                'startGEMMI.sh',
            ):
                self.assertTrue((output_dir / 'scripts' / script).is_file(), script)

            run_sh = (output_dir / 'run.sh').read_text(encoding='utf-8')
            self.assertIn('ksh "${SDPATH}/scripts/gemmi_wrapper_install.sh" "${SDPATH}"', run_sh)
            self.assertIn('SCRIPTDIR="${EFSDIR}/scripts/GEMMI"', run_sh)

    def test_all_build_for_rns850_writes_expected_fake_sd_tree(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / 'sdcard'
            result = self.run_builder(
                '--all',
                '--target-platform', 'RNS-850',
                '-o', str(output_dir),
            )

            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            for dirname in ('bin', 'lib', 'var', 'engdefs', 'scripts'):
                self.assertTrue((output_dir / dirname).is_dir(), dirname)

            # usb-net (status 'ready') is in --all; its driver payload lands in bin/.
            self.assertTrue((output_dir / 'scripts' / 'usb_net_run.sh').is_file())
            self.assertTrue((output_dir / 'bin' / 'devn-asix-universal.so').is_file())
            # lte-setup is deprecated -> excluded from --all (only status=='ready' builds).
            self.assertFalse((output_dir / 'scripts' / 'lte_setup.sh').exists())
            self.assertTrue((output_dir / 'engdefs' / 'ToolkitMain.esd').is_file())
            self.assertTrue((output_dir / 'engdefs' / 'ScannerPer3Low.esd').is_file())
            self.assertFalse((output_dir / 'scripts' / 'per3_read.sh').exists())
            self.assertFalse((output_dir / 'modules' / 'per3-reader').exists())


class BuildSdValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builder = load_builder_module()

    def test_resolve_selected_modules_adds_prereq_once(self):
        available = self.builder.find_modules()

        resolved, auto_added = self.builder.resolve_selected_modules(
            ['can-scanner', 'game-loader'],
            available,
        )

        self.assertEqual(resolved[0], 'gem-activator')
        self.assertEqual(resolved.count('gem-activator'), 1)
        self.assertIn(('gem-activator', 'can-scanner'), auto_added)

    def test_find_modules_rejects_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            modules_dir = Path(tmpdir) / 'modules'
            bad_dir = modules_dir / 'broken'
            bad_dir.mkdir(parents=True)
            (bad_dir / 'module.json').write_text('{broken json', encoding='utf-8')

            with mock.patch.object(self.builder, 'MODULES_DIR', str(modules_dir)):
                with self.assertRaises(self.builder.ModuleConfigError):
                    self.builder.find_modules()

    def test_find_modules_rejects_missing_declared_run_script(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            modules_dir = Path(tmpdir) / 'modules'
            bad_dir = modules_dir / 'broken'
            bad_dir.mkdir(parents=True)
            (bad_dir / 'scripts').mkdir()
            manifest = {
                'name': 'broken',
                'version': '1.0.0',
                'description': 'broken module',
                'author': 'test',
                'status': 'ready',
                'compatible': ['MMI3G'],
                'standalone': True,
                'run_script': 'missing.sh',
            }
            (bad_dir / 'module.json').write_text(
                json.dumps(manifest, indent=2),
                encoding='utf-8',
            )

            with mock.patch.object(self.builder, 'MODULES_DIR', str(modules_dir)):
                with self.assertRaises(self.builder.ModuleConfigError) as exc:
                    self.builder.find_modules()

            self.assertIn('run_script', str(exc.exception))

    def test_find_modules_rejects_missing_payload_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            modules_dir = Path(tmpdir) / 'modules'
            bad_dir = modules_dir / 'broken'
            bad_dir.mkdir(parents=True)
            (bad_dir / 'module.json').write_text(
                json.dumps(
                    {
                        'name': 'broken',
                        'version': '1.0.0',
                        'description': 'broken module',
                        'author': 'test',
                        'status': 'ready',
                        'compatible': ['MMI3G+'],
                        'payload_dirs': [{'source': 'missing', 'target': 'gemmi'}],
                    },
                    indent=2,
                ),
                encoding='utf-8',
            )

            with mock.patch.object(self.builder, 'MODULES_DIR', str(modules_dir)):
                with self.assertRaises(self.builder.ModuleConfigError) as exc:
                    self.builder.find_modules()

            self.assertIn('payload_dir', str(exc.exception))



class RunShStatusScreenTests(unittest.TestCase):
    """The generated run.sh on the host: no MMI, so neither status program runs, but
    the progress line and the DONE/FAIL flag it leaves for mmi_splash are checked."""

    def setUp(self):
        import shutil
        self.builder = load_builder_module()
        self.modules = self.builder.find_modules()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.bin = self.base / 'bin'
        self.bin.mkdir()
        # run.sh calls the module script with ksh; the host's sh stands in
        shell = shutil.which('ksh') or shutil.which('bash') or '/bin/sh'
        (self.bin / 'ksh').symlink_to(shell)
        for name in ('/tmp/forge_done', '/tmp/forge_progress'):
            Path(name).unlink(missing_ok=True)
            self.addCleanup(Path(name).unlink, missing_ok=True)

    def run_card(self, module, script_body, prepare=None, extra_env=None):
        card = self.base / 'card'
        self.builder.build_sd([module], self.modules, str(card))
        script = card / 'scripts' / self.modules[module]['run_script']
        script.write_text('#!/bin/sh\n' + script_body + '\n')
        if prepare:
            prepare(card)
        import os
        env = {'PATH': f'{self.bin}:/usr/bin:/bin', 'HOME': str(self.base)}
        env.update(extra_env or {})
        out = subprocess.run([str(self.bin / 'ksh'), str(card / 'run.sh'), str(card)],
                             capture_output=True, text=True, timeout=60, env=env)
        log = ''.join(p.read_text() for p in (card / 'var').glob('install-*.log'))
        return out, log

    def flag(self):
        path = Path('/tmp/forge_done')
        return path.read_text() if path.exists() else None

    def test_a_clean_run_leaves_done(self):
        out, log = self.run_card('wifi-sta', 'echo "${FORGE_MOD_RANGE} Wi-Fi: step" > "$FORGE_PROGRESS"; exit 0')
        self.assertEqual(self.flag(), '', log + out.stderr)
        self.assertIn('Installation Complete', log)
        self.assertEqual(Path('/tmp/forge_progress').read_text().strip(), '1/1 finishing')

    def test_a_module_that_reports_failure_leaves_fail(self):
        out, log = self.run_card('wifi-sta', 'exit 2')
        self.assertEqual(self.flag(), 'FAIL\n', log + out.stderr)
        self.assertIn('[FAIL] wifi-sta reported a failure (exit 2)', log)
        self.assertIn('Installation FAILED', log)

    def test_other_modules_only_warn_on_a_nonzero_exit(self):
        out, log = self.run_card('quick-health', 'exit 1')
        self.assertEqual(self.flag(), '', log + out.stderr)
        self.assertIn('[WARN] quick-health script exited 1', log)

    def test_an_incomplete_system_info_report_fails_the_card(self):
        # Issue #59: the report stopped in section 11 and the card still said OK.
        out, log = self.run_card('system-info', 'echo "[system-info] INCOMPLETE: stopped in section 11 of 22"; exit 1')
        self.assertEqual(self.flag(), 'FAIL\n', log + out.stderr)
        self.assertIn('[FAIL] system-info reported a failure (exit 1)', log)
        self.assertNotIn('[OK] system-info', log)

    def show_screen_stub(self, card, basic):
        """showScreen logs what it is asked to show; on a 3G Basic, platform.sh
        finds the 9302's pci-3g_9302.cfg (in the test folder, not /etc)."""
        stub = card / 'bin' / 'showScreen'
        stub.write_text('#!/bin/sh\necho "$1" >> "$SHOWN"\n')
        stub.chmod(0o755)
        if basic:
            cfg = self.base / 'pci-3g_9302.cfg'
            cfg.write_text('')
            platform = card / 'scripts' / 'common' / 'platform.sh'
            text = platform.read_text()
            self.assertIn('/etc/pci-3g_9302.cfg', text)
            platform.write_text(text.replace('/etc/pci-3g_9302.cfg', str(cfg)))

    def shown(self, card, basic):
        shown = self.base / 'shown.txt'
        self.addCleanup(Path('/tmp/showScreen').unlink, missing_ok=True)
        out, log = self.run_card('quick-health', 'exit 0',
                                 prepare=lambda c: self.show_screen_stub(c, basic),
                                 extra_env={'SHOWN': str(shown)})
        for _ in range(50):         # the last screen starts in the background
            if shown.exists() and len(shown.read_text().splitlines()) >= 2:
                break
            time.sleep(0.1)
        return shown.read_text().splitlines(), log + out.stderr

    def test_a_3g_basic_card_shows_the_half_size_screens(self):
        # A 3G Basic shows only the top-left 400x240 of a PNG (issue #59).
        card = self.base / 'card'
        lines, log = self.shown(card, basic=True)
        self.assertEqual(lines, [f'{card}/lib/basic/running.png', f'{card}/lib/basic/done.png'], log)
        for name in ('running', 'done', 'failed'):
            self.assertTrue((card / 'lib' / 'basic' / f'{name}.png').is_file())

    def test_other_units_show_the_full_size_screens(self):
        card = self.base / 'card'
        lines, log = self.shown(card, basic=False)
        self.assertEqual(lines, [f'{card}/lib/running.png', f'{card}/lib/done.png'], log)


class RunShFlashCopyTests(unittest.TestCase):
    """Issue #55: gem_enable.sh remounts efs-system read-only when it finishes, and
    run.sh then copied the GEM helpers with no remount and no check, so a card whose
    copies all failed still said DONE. A stand-in efs-system folder and a fake
    mount (-ur: no write permission, -uw: write permission) replay that."""

    flag = RunShStatusScreenTests.flag

    def setUp(self):
        RunShStatusScreenTests.setUp(self)
        if os.geteuid() == 0:
            self.skipTest('root ignores the read-only stand-in')
        self.efs = self.base / 'efs-system'
        self.efs.mkdir()

    def fake_mount(self, remount_works):
        rw = 'chmod -R u+w "$d"' if remount_works else ':'
        mount = self.bin / 'mount'
        mount.write_text('#!/bin/sh\nfor d; do :; done\n'
                         f'case "$1" in -ur) chmod -R a-w "$d";; -uw) {rw};; esac\nexit 0\n')
        mount.chmod(0o755)

    def run_gem_card(self):
        card = self.base / 'card'
        self.builder.build_sd(['gem-activator'], self.modules, str(card))
        run_sh = card / 'run.sh'
        text = run_sh.read_text()
        self.assertEqual(text.count('EFSDIR="/mnt/efs-system"'), 1)
        run_sh.write_text(text.replace('EFSDIR="/mnt/efs-system"', f'EFSDIR="{self.efs}"'))
        # gem_enable.sh's ending: efs-system back to read-only
        (card / 'scripts' / 'gem_enable.sh').write_text(f'#!/bin/sh\nmount -ur "{self.efs}"\nexit 0\n')
        env = {'PATH': f'{self.bin}:/usr/bin:/bin', 'HOME': str(self.base)}
        out = subprocess.run([str(self.bin / 'ksh'), str(run_sh), str(card)],
                             capture_output=True, text=True, timeout=60, env=env)
        self.addCleanup(subprocess.run, ['chmod', '-R', 'u+w', str(self.efs)])
        log = ''.join(p.read_text() for p in (card / 'var').glob('install-*.log'))
        return out, log

    def test_the_gem_helpers_are_copied_after_the_module_remounts_read_only(self):
        self.fake_mount(remount_works=True)
        out, log = self.run_gem_card()
        for name in ('gem_enable.sh', 'gem_disable.sh', 'gem_status.sh'):
            path = self.efs / 'scripts' / 'GEM' / name
            self.assertTrue(path.is_file(), log)
            self.assertTrue(os.access(path, os.X_OK), name)
        self.assertNotIn('[FAIL]', log)
        self.assertIn('[OK] gem-activator installed', log)
        self.assertEqual(self.flag(), '', log + out.stderr)

    def test_failed_helper_copies_fail_the_run(self):
        self.fake_mount(remount_works=False)
        out, log = self.run_gem_card()
        self.assertFalse((self.efs / 'scripts' / 'GEM' / 'gem_status.sh').exists())
        self.assertIn('[FAIL] could not create', log)
        self.assertIn('[FAIL] could not install gem_status.sh to ', log)
        self.assertIn('[FAIL] gem-activator did not install', log)
        self.assertIn('Installation FAILED', log)
        self.assertEqual(self.flag(), 'FAIL\n', log + out.stderr)


if __name__ == '__main__':
    unittest.main()
