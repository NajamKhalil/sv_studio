"""Strict SDC clock binding and live observed-period checks."""

import contextlib
import io
import unittest

from svstudio import cli
from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.kernel import Kernel

try:
    from .support import source_files
except ImportError:
    from support import source_files


SOURCE = """`timescale 1ns/1ps
module tb(output logic clk);
  initial begin clk=0; #5 clk=1; #5 clk=0; #5 clk=1; #1 $finish; end
endmodule
"""


class SDCTests(unittest.TestCase):
    def simulate(self, constraint, source=SOURCE):
        with source_files({"tb.sv": source, "clocks.sdc": constraint}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
            stream = io.StringIO()
            kernel = Kernel(compilation.design, options={"sdc_files": [str(root / "clocks.sdc")]},
                            stdout=stream)
            code = kernel.run()
            clocks = list(kernel.sdc_monitor.clocks.values())
        return code, stream.getvalue(), clocks

    def test_matching_period_and_get_ports_binding(self):
        code, output, clocks = self.simulate(
            "create_clock -period 10 -name sysclk [get_ports {clk}]\n")
        self.assertEqual(code, 0)
        self.assertIn("sysclk: CHECKED, 1 periods, 0 violations", output)
        self.assertEqual(clocks[0].period_fs, 10_000_000)
        self.assertEqual(clocks[0].path, "tb.clk")

    def test_mismatch_reports_source_location_and_nonzero_exit(self):
        code, output, _ = self.simulate("create_clock -period 8 [get_nets tb/clk]\n")
        self.assertEqual(code, 1)
        self.assertIn("clocks.sdc:1: SDC clock", output)
        self.assertIn("period 10000000 fs, expected 8000000 fs", output)
        self.assertIn("FAIL", output)

    def test_unknown_transitions_and_short_runs_are_not_reported_checked(self):
        source = SOURCE.replace("#5 clk=0;", "#5 clk=1'bx; #1 clk=0;")
        code, output, clocks = self.simulate("create_clock -period 10 [get_nets clk]", source)
        self.assertEqual(code, 0)
        self.assertIn("UNOBSERVED", output)
        self.assertEqual(clocks[0].periods_checked, 0)
        self.assertGreater(clocks[0].unknown_edges, 0)

    def test_fractional_nanoseconds_and_sub_fs_rejection(self):
        source = SOURCE.replace("1ns/1ps", "1ps/1ps")
        code, _, clocks = self.simulate("create_clock -period 0.01 [get_ports clk]", source)
        self.assertEqual(code, 0)
        self.assertEqual(clocks[0].period_fs, 10_000)
        with self.assertRaisesRegex(ValueError, "femtosecond"):
            self.simulate("create_clock -period 0.0000001 [get_ports clk]")

    def test_unknown_syntax_targets_duplicate_and_bad_period_fail(self):
        for constraint in (
                "set_false_path -from [get_ports clk]",
                "create_clock -period 10 -waveform {0 5} [get_ports clk]",
                "create_clock -period 10 [get_ports missing]",
                "create_clock -period 10 [get_nets missing]",
                "create_clock -period NaN [get_ports clk]",
                "create_clock -period -1 [get_ports clk]",
                "create_clock -period 10 [get_ports clk]\ncreate_clock -period 20 [get_ports clk]",
                "create_clock -period 10 [get_ports clk]; puts hacked"):
            with self.subTest(constraint=constraint), self.assertRaises(ValueError):
                self.simulate(constraint)

    def test_snapshot_retains_constraints_and_runtime_can_replace(self):
        with source_files({"tb.sv": SOURCE,
                           "good.sdc": "create_clock -period 10 [get_ports clk]",
                           "bad.sdc": "create_clock -period 8 [get_ports clk]"}) as root:
            simulator = root / "simv"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.vcs_main([str(root / "tb.sv"), "--sdc",
                                              str(root / "good.sdc"), "-o", str(simulator)]), 0)
            snapshot = str(simulator) + cli.SNAPSHOT_SUFFIX
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.simv_main(snapshot, []), 0)
                self.assertEqual(cli.simv_main(snapshot, ["--sdc", str(root / "bad.sdc")]), 1)
                self.assertEqual(cli.run_main([str(root / "tb.sv"), "--sdc",
                                               str(root / "absent.sdc")]), 1)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.run_main(["unused.sv", "--native", "--sdc", "clocks.sdc"]), 2)
