"""Specify timing-check subset; path/SDF/pulse constructs stay rejected."""

import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.cli import CliError, parse_options
from svstudio.diagnostics import DiagnosticError

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files


class TimingTests(unittest.TestCase):
    def test_setup_violation_and_pass_at_exact_boundary(self):
        text = """
          module tb;
            bit data, clk;
            specify $setup(data, posedge clk, 3); endspecify
            initial begin #2 data=1; #2 clk=1; #2 clk=0;
                          #1 data=0; #3 clk=1; #1 $finish; end
          endmodule
        """
        _, kernel, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0, str(kernel.diag.items))
        self.assertEqual(output.count("$setup timing violation"), 1)
        self.assertEqual(len(kernel.diag.warnings), 1)
        self.assertIsNotNone(kernel.diag.warnings[0].location)

    def test_hold_violation_and_no_warning_at_boundary(self):
        text = """
          module tb;
            bit data, clk;
            specify $hold(posedge clk, data, 3); endspecify
            initial begin #2 clk=1; #1 data=1; #3 data=0; $finish; end
          endmodule
        """
        _, kernel, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0, str(kernel.diag.items))
        self.assertEqual(output.count("$hold timing violation"), 1)

    def test_multiple_checks_keep_separate_state_and_negedge(self):
        text = """
          module tb;
            bit data, clk = 1;
            specify
              $setup(data, negedge clk, 2);
              $hold(negedge clk, data, 2);
            endspecify
            initial begin #1 data=1; #1 clk=0; #1 data=0; #1 $finish; end
          endmodule
        """
        _, kernel, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0, str(kernel.diag.items))
        self.assertEqual(output.count("$setup timing violation"), 1)
        self.assertEqual(output.count("$hold timing violation"), 1)
        self.assertEqual(len(kernel.diag.warnings), 2)

    def test_missing_signal_and_unsupported_specify_path_rejected(self):
        for text in (
            "module tb; bit clk; specify $setup(missing, posedge clk, 2); endspecify endmodule",
            "module tb(input a, output y); specify (a => y) = 2; endspecify endmodule",
            "module tb; bit d, c; specify $setuphold(posedge c,d,1,1); endspecify endmodule",
        ):
            with self.subTest(text=text), source_files({"tb.sv": text}) as root:
                with self.assertRaises(DiagnosticError):
                    compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))

    def test_sdf_annotation_fails_instead_of_no_op(self):
        _, kernel, output, code = run_text(
            'module tb; initial $sdf_annotate("timing.sdf"); endmodule', top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("unsupported system task/function $sdf_annotate", output)
        for option in ("+sdf_verbose", "+sdf_nocheck_celltype", "+pulse_e", "+pulse_r"):
            with self.subTest(option=option), self.assertRaises(CliError):
                parse_options(["run", "tb.sv", option])


if __name__ == "__main__":
    unittest.main()
