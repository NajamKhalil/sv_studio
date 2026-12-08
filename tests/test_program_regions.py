"""Small program/reactive-region subset, not full IEEE 1800 scheduling."""

import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files


class ProgramRegionTests(unittest.TestCase):
    def check_run(self, text, expected):
        _, kernel, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0, str(kernel.diag.items))
        self.assertEqual(output.strip(), expected)

    def test_program_observes_module_nba_before_reactive_process(self):
        self.check_run("""
          program monitor;
            initial begin $display("OBSERVED=%0d", tb.value); $finish; end
          endprogram
          module tb;
            int value;
            monitor m();
            initial begin value=1; value<=2; end
          endmodule
        """, "OBSERVED=2")

    def test_program_zero_delay_and_renba_are_distinct(self):
        self.check_run("""
          program stimulus;
            initial begin
              tb.value <= 3;
              #0 $display("BEFORE=%0d", tb.value);
              #0 $display("STILL=%0d", tb.value);
              #1 $display("AFTER=%0d", tb.value);
              $finish;
            end
          endprogram
          module tb;
            int value;
            stimulus s();
            initial value=1;
          endmodule
        """, "BEFORE=1\nSTILL=1\nAFTER=3")

    def test_program_resumes_reactive_after_design_nba_on_edge(self):
        self.check_run("""
          program watcher;
            initial begin @(posedge tb.clk); $display("READ=%0d", tb.value); $finish; end
          endprogram
          module tb;
            bit clk;
            int value;
            watcher w();
            always @(posedge clk) value <= 9;
            initial begin #1 clk=1; end
          endmodule
        """, "READ=9")

    def test_unsupported_program_processes_rejected(self):
        with source_files({"tb.sv": """
            program p; always #1 $display("X"); endprogram
            module tb; p x(); endmodule
        """}) as root:
            with self.assertRaises(DiagnosticError):
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        with source_files({"tb.sv": """
            module tb;
              bit clk;
              clocking cb @(posedge clk);
                input clk;
              endclocking
            endmodule
        """}) as root:
            with self.assertRaises(DiagnosticError):
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))


if __name__ == "__main__":
    unittest.main()
