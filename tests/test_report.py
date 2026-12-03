# NOTE: every log/JSON in this file is SYNTHETIC. Phase names and
# numbers are invented for the test fixtures only; they are not
# measurements from a real QNX 8.0 boot. Real-log validation is still
# pending until QEMU boots a genuine QNX 8.0 image — see
# VALIDATION-TODO.md.
"""Tests for bootkit.report (synthetic data only)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bootkit.report import (  # noqa: E402
    EXIT_OK,
    EXIT_REGRESSION,
    compare_to_baseline,
    render_markdown,
)


def _boot(total, phases, complete=True):
    return {
        "total_seconds": total,
        "has_startup_complete": complete,
        "ssh_ready_found": False,
        "total_lines": 10,
        "timestamped_lines": 10,
        "phases": [
            {
                "name": name,
                "start_seconds": start,
                "end_seconds": end,
                "duration_seconds": (end - start) if end is not None else None,
                "start_line": 1,
                "end_line": 5,
                "complete": True,
            }
            for name, start, end in phases
        ],
    }


BASELINE = _boot(10.0, [("ipl", 0.0, 2.0), ("kernel", 2.0, 10.0)])
FASTER = _boot(9.0, [("ipl", 0.0, 1.5), ("kernel", 1.5, 9.0)])
SLOWER = _boot(11.9, [("ipl", 0.0, 2.15), ("kernel", 2.15, 11.9)])
WITHIN_THRESHOLD = _boot(10.5, [("ipl", 0.0, 2.1), ("kernel", 2.1, 10.5)])


class TestCompareToBaseline(unittest.TestCase):
    def test_faster_is_not_a_regression(self):
        comps = compare_to_baseline(BASELINE, FASTER)
        self.assertTrue(all(not c.regressed for c in comps))

    def test_slower_beyond_threshold_regresses(self):
        comps = compare_to_baseline(BASELINE, SLOWER)
        by_name = {c.name: c for c in comps}
        # ipl: 2.0 -> 2.15 is +7.5%, under the default 10% threshold:
        # must NOT regress. (An exact +10.0% fixture is avoided: binary
        # floating point makes 2.2-2.0 slightly over 0.1.)
        self.assertFalse(by_name["ipl"].regressed)
        # kernel: 8.0 -> 9.75 is +21.875%: must regress.
        self.assertTrue(by_name["kernel"].regressed)
        self.assertAlmostEqual(by_name["kernel"].change_ratio, 0.21875)

    def test_within_threshold_is_ok(self):
        comps = compare_to_baseline(BASELINE, WITHIN_THRESHOLD)
        self.assertTrue(all(not c.regressed for c in comps))

    def test_custom_threshold(self):
        comps = compare_to_baseline(BASELINE, SLOWER, threshold=0.30)
        self.assertTrue(all(not c.regressed for c in comps))

    def test_missing_phase_is_not_a_regression(self):
        partial = _boot(10.0, [("ipl", 0.0, 2.0)])
        comps = compare_to_baseline(BASELINE, partial)
        by_name = {c.name: c for c in comps}
        self.assertTrue(by_name["kernel"].missing)
        self.assertFalse(by_name["kernel"].regressed)

    def test_missing_duration_is_not_a_regression(self):
        no_time = _boot(None, [("ipl", None, None), ("kernel", None, None)])
        comps = compare_to_baseline(BASELINE, no_time)
        self.assertTrue(all(c.missing for c in comps))
        self.assertTrue(all(not c.regressed for c in comps))


class TestRenderMarkdown(unittest.TestCase):
    def test_report_marks_regression(self):
        comps = compare_to_baseline(BASELINE, SLOWER)
        md = render_markdown(SLOWER, comparisons=comps)
        self.assertIn("REGRESSION", md)
        self.assertIn("kernel", md)

    def test_report_marks_ok(self):
        comps = compare_to_baseline(BASELINE, FASTER)
        md = render_markdown(FASTER, comparisons=comps)
        self.assertIn("**Overall: OK**", md)

    def test_incomplete_boot_warns(self):
        incomplete = _boot(None, [("ipl", 0.0, 2.0)], complete=False)
        md = render_markdown(incomplete)
        self.assertIn("WARNING", md)
        self.assertIn("NO", md)

    def test_exit_code_semantics_documented(self):
        # The constants themselves are the contract; assert they differ.
        self.assertNotEqual(EXIT_OK, EXIT_REGRESSION)


if __name__ == "__main__":
    unittest.main()
