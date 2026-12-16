"""Scripts that run on the unit may only use tools the unit has.

The tool list was probed on a real MMI 3G+ (Audi A6, K0942_3) on 2026-11-27:
most POSIX tools are absent (no awk, head, tail, cut, tr, find, xargs, wc...).
core/platform.sh supplies stand-ins for some of them, so a script may use those
only if it sources platform.sh. An MMI 3G Basic 9302 has no sed either (issue
#59), so the core scripts and every module whose module.json lists MMI3G may
not call it. The stand-ins themselves are run here with nothing but the unit's
tools on PATH, under bash, dash and (when installed) mksh."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
PLATFORM_SH = REPO_ROOT / 'core' / 'platform.sh'

# On the A6's PATH (/proc/boot:/bin:/sbin:/usr/sbin:/usr/bin:/j9/bin), 2026-11-27.
UNIT_HAS = set('''sed grep cat ls cp mv rm mkdir cksum df netstat ifconfig pidin sloginfo
    ping date uname use slay mount umount route touch chmod ln sleep'''.split())
# MMI 3G Basic, variant 9302 (A6 C6 2011, issue #59): of the text tools only
# grep; sed is absent too, so the stand-ins must work without it.
BASIC_9302_HAS = UNIT_HAS - {'sed'}
# Probed and absent.
UNIT_LACKS = set('''awk head tail cut tr sort uniq wc xargs find od hexdump md5 strings dd tee
    basename dirname expr printf env which stat seq diff gzip tar readlink'''.split())

# Uses that are known not to work on the unit yet, with the reason. A new
# script that needs one of these tools must source platform.sh (for a tool it
# stands in for) or avoid the tool; add here only with a reason.
KNOWN_GAPS = {
    'modules/can-diag/scripts/can_diag.sh': {'awk', 'cut'},
    'modules/can-diag/scripts/grab_binaries.sh': {'awk'},
    'modules/can-diag/scripts/read_live_data.sh': {'awk', 'cut', 'head', 'printf'},
    'modules/can-diag/scripts/read_module_info.sh': {'awk', 'cut'},
    'modules/can-diag/scripts/scan_modules.sh': {'awk', 'printf', 'tail'},
    # ^ can-diag is hidden from the catalog; rewrite before showing it again.
    'modules/can-scanner/scripts/scan_log.sh': {'dd', 'strings'},
    'modules/google-earth/payload/gemmi_server.sh': {'awk', 'printf', 'tr', 'wc'},
    # ^ legacy HTTP stand-in: also shadows $PATH with the request path.
    'modules/jvm-extract/scripts/jvm_extract.sh': {'dd', 'od', 'strings'},
    'modules/long-coding/scripts/coding_changelog.sh': {'diff'},
    'core/run_persistent_shell.sh': {'sed'},
    # ^ referenced by nothing: no card or module runs it.
}


def use_pattern(tools):
    return re.compile(
        r'(?:^|[|;&(`]|\$\(|\bthen\b|\bdo\b|\belse\b|&&|\|\|)\s*'
        r'(?:(?:mmi_)?run_bounded\s+\S+\s+)?(' + '|'.join(sorted(tools)) + r')(?=\s|$|\))')


USE = use_pattern(UNIT_LACKS)
# Where a 3G Basic runs the script: sed is missing too.
USE_ON_BASIC = use_pattern(UNIT_LACKS | (UNIT_HAS - BASIC_9302_HAS))


def runs_on_basic(rel):
    """The core scripts run on every unit; a module's scripts run on a 3G
    Basic when its module.json lists MMI3G (the 3G Basic and High)."""
    parts = rel.split('/')
    if parts[0] != 'modules':
        return True
    meta = json.loads((REPO_ROOT / 'modules' / parts[1] / 'module.json').read_text(encoding='utf-8'))
    return 'MMI3G' in meta.get('compatible', [])


def on_unit_scripts():
    paths = set(REPO_ROOT.glob('modules/*/scripts/**/*.sh'))
    paths |= set(REPO_ROOT.glob('modules/*/payload/**/*.sh'))
    paths |= set(REPO_ROOT.glob('core/*.sh'))
    paths.discard(PLATFORM_SH)
    return sorted(paths)


def tools_used(text, use=USE):
    used = set()
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('#'):
            continue
        s = re.sub(r'^(echo|print|say|log)\s+"[^"]*"', '', s)
        used.update(m.group(1) for m in use.finditer(s))
    return used


def stood_in():
    return set(re.findall(r'^if ! command -v (\w+) ', PLATFORM_SH.read_text(encoding='utf-8'), re.M))


class UnitToolUse(unittest.TestCase):
    def test_the_probed_lists_do_not_overlap(self):
        self.assertFalse(UNIT_HAS & UNIT_LACKS)

    def test_platform_sh_stands_in_for_what_the_scripts_use(self):
        self.assertTrue({'head', 'tail', 'awk', 'cut', 'tr', 'wc', 'xargs', 'find',
                         'basename', 'dirname', 'sort', 'uniq', 'printf', 'readlink'} <= stood_in())

    def test_every_on_unit_script_uses_only_what_the_unit_has(self):
        shims = stood_in()
        problems = []
        seen_gaps = {}
        for path in on_unit_scripts():
            rel = path.relative_to(REPO_ROOT).as_posix()
            text = path.read_text(encoding='utf-8', errors='replace')
            sources = 'platform.sh' in text
            use = USE_ON_BASIC if runs_on_basic(rel) else USE
            bad = {t for t in tools_used(text, use) if not (sources and t in shims)}
            gaps = KNOWN_GAPS.get(rel, set())
            if bad & gaps:
                seen_gaps[rel] = bad & gaps
            for tool in sorted(bad - gaps):
                if tool in shims:
                    why = 'source scripts/common/platform.sh'
                elif tool in UNIT_HAS:
                    why = 'a 3G Basic 9302 has none (issue #59): use plain shell'
                else:
                    why = 'the unit has no stand-in for it'
                problems.append(f'{rel}: uses {tool} ({why})')
        self.assertEqual(problems, [], '\n' + '\n'.join(problems))
        # A gap that was fixed should leave the list too.
        stale = {k: v - seen_gaps.get(k, set()) for k, v in KNOWN_GAPS.items()}
        stale = {k: v for k, v in stale.items() if v}
        self.assertEqual(stale, {}, 'remove fixed entries from KNOWN_GAPS')

    def test_sed_counts_where_a_3g_basic_runs_the_script(self):
        line = 'v=$(echo "$f" | sed -n p)'
        self.assertEqual(tools_used(line, USE_ON_BASIC), {'sed'})
        self.assertEqual(tools_used(line), set())
        self.assertTrue(runs_on_basic('modules/quick-health/scripts/quick_health.sh'))
        self.assertTrue(runs_on_basic('core/uninstall.sh'))
        self.assertFalse(runs_on_basic('modules/wifi-sta/payload/sta-mode.sh'))   # MMI3G+ only


def ksh_substitutions(text):
    """(line, text) of each $( ... ) as the unit's ksh delimits it. It is
    pdksh-based, and pdksh ends $( by counting parentheses (minding quotes and
    backslashes, not case syntax), so a case pattern without its optional
    leading "(" ends the substitution early. mksh in CI parses it properly and
    would not notice."""
    i, n, sq, dq = 0, len(text), False, False
    while i < n:
        c = text[i]
        if sq:
            sq = c != "'"
        elif c == '\\':
            i += 1
        elif c == "'" and not dq:
            sq = True
        elif c == '"':
            dq = not dq
        elif c == '#' and not dq and (i == 0 or text[i - 1] in ' \t\n;'):
            i = text.find('\n', i)
            if i < 0:
                break
        elif text.startswith('$(', i) and not text.startswith('$((', i):
            j, depth, state = i + 2, 1, 'plain'
            while j < n and depth:
                ch = text[j]
                if state == 'plain':
                    depth += {'(': 1, ')': -1}.get(ch, 0)
                    state = {'\\': 'escape', '"': 'dq', "'": 'sq'}.get(ch, 'plain')
                elif state == 'escape':
                    state = 'plain'
                elif state == 'dq':
                    state = {'\\': 'dq-escape', '"': 'plain'}.get(ch, 'dq')
                elif state == 'dq-escape':
                    state = 'dq'
                elif ch == "'":
                    state = 'plain'
                j += 1
            yield text.count('\n', 0, i) + 1, text[i + 2:j - 1]
            i += 1   # nested substitutions are looked at too
        i += 1


class UnitKshParsing(unittest.TestCase):
    def test_a_case_inside_a_command_substitution_keeps_its_leading_paren(self):
        problems = []
        for path in on_unit_scripts():
            rel = path.relative_to(REPO_ROOT).as_posix()
            for line, body in ksh_substitutions(path.read_text(encoding='utf-8', errors='replace')):
                if re.search(r'\bcase\b', body) and not re.search(r'\besac\b', body):
                    problems.append(f'{rel}:{line}: write the case pattern as (pattern)')
        self.assertEqual(problems, [], '\n' + '\n'.join(problems))

    def test_the_check_finds_a_pattern_without_its_paren(self):
        cut = 'x="$(cmd | while read -r l; do case "$l" in *a*) echo "$l" ;; esac; done)"\n'
        whole = cut.replace('in *a*)', 'in (*a*)')
        self.assertNotIn('esac', [b for _, b in ksh_substitutions(cut)][0])
        self.assertIn('esac', [b for _, b in ksh_substitutions(whole)][0])


FIND_ABS = re.compile(r'(?:^|[|;&(`]|\$\()\s*(?:(?:mmi_)?run_bounded\s+\S+\s+)?find\s+("?/[^\s"]*)')


class UnitFindWalks(unittest.TestCase):
    def test_a_find_over_the_unit_stays_on_one_filesystem_or_is_shallow(self):
        # /mnt/efs-persist has the owner's manual disc image mounted inside it;
        # grepping a find over it buried a real A6 (2026-11-27). /mnt holds
        # the whole hard disk.
        problems = []
        for path in on_unit_scripts():
            rel = path.relative_to(REPO_ROOT).as_posix()
            for n, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                s = line.strip()
                if s.startswith('#'):
                    continue
                for m in FIND_ABS.finditer(s):
                    rest = s[m.start():]
                    if '-xdev' not in rest and '-maxdepth' not in rest:
                        problems.append(f'{rel}:{n}: find {m.group(1)} needs -xdev or -maxdepth')
        self.assertEqual(problems, [], '\n' + '\n'.join(problems))


# The stand-ins against what the real tools print. Same cases as the run on the A6.
SHIM_CASES = r'''
. "$PLAT"
P=0; F=0
chk() { if [ "$2" = "$3" ]; then P=$((P+1)); else F=$((F+1)); echo "FAIL $1: got [$2] want [$3]"; fi; }
NL="
"
for l in "l1 a:b:c" "l2 d:e:f" "l3 g:h:i" "l4 j:k:l" "l4 j:k:l"; do echo "$l"; done > "$T/t.txt"
chk head-file "$(head -2 "$T/t.txt" < /dev/null)" "l1 a:b:c${NL}l2 d:e:f"
chk head-n "$(head -n 1 "$T/t.txt" < /dev/null)" "l1 a:b:c"
chk head-pipe "$(cat "$T/t.txt" | head -1)" "l1 a:b:c"
chk tail-file "$(tail -2 "$T/t.txt" < /dev/null)" "l4 j:k:l${NL}l4 j:k:l"
chk tail-1 "$(cat "$T/t.txt" | tail -1)" "l4 j:k:l"
chk tail-n3 "$(tail -n 3 "$T/t.txt")" "l3 g:h:i${NL}l4 j:k:l${NL}l4 j:k:l"
chk awk-file "$(awk '{print $2}' "$T/t.txt" < /dev/null | head -1)" "a:b:c"
chk awk-F "$(awk -F: '{print $2}' "$T/t.txt" | head -1)" "b"
chk awk-ls "$(echo '-rw-------  1 root  root   296 Jan 01 00:00 /etc/passwd' | awk '{print $5}')" "296"
chk awk-star "$(echo 'a * c' | awk '{print $2}')" "*"
chk cut-f "$(cut -d: -f2 "$T/t.txt" | head -1)" "b"
chk cut-f1 "$(echo 'main=Foo' | cut -d= -f2)" "Foo"
chk cut-frest "$(echo 'a:b:c' | cut -d: -f2-)" "b:c"
chk cut-space "$(echo '-rw-r--r-- 1 root root 296 Jan' | cut -d' ' -f5)" "296"
chk cut-nodelim "$(echo 'plain' | cut -d: -f2)" "plain"
chk cut-past-end "$(echo 'a:b' | cut -d: -f5)" ""
chk cut-c12 "$(echo 'A1B2' | cut -c1-2)" "A1"
chk cut-c34 "$(echo 'A1B2' | cut -c3-4)" "B2"
chk tr-range "$(echo 'DEADBEEF' | tr 'A-F' 'a-f')" "deadbeef"
chk tr-d-space "$(echo '0a 1b 2c' | tr -d ' ')" "0a1b2c"
CR="$(printf '\r')"
chk tr-d-cr "$(echo "GET${CR}" | tr -d '\r')" "GET"
chk dirname "$(dirname /fs/sd0/run.sh)" "/fs/sd0"
chk dirname-top "$(dirname /run.sh)" "/"
chk dirname-rel "$(dirname run.sh)" "."
chk basename "$(basename /a/b/c.sh .sh)" "c"
chk sort-u "$(sort -u "$T/t.txt" | tail -1)" "l4 j:k:l"
chk sort-u-count "$(sort -u "$T/t.txt" | wc -l)" "4"
chk uniq "$(uniq "$T/t.txt" | wc -l)" "4"
chk wc "$(wc -l < "$T/t.txt")" "5"
mkdir -p "$T/fd/sub"; echo 1 > "$T/fd/a.txt"; echo 2 > "$T/fd/sub/b.txt"; echo 3 > "$T/fd/sub/c.log"
chk find-name "$(find "$T/fd" -name '*.txt' -type f | sort -u | wc -l)" "2"
chk find-depth "$(find "$T/fd" -maxdepth 1 -type f)" "$T/fd/a.txt"
chk find-dirs "$(find "$T/fd" -type d | wc -l)" "2"
chk xargs-grep "$(find "$T/fd" -type f | xargs grep -l 3)" "$T/fd/sub/c.log"
mount() { echo "/dev/x on $T/fd/sub type dos (fat32)"; }
chk find-xdev "$(find "$T/fd" -xdev -type f)" "$T/fd/a.txt"
chk find-xdev-dir "$(find "$T/fd" -xdev -type d | wc -l)" "2"
unset -f mount
chk xargs-basename "$(ls -d "$T/fd/sub" | head -1 | xargs basename)" "sub"
chk head-backslash "$(printf 'a\\nb\nc\n' | head -1)" 'a\nb'
chk head-more "$(head -9 "$T/t.txt" | wc -l)" "5"
chk tail-more "$(tail -9 "$T/t.txt" | head -1)" "l1 a:b:c"
chk tail-nonl "$(printf 'x\ny' | tail -1)" "y"
chk cut-c3- "$(echo 'A1B2' | cut -c3-)" "B2"
chk cut-star "$(echo 'a*b:c' | cut -d: -f1)" "a*b"
chk tr-upper "$(echo 'k0942_3' | tr 'a-z' 'A-Z')" "K0942_3"
chk tr-d-tab "$(printf 'a\tb\n' | tr -d '\t')" "ab"
chk tr-d-digits "$(echo 'ab12cd' | tr -d '0-9')" "abcd"
ln -s "$T/t.txt" "$T/link"
chk readlink "$(readlink "$T/link")" "$T/t.txt"
chk readlink-plain "$(readlink "$T/t.txt")" "$T/t.txt"
chk slog-train "$(printf 'x 5 10000 0 pid 1: other\nx 5 10000 0 pid 86047: +++ Train BBT_EU_P0029_D1\nx +++ Train SECOND\n' | _mmi_slog_train)" "BBT_EU_P0029_D1"
chk slog-train-blanks "[$(printf 'x 5 10000 0 pid 86047: +++ Train BBT_EU_P0029_D1  \t  \n' | _mmi_slog_train)]" "[BBT_EU_P0029_D1]"
chk slog-none "$(echo 'nothing here' | _mmi_slog_train)" ""
printf 'name = MainUnit\nversion = 0109\nversion = 9999\n' > "$T/mu.txt"
chk mu-version "$(_mmi_mu_version "$T/mu.txt")" "0109"
mkdir -p "$T/c1" "$T/c2"
: > "$T/c2/toolkit-card.txt"
chk card-toolkit "$(mmi_report_card "$T/c0" "$T/c1" "$T/c2")" "$T/c2"
chk card-basic-toolkit "$(MMI_VARIANT=MMI3G_BASIC; mmi_report_card "$T/c1" "$T/c2")" "$T/c2"
rm "$T/c2/toolkit-card.txt"
chk card-first "$(MMI_VARIANT=MMI3GP; mmi_report_card "$T/c0" "$T/c1" "$T/c2")" "$T/c1"
chk card-basic-none "$(MMI_VARIANT=MMI3G_BASIC; mmi_report_card "$T/c0" "$T/c1" "$T/c2")" ""
echo "RESULT pass=$P fail=$F"
'''


class PlatformStandIns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # mksh (pdksh family, like the unit's ksh) when installed; CI installs it
        cls.shells = [s for s in (shutil.which('bash'), shutil.which('dash'), shutil.which('mksh')) if s]
        if not cls.shells or shutil.which('sed') is None:
            raise unittest.SkipTest('needs a POSIX shell and sed')

    def run_cases(self, shell, tools=UNIT_HAS):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            bindir = tmp / 'bin'
            bindir.mkdir()
            for tool in tools:
                real = shutil.which(tool)
                if real:
                    (bindir / tool).symlink_to(real)
            work = tmp / 'work'
            work.mkdir()
            out = subprocess.run(
                [shell, '-c', SHIM_CASES],
                env={'PATH': str(bindir), 'PLAT': str(PLATFORM_SH), 'T': str(work)},
                capture_output=True, text=True, timeout=60)
            return out.stdout + out.stderr

    def test_the_stand_ins_print_what_the_real_tools_print(self):
        for shell in self.shells:
            with self.subTest(shell=Path(shell).name):
                out = self.run_cases(shell)
                want = len(re.findall(r'^chk ', SHIM_CASES, re.M))
                self.assertIn(f'RESULT pass={want} fail=0', out, out)

    def test_the_stand_ins_work_without_sed(self):
        # A 3G Basic 9302 has no sed (issue #59): the plain-shell versions
        # must print the same as the sed versions and the real tools.
        for shell in self.shells:
            with self.subTest(shell=Path(shell).name):
                out = self.run_cases(shell, BASIC_9302_HAS)
                want = len(re.findall(r'^chk ', SHIM_CASES, re.M))
                self.assertIn(f'RESULT pass={want} fail=0', out, out)
                self.assertNotIn('sed:', out)


if __name__ == '__main__':
    unittest.main()
