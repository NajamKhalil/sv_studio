"""Clocked sampled-value and disable-iff subset regressions."""

import unittest

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError


class SampledSVATests(unittest.TestCase):
    def test_disable_iff_suppresses_only_disabled_samples(self):
        source = """module tb;
          bit clk=0, reset=1, data=0;
          assert property (@(posedge clk) disable iff (reset) data);
          initial begin
            #1 clk=1; #1 clk=0;
            reset=0; data=1; #1 clk=1; #1 clk=0;
            data=0; #1 clk=1; #1 $finish;
          end
        endmodule"""
        _, kernel, output, code = run_text(source, top="tb")
        self.assertEqual(code, 0, output)
        self.assertEqual(kernel.assertion_stats["assert"], {"pass": 1, "fail": 1})

    def test_sampled_functions_use_previous_clock_sample(self):
        source = """module tb;
          bit clk=0, data=0;
          assert property (@(posedge clk) ($past(data) === 1'bx) ||
                           ($rose(data) && $changed(data)) ||
                           ($fell(data) && $changed(data)) ||
                           $stable(data));
          assert property (@(posedge clk) $sampled(data) === data);
          initial begin
            #1 clk=1; #1 clk=0;
            data=1; #1 clk=1; #1 clk=0;
            data=0; #1 clk=1; #1 $finish;
          end
        endmodule"""
        _, kernel, output, code = run_text(source, top="tb")
        self.assertEqual(code, 0, output)
        self.assertEqual(kernel.assertion_stats["assert"], {"pass": 6, "fail": 0})

    def test_disable_iff_cancels_pending_implication_between_clocks(self):
        source = """module tb;
          bit clk=0, reset=0, a=1, b=0;
          assert property (@(posedge clk) disable iff(reset) a |=> b);
          initial begin
            #1 clk=1; #1 clk=0; reset=1;
            #1 reset=0; #1 clk=1; #1 $finish;
          end
        endmodule"""
        _, kernel, output, code = run_text(source, top="tb")
        self.assertEqual(code, 0, output)
        self.assertEqual(kernel.assertion_stats["assert"], {"pass": 2, "fail": 0})

    def test_unsupported_sampled_signature_rejected_at_runtime(self):
        source = """module tb;
          bit clk=0, data=1;
          assert property (@(posedge clk) $past(data, 2));
          initial begin #1 clk=1; #1 $finish; end
        endmodule"""
        _, _, output, code = run_text(source, top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("$past supports exactly one", output)


if __name__ == "__main__":
    unittest.main()
