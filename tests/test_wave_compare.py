"""Waveform comparison regressions (native VCD subset)."""

import io
import unittest
from contextlib import redirect_stdout

from svstudio.cli import main
from svstudio.waveform import compare_wave_databases, read_vcd

try:
    from .support import source_files
except ImportError:
    from support import source_files


def _vcd(changes_a, changes_b):
    # simple 1-bit signals a,b with given (time, value) lists
    lines = ["$timescale 1ns $end", "$scope module tb $end",
             "$var wire 1 ! a $end", "$var wire 1 \" b $end",
             "$upscope $end", "$enddefinitions $end", "$dumpvars"]
    # merge by time
    events = {}
    for t, v in changes_a:
        events.setdefault(t, {})['!'] = v
    for t, v in changes_b:
        events.setdefault(t, {})['"'] = v
    for t in sorted(events):
        lines.append(f"#{t}")
        for ident, v in events[t].items():
            lines.append(f"{v}{ident}")
    lines.append("$end")
    return "\n".join(lines)


class WaveCompareTests(unittest.TestCase):
    def test_compare_detects_difference_and_reports(self):
        ref = _vcd([(0, '0'), (5, '1'), (10, '0')], [(0, '0')])
        act = _vcd([(0, '0'), (5, '0'), (10, '0')], [(0, '0')])
        with source_files({"ref.vcd": ref, "act.vcd": act}) as root:
            report = compare_wave_databases(read_vcd(root / "ref.vcd"), read_vcd(root / "act.vcd"),
                                            ref_path="ref.vcd", actual_path="act.vcd")
        self.assertFalse(report.ok)
        self.assertEqual(report.compared, ["tb.a", "tb.b"])
        self.assertEqual([(d.time, d.signal, d.ref, d.actual) for d in report.differences],
                         [(5, "tb.a", "1", "0")])

    def test_compare_match_and_missing_signal(self):
        ref = _vcd([(0, '0'), (5, '1')], [(0, '1')])
        act = _vcd([(0, '0'), (5, '1')], [(0, '1')])
        with source_files({"ref.vcd": ref, "act.vcd": act}) as root:
            report = compare_wave_databases(read_vcd(root / "ref.vcd"), read_vcd(root / "act.vcd"),
                                            signals=["tb.a"])
            self.assertTrue(report.ok)
            # missing signal reported
            report2 = compare_wave_databases(read_vcd(root / "ref.vcd"), read_vcd(root / "act.vcd"),
                                             signals=["tb.a", "tb.missing"])
        self.assertIn("tb.missing", report2.missing_in_ref)
        self.assertIn("tb.missing", report2.missing_in_actual)

    def test_cli_wave_compare_exit_codes(self):
        ref = _vcd([(0, '0'), (5, '1')], [(0, '0')])
        act = _vcd([(0, '0'), (5, '0')], [(0, '0')])
        with source_files({"ref.vcd": ref, "act.vcd": act}) as root:
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["wave-compare", str(root / "ref.vcd"), str(root / "act.vcd")])
            self.assertEqual(code, 1)
            self.assertIn("DIFFERENT", out.getvalue())
            self.assertIn("@5 tb.a", out.getvalue())
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["wave-compare", str(root / "ref.vcd"), str(root / "ref.vcd")])
            self.assertEqual(code, 0)
            self.assertIn("MATCH", out.getvalue())


if __name__ == "__main__":
    unittest.main()
