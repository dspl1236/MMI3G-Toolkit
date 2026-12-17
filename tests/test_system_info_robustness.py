"""Regression tests for issues #12 and #13.

The system-info diagnostic must never wedge on a hung QNX utility (notably
`pidin fd`, which walks every process's fd table): it must time-bound each
heavy dump, always finish, and always advance the on-screen status to
done.png so the unit is never left stuck on running.png ("Running
Diagnose"). Host-only; the QNX commands are mocked and no listeners or
hardware are touched.

Set MMI_TEST_SHELL to a Korn/POSIX shell to exercise a specific
interpreter (defaults to /bin/sh); CI also runs this under mksh, whose
pdksh lineage is closer to the unit's ksh88 than dash is.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest


SOURCE = (Path(__file__).resolve().parents[1]
          / "modules" / "system-info" / "scripts" / "sysinfo_dump.sh")


class SystemInfoRobustnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.sd = self.root / "sd"
        (self.sd / "bin").mkdir(parents=True)
        (self.sd / "lib").mkdir(parents=True)
        self.mockbin = self.root / "mockbin"
        self.mockbin.mkdir()
        self.screens = self.root / "screens.log"

        # showScreen lives under SDPATH/bin — the script invokes it by path.
        self._write(self.sd / "bin" / "showScreen",
                    '#!/bin/sh\necho "$@" >> "$SHOWSCREEN_CAPTURE"\n')
        (self.sd / "lib" / "running.png").write_text("")
        (self.sd / "lib" / "done.png").write_text("")

        # Trivial mocks for the other heavy commands.
        # ping too: the reachability checks must not reach the network from a test.
        for name in ("qdbc", "sloginfo", "ping"):
            self._write(self.mockbin / name, '#!/bin/sh\necho "%s mock"\n' % name)
        self._pidin()   # default: everything echoes

        self.env = dict(os.environ)
        self.env["PATH"] = str(self.mockbin) + os.pathsep + self.env["PATH"]
        self.env["SHOWSCREEN_CAPTURE"] = str(self.screens)
        # Tiny budgets so the test is fast; production defaults are generous.
        self.env["MMI_CMD_BUDGET"] = "1"
        self.env["MMI_RUN_BUDGET"] = "8"

    def _write(self, path, body):
        path.write_text(body)
        path.chmod(0o755)

    def _pidin(self, fd='echo "fd mock"', info='echo "info mock"'):
        """Install a pidin mock. `fd` is wrapped by run_bounded (per-command
        budget); `info` (section 1) is NOT wrapped, so hanging it exercises
        the global watchdog. Use 'exec sleep N' so the killed pid IS the
        blocked workload (not a shell whose child is orphaned)."""
        self._write(
            self.mockbin / "pidin",
            '#!/bin/sh\ncase "$1" in\n'
            '  fd) %s ;;\n'
            '  info) %s ;;\n'
            '  *) echo "pidin $* mock" ;;\n'
            'esac\n' % (fd, info),
        )

    def _run(self):
        return subprocess.run(
            [os.environ.get("MMI_TEST_SHELL", "/bin/sh"), str(SOURCE), str(self.sd)],
            env=self.env, input="", text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)

    def _screens(self):
        if not self.screens.exists():
            return []
        return [ln for ln in self.screens.read_text().splitlines() if ln.strip()]

    def _report(self):
        hits = list((self.sd / "var" / "sysinfo").glob("sysinfo-*.txt"))
        return hits[0].read_text() if hits else ""

    def _assert_running_then_one_done(self):
        screens = self._screens()
        done = [i for i, ln in enumerate(screens) if "done.png" in ln]
        running = [i for i, ln in enumerate(screens) if "running.png" in ln]
        self.assertEqual(len(done), 1, "done.png must show exactly once: %r" % screens)
        self.assertTrue(running, "running.png must show: %r" % screens)
        self.assertLess(running[0], done[0], "running.png must precede done.png")

    def test_hanging_pidin_fd_is_bounded_per_command_and_completes(self):
        # The #12/#13 failure: pidin fd wedges. exec so the killed pid IS the sleep.
        self._pidin(fd="exec sleep 45")
        start = time.time()
        result = self._run()
        elapsed = time.time() - start
        self.assertEqual(result.returncode, 0)
        # Per-command budget (1s) must bound it — well under the 8s global net.
        self.assertLess(elapsed, int(self.env["MMI_RUN_BUDGET"]),
                        "hang must be caught by the per-command budget, not the global net")
        self._assert_running_then_one_done()
        self.assertIn("End of System Information Report", self._report(),
                      "later sections must still run after a bounded hang")

    def test_normal_run_completes_fast_without_pipe_stall(self):
        # Regression guard for the orphaned-watchdog-sleep pipe stall: a healthy
        # run under a captured pipe must finish well under MMI_RUN_BUDGET.
        start = time.time()
        result = self._run()
        elapsed = time.time() - start
        self.assertEqual(result.returncode, 0)
        self.assertLess(elapsed, int(self.env["MMI_RUN_BUDGET"]) - 2,
                        "normal run must not block for the whole run budget")
        self._assert_running_then_one_done()
        report = self._report()
        self.assertIn("18. EXTENDED PROCESS DUMP", report)
        self.assertIn("19. FULL SYSLOG DUMP", report)
        self.assertIn("End of System Information Report", report)

    def test_runs_on_a_unit_without_sed_or_awk(self):
        # A 3G Basic 9302 has neither (issue #59): with platform.sh sourced,
        # the report must come out whole, with no "sed: not found", and take
        # the train from platform.sh (no sw_trainname.txt on a 3G Basic).
        common = self.sd / "scripts" / "common"
        common.mkdir(parents=True)
        (common / "platform.sh").write_bytes(
            (SOURCE.parents[3] / "core" / "platform.sh").read_bytes())
        self._write(self.mockbin / "sloginfo",
                    '#!/bin/sh\necho "x 5 10000 0 pid 86047: +++ Train TEST_EU_P0029_D1"\n')
        self._write(
            self.mockbin / "pidin",
            '#!/bin/sh\ncase "$1" in\n'
            '  ar) printf "     pid Arguments\\n       1 procnto\\n    4098 /usr/sbin/io-pkt-v4 -d x\\n" ;;\n'
            '  *) echo "pidin $* mock" ;;\n'
            'esac\n')
        tools = self.root / "tools"
        tools.mkdir()
        for d in ("/usr/bin", "/bin", "/usr/sbin", "/sbin"):
            if not os.path.isdir(d):
                continue
            for name in os.listdir(d):
                if name in ("sed", "awk", "gawk", "mawk", "nawk") or os.path.lexists(tools / name):
                    continue
                os.symlink(os.path.join(d, name), tools / name)
        self.env["PATH"] = str(self.mockbin) + os.pathsep + str(tools)
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = self._report()
        self.assertIn("End of System Information Report", report)
        for text in (report, result.stderr):
            self.assertNotRegex(text, r"\b(sed|awk)\b[^\n]*not found")
        self.assertIn("Train: TEST_EU_P0029_D1", report)
        # no <VariantName> (the 9302's srv-starter.cfg has none): says so
        self.assertIn("  srv-starter variant: not set\n", report)
        self.assertIn("/usr/sbin/io-pkt-v4", report)       # programs, not PIDs
        self.assertNotRegex(report, r"(?m)^4098$")
        # section 22: the Wi-Fi files (absent on a host) and the end after it
        self.assertIn("  22. WI-FI AND NETWORK FILES", report)
        self.assertIn("/lib/dll/devnp-mv8688uap.so: absent", report)
        self.assertLess(report.index("22. WI-FI AND NETWORK FILES"),
                        report.index("End of System Information Report"))
        if os.path.isfile("/etc/hosts"):
            self.assertTrue((self.sd / "var" / "backup" / "etc" / "_etc_hosts").is_file())

    def test_global_watchdog_catches_an_unwrapped_hang(self):
        # #12's "unknown stall point": hang a command that is NOT run_bounded
        # (pidin info, section 1). Only the global watchdog can save it.
        self.env["MMI_RUN_BUDGET"] = "3"
        self._pidin(info="exec sleep 45")
        start = time.time()
        result = self._run()
        elapsed = time.time() - start
        # Issue #59: a report cut short is a failure, with where it stopped
        self.assertEqual(result.returncode, 1)
        self.assertGreaterEqual(elapsed, 3, "should run until the global budget")
        self.assertLess(elapsed, 30, "global watchdog must fire and end the run")
        self._assert_running_then_one_done()   # no failed.png on this card
        report = self._report()
        self.assertNotIn("End of System Information Report", report)
        self.assertRegex(report, r"\nINCOMPLETE: stopped in section 1 of 22 \(started at \d+ s\) "
                                 r"after \S+ s \(exit 1[34][37]: stopped by the 3 s run budget\)\n")
        self.assertIn("[system-info] INCOMPLETE: stopped in section 1 of 22", result.stdout)
        # the copy in the data folder has the line too
        copies = list((self.sd / "var" / "sysinfo").glob("*/sysinfo-*.txt"))
        self.assertTrue(copies)
        self.assertIn("INCOMPLETE: stopped in section 1 of 22", copies[0].read_text())

    def test_an_incomplete_report_shows_failed_png(self):
        (self.sd / "lib" / "failed.png").write_text("")
        self.env["MMI_RUN_BUDGET"] = "3"
        self._pidin(info="exec sleep 45")
        result = self._run()
        self.assertEqual(result.returncode, 1)
        screens = self._screens()
        self.assertTrue(screens and "running.png" in screens[0], screens)
        self.assertEqual([s for s in screens if "failed.png" in s or "done.png" in s],
                         [str(self.sd / "lib" / "failed.png")], screens)

    def test_a_whole_report_shows_done_png_and_section_start_times(self):
        (self.sd / "lib" / "failed.png").write_text("")
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self._assert_running_then_one_done()
        report = self._report()
        self.assertNotIn("INCOMPLETE", report)
        self.assertRegex(report, r"  1\. SYSTEM IDENTITY\n  \(started \d+ s into the run\)\n")
        self.assertRegex(report, r"  22\. WI-FI AND NETWORK FILES\n  \(started \d+ s into the run\)\n")

    def test_a_3g_basic_gets_the_half_size_screens(self):
        # its screen shows only the top-left 400x240 (issue #59)
        basic = self.sd / "lib" / "basic"
        basic.mkdir()
        for name in ("running.png", "done.png"):
            (basic / name).write_text("")
        self.env["MMI_VARIANT"] = "MMI3G_BASIC"
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._screens(), [str(basic / "running.png"), str(basic / "done.png")])


if __name__ == "__main__":
    unittest.main()
