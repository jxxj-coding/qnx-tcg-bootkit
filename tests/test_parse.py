# NOTE: every log in this file is SYNTHETIC, built only from log lines
# that are documented to exist ("Startup complete" and the
# "QNX noname 8.0.0 ... x86pc x86_64" kernel banner) plus generic
# seconds-since-boot timestamp prefixes. Real-log validation is still
# pending until QEMU boots a genuine QNX 8.0 image — see
# VALIDATION-TODO.md. Do not treat passing tests here as proof against
# real QNX output.
"""Tests for bootkit.parse (synthetic logs only)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bootkit.parse import parse_log  # noqa: E402

SYNTHETIC_LOG = """\
[ 0.000] QNX noname 8.0.0 Release 2026-01-01 00:00:00Z x86pc x86_64
[ 0.420] some driver loading
[ 1.050] Startup complete
"""

SYNTHETIC_LOG_PLAIN_TS = """\
0.000 QNX noname 8.0.0 Release 2026-01-01 00:00:00Z x86pc x86_64
0.900 Startup complete
"""

SYNTHETIC_LOG_NO_TS = """\
QNX noname 8.0.0 Release 2026-01-01 00:00:00Z x86pc x86_64
Startup complete
"""

SYNTHETIC_LOG_NO_BANNER = """\
[ 0.000] early line
[ 0.300] Startup complete
"""


class TestParseSynthetic(unittest.TestCase):
    def test_bracket_timestamps_and_phases(self):
        boot = parse_log(SYNTHETIC_LOG)
        self.assertTrue(boot.has_startup_complete)
        self.assertEqual(boot.total_lines, 3)
        self.assertEqual(boot.timestamped_lines, 3)
        self.assertAlmostEqual(boot.total_seconds, 1.050, places=3)

        ipl = boot.phase("ipl")
        self.assertIsNotNone(ipl)
        self.assertTrue(ipl.complete)
        self.assertAlmostEqual(ipl.duration_seconds, 0.0, places=3)

        kernel = boot.phase("kernel")
        self.assertIsNotNone(kernel)
        self.assertTrue(kernel.complete)
        self.assertAlmostEqual(kernel.duration_seconds, 1.050, places=3)

    def test_plain_timestamps(self):
        boot = parse_log(SYNTHETIC_LOG_PLAIN_TS)
        self.assertTrue(boot.has_startup_complete)
        self.assertAlmostEqual(boot.total_seconds, 0.900, places=3)

    def test_no_timestamps_falls_back_to_line_order(self):
        boot = parse_log(SYNTHETIC_LOG_NO_TS)
        self.assertTrue(boot.has_startup_complete)
        self.assertIsNone(boot.total_seconds)
        kernel = boot.phase("kernel")
        self.assertIsNotNone(kernel)
        self.assertIsNone(kernel.duration_seconds)
        self.assertTrue(kernel.complete)

    def test_missing_kernel_banner_still_finds_startup(self):
        boot = parse_log(SYNTHETIC_LOG_NO_BANNER)
        self.assertTrue(boot.has_startup_complete)
        self.assertIsNone(boot.phase("kernel"))
        self.assertAlmostEqual(boot.total_seconds, 0.300, places=3)

    def test_no_startup_complete(self):
        boot = parse_log("[ 0.000] QNX noname 8.0.0 x86pc x86_64\n")
        self.assertFalse(boot.has_startup_complete)
        self.assertIsNone(boot.total_seconds)
        kernel = boot.phase("kernel")
        self.assertIsNotNone(kernel)
        self.assertFalse(kernel.complete)

    def test_ssh_ready_pattern_is_opt_in(self):
        log = SYNTHETIC_LOG + "[ 1.400] sshd started, listening on port 22\n"
        boot_default = parse_log(log)
        self.assertFalse(boot_default.ssh_ready_found)
        self.assertIsNone(boot_default.phase("post_startup"))

        boot_with = parse_log(log, ssh_ready_pattern=r"sshd started")
        self.assertTrue(boot_with.ssh_ready_found)
        post = boot_with.phase("post_startup")
        self.assertIsNotNone(post)
        self.assertAlmostEqual(post.duration_seconds, 0.350, places=3)

    def test_empty_log(self):
        boot = parse_log("")
        self.assertFalse(boot.has_startup_complete)
        self.assertEqual(boot.phases, [])
        self.assertIsNone(boot.total_seconds)


if __name__ == "__main__":
    unittest.main()
