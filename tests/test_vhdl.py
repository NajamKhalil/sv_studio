"""Executable VHDL concurrent logic and mixed SV/VHDL wiring."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files


GATE = """
library ieee;
use ieee.std_logic_1164.all;
entity logic_gate is
  port (a, b: in std_logic; y: out std_logic);
end entity logic_gate;
architecture rtl of logic_gate is
begin
  y <= a and not b;
end architecture rtl;
"""


class VHDLTests(unittest.TestCase):
    def test_mixed_sv_vhdl_gate(self):
        sv = """module tb;
          logic a, b;
          wire y;
          logic_gate dut(.a(a), .b(b), .y(y));
          initial begin
            a=1; b=0; #1 $display("y=%b", y);
            b=1; #1 $display("y=%b", y); $finish;
          end
        endmodule"""
        with source_files({"tb.sv": sv, "gate.vhd": GATE}) as root:
            import io
            from svstudio.kernel import Kernel
            compilation = compile_sources(CompilationOptions(
                files=[str(root / "tb.sv"), str(root / "gate.vhd")], top="tb"))
            output = io.StringIO()
            code = Kernel(compilation.design, stdout=output).run()
        self.assertEqual(code, 0, output.getvalue())
        self.assertIn("y=1\ny=0", output.getvalue())

    def test_vhdl_top_vector_and_internal_signal(self):
        source = """
        entity invert4 is port (a: in std_logic_vector(3 downto 0);
                                y: out std_logic_vector(3 downto 0));
        end invert4;
        architecture rtl of invert4 is
          signal intermediate: std_logic_vector(3 downto 0);
        begin
          intermediate <= a xor "1010";
          y <= intermediate;
        end rtl;"""
        with source_files({"invert4.vhdl": source}) as root:
            compilation = compile_sources(CompilationOptions(
                files=[str(root / "invert4.vhdl")], top="invert4"))
        self.assertEqual(compilation.design.top.signals["a"].width, 4)
        self.assertEqual(compilation.design.top.signals["y"].width, 4)
        self.assertEqual(len(compilation.design.top.continuous_assigns), 2)

    def test_unsupported_vhdl_fails_source_located(self):
        examples = (
            GATE.replace("y <= a and not b;", "process(a) begin y <= a; end process;"),
            GATE.replace("y <= a and not b;", "y <= a when b = '1' else '0';"),
            GATE.replace("std_logic;", "integer;", 1),
            GATE.replace("y <= a and not b;", "y <= missing;"),
        )
        for text in examples:
            with self.subTest(text=text), source_files({"gate.vhd": text}) as root:
                with self.assertRaises(DiagnosticError) as caught:
                    compile_sources(CompilationOptions(files=[str(root / "gate.vhd")]))
                self.assertIsNotNone(caught.exception.diagnostics[0].location)

    def test_systemc_and_ams_are_not_accepted_as_verilog(self):
        with source_files({"tb.cpp": "SC_MODULE(tb) {};"}) as root:
            with self.assertRaises(DiagnosticError):
                compile_sources(CompilationOptions(files=[str(root / "tb.cpp")]))

    def test_mixed_vcs_simv_snapshot(self):
        sv = """module tb;
          bit a=1, b=0; wire y;
          logic_gate dut(.a(a), .b(b), .y(y));
          initial begin #1 $display("mixed=%b", y); $finish; end
        endmodule"""
        with source_files({"tb.sv": sv, "gate.vhd": GATE}) as root:
            env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            command = [sys.executable, "-m", "svstudio"]
            build = subprocess.run([*command, "vcs", "tb.sv", "gate.vhd",
                                    "-s", "tb", "-o", "simv"], cwd=root, env=env,
                                   capture_output=True, text=True, timeout=20)
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            run = subprocess.run([*command, "simv", "--snapshot",
                                  str(root / "simv.svstudio.json")], cwd=root, env=env,
                                 capture_output=True, text=True, timeout=20)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("mixed=1", run.stdout)


if __name__ == "__main__":
    unittest.main()
