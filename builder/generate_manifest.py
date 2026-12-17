"""
Generate docs/app/manifest.json from the local modules/ directory tree.

This manifest is consumed by docs/app/index.html so the in-browser SD card
builder can fetch all module files at runtime from raw.githubusercontent.com.

Re-run this whenever modules are added, removed, or files change:
    python builder/generate_manifest.py

Output: docs/app/manifest.json
"""
import json
import os
import sys
from datetime import date
from typing import Optional

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
MODULES_DIR = os.path.join(REPO_ROOT, 'modules')
CORE_DIR = os.path.join(REPO_ROOT, 'core')
OUT_FILE = os.path.join(REPO_ROOT, 'docs', 'app', 'manifest.json')

RAW_BASE = 'https://raw.githubusercontent.com/dspl1236/MMI3G-Toolkit/main/'
CORE_FILES = {
    'copie_scr_plain_sh': 'core/copie_scr_plain.sh',
    'uninstall_sh': 'core/uninstall.sh',
    'platform_sh': 'core/platform.sh',
    'showScreen': 'core/bin/showScreen',
    'mmi_splash': 'core/bin/mmi_splash',
    'lib_running_png': 'core/lib/running.png',
    'lib_done_png': 'core/lib/done.png',
    'lib_failed_png': 'core/lib/failed.png',
    'lib_running_bin': 'core/lib/running.bin',
    'lib_done_bin': 'core/lib/done.bin',
    'lib_failed_bin': 'core/lib/failed.bin',
    'lib_gem_enabled_png': 'core/lib/gem_enabled.png',
    'lib_gem_disabled_png': 'core/lib/gem_disabled.png',
    # a 3G Basic's screen shows only the top-left 400x240 (issue #59)
    'lib_basic_running_png': 'core/lib/basic/running.png',
    'lib_basic_done_png': 'core/lib/basic/done.png',
    'lib_basic_failed_png': 'core/lib/basic/failed.png',
    'lib_basic_gem_enabled_png': 'core/lib/basic/gem_enabled.png',
    'lib_basic_gem_disabled_png': 'core/lib/basic/gem_disabled.png',
}


def _lf_size(filepath: str) -> int:
    """Return file size with LF line endings (platform-independent).

    Text files checked out on Windows may have CRLF endings, making
    os.path.getsize() differ from Linux.  Reading in text mode and
    encoding back to UTF-8 normalises to LF so the manifest is stable
    across platforms.  Binary files fall back to raw byte count.
    """
    try:
        with open(filepath, 'r', encoding='utf-8', newline='') as f:
            content = f.read()
        # newline='' reads raw; now normalise to LF
        return len(content.replace('\r\n', '\n').encode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        return os.path.getsize(filepath)


def walk_module(mod_dir: str) -> list:
    """Return a list of {path, size} for every file in a module directory."""
    files = []
    for root, _, fnames in os.walk(mod_dir):
        for fname in sorted(fnames):
            full = os.path.join(root, fname)
            rel = os.path.relpath(full, mod_dir).replace(os.sep, '/')
            size = _lf_size(full)
            files.append({'path': rel, 'size': size})
    return sorted(files, key=lambda f: f['path'])


def build_manifest(modules_dir: Optional[str] = None) -> dict:
    modules_dir = modules_dir or MODULES_DIR
    if not os.path.isdir(modules_dir):
        print(f"error: {modules_dir} not found", file=sys.stderr)
        sys.exit(1)

    manifest = {
        'generated': date.today().isoformat(),
        'branch': 'main',
        'raw_url_base': RAW_BASE,
        'core_files': dict(CORE_FILES),
        'modules': {}
    }

    for name in sorted(os.listdir(modules_dir)):
        mod_path = os.path.join(modules_dir, name)
        if not os.path.isdir(mod_path):
            continue
        meta_file = os.path.join(mod_path, 'module.json')
        if not os.path.isfile(meta_file):
            continue

        files = walk_module(mod_path)
        # Load module.json so the manifest embeds key metadata
        # (lets the UI show status/description without a second fetch)
        with open(meta_file, encoding='utf-8') as f:
            meta = json.load(f)
        manifest['modules'][name] = {
            'status': meta.get('status', 'unknown'),
            'description': meta.get('description', ''),
            'standalone': meta.get('standalone', False),
            'run_script': meta.get('run_script'),
            'artifact': meta.get('artifact'),
            'payload_dirs': meta.get('payload_dirs', []),
            'release_zip': meta.get('release_zip'),
            'release_assets': meta.get('release_assets'),
            'web_build': meta.get('web_build', True),
            'prebuilt_zip': meta.get('prebuilt_zip'),
            'script_dir': meta.get('script_dir', f'/scripts/{name}'),
            'installs_to_flash': meta.get('installs_to_flash', True),
            'exit_code_reports_failure': meta.get('exit_code_reports_failure', False),
            'compatible': meta.get('compatible', ['MMI3G+']),
            'files': files,
        }

    # GEMMI release assets (hosted as GitHub Release, not in git repo)
    manifest['gemmi_assets'] = {
        'base_url': 'https://raw.githubusercontent.com/dspl1236/MMI3G-Toolkit/main/binaries/gemmi/',
        'files': [
            # Large GEMMI binaries (in repo at binaries/gemmi/)
            # Small files (drivers.ini, dbRoot, auth, scripts) stay in repo payload/
            {'name': 'gemmi_final', 'path': 'gemmi/gemmi_final', 'size': 1965004},
            {'name': 'libembeddedearth_oncar.so', 'path': 'gemmi/libembeddedearth_oncar.so', 'size': 20839388},
            {'name': 'libmessaging.so', 'path': 'gemmi/libmessaging.so', 'size': 826149},
            {'name': 'libthirdparty_icu_3_5.so', 'path': 'gemmi/libthirdparty_icu_3_5.so', 'size': 1524205},
            {'name': 'mapStylesWrite', 'path': 'gemmi/mapStylesWrite', 'size': 507383},
            {'name': 'gemmi_models_res.zip', 'path': 'gemmi/gemmi_models_res.zip', 'size': 801183},
            {'name': 'ge_settings.dat', 'path': 'gemmi/ge_settings.dat', 'size': 1119,
             'url': 'https://raw.githubusercontent.com/dspl1236/MMI3G-Toolkit/main/modules/google-earth/payload/ge_settings.dat'},
            {'name': 'dbRoot_custom.bin', 'path': 'gemmi/dbRoot_custom.bin', 'size': 16892,
             'url': 'https://raw.githubusercontent.com/dspl1236/MMI3G-Toolkit/main/modules/google-earth/payload/dbRoot_custom.bin'},
            {'name': 'auth_resp1.bin', 'path': 'gemmi/auth_resp1.bin', 'size': 16,
             'url': 'https://raw.githubusercontent.com/dspl1236/MMI3G-Toolkit/main/modules/google-earth/payload/auth_resp1.bin'},
            {'name': 'auth_resp2.bin', 'path': 'gemmi/auth_resp2.bin', 'size': 136,
             'url': 'https://raw.githubusercontent.com/dspl1236/MMI3G-Toolkit/main/modules/google-earth/payload/auth_resp2.bin'},
            {'name': 'run_gemmi.sh', 'path': 'gemmi/run_gemmi.sh', 'size': 4140,
             'url': 'https://raw.githubusercontent.com/dspl1236/MMI3G-Toolkit/main/modules/google-earth/payload/run_gemmi.sh'},
        ],
        'total_size_mb': 24.8,
        'note': 'Downloaded from GitHub Release assets (not in git repo). Only fetched when google-earth module is selected.',
    }

    return manifest


def main():
    manifest = build_manifest()

    os.makedirs(os.path.dirname(OUT_FILE), exist_ok=True)
    with open(OUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=4, ensure_ascii=False)

    total_files = sum(len(m['files']) for m in manifest['modules'].values())
    total_size = sum(sum(f['size'] for f in m['files']) for m in manifest['modules'].values())
    print(f"Wrote {OUT_FILE}")
    print(f"  {len(manifest['modules'])} modules, {total_files} files, {total_size:,} bytes total")


if __name__ == '__main__':
    main()
