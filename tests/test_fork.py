"""Forked simulator processes and three distinct join policies."""

import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files


class ForkTests(unittest.TestCase):
    def check_output(self, body: str, expected: str) -> None:
        _, kernel, output, code = run_text("module tb; " + body + " endmodule", top="tb")
        self.assertEqual(code, 0, str(kernel.diag.items))
        self.assertEqual(output.strip(), expected)

    def test_join_waits_for_all_branches_at_the_maximum_delay(self):
        self.check_output("""
          initial begin
            fork
              #1 $display("A=%0d", $time);
              #2 $display("B=%0d", $time);
            join
            $display("DONE=%0d", $time);
            $finish;
          end
        """, "A=1\nB=2\nDONE=2")

    def test_join_any_resumes_after_first_without_killing_other_children(self):
        self.check_output("""
          initial begin
            fork
              #1 $display("FAST=%0d", $time);
              #3 $display("SLOW=%0d", $time);
            join_any
            $display("ANY=%0d", $time);
            #3 $display("END=%0d", $time);
            $finish;
          end
        """, "FAST=1\nANY=1\nSLOW=3\nEND=4")

    def test_join_none_returns_immediately_and_child_outlives_parent(self):
        self.check_output("""
          initial begin
            fork
              #1 $display("FIRST=%0d", $time);
              #2 $display("SECOND=%0d", $time);
            join_none
            $display("PARENT=%0d", $time);
          end
        """, "PARENT=0\nFIRST=1\nSECOND=2")

    def test_nested_groups_share_outer_variable_and_named_fork(self):
        self.check_output("""
          bit [3:0] value;
          initial begin
            fork : outer
              begin
                fork
                  #1 value = 2;
                  #3 value = 4;
                join_any
                $display("EARLY=%0d", value);
              end
              #2 $display("OTHER=%0d", value);
            join : outer
            #2 $display("LATE=%0d", value);
            $finish;
          end
        """, "EARLY=2\nOTHER=2\nLATE=4")

    def test_empty_fork_and_invalid_terminators(self):
        self.check_output("""
          initial begin
            fork join
            fork join_any
            fork join_none
            $display("EMPTY=%0d", $time);
            $finish;
          end
        """, "EMPTY=0")
        for body in (
            "initial begin fork #1 $finish; end",
            "initial begin fork : x #1 $finish; join : y end",
            "initial begin disable fork; end",
        ):
            with self.subTest(body=body), source_files({"tb.sv": "module tb; " + body + " endmodule"}) as root:
                with self.assertRaises(DiagnosticError):
                    compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))


if __name__ == "__main__":
    unittest.main()
