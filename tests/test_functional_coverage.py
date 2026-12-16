"""Coverpoint and cross sampling produces measured bin hits."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError

try:
    from .support import source_files
except ImportError:
    from support import source_files


SOURCE = """module tb;
  bit clk=0, a=0, b=0;
  covergroup cg @(posedge clk);
    pa: coverpoint a { bins low = {0}; bins high = {1}; }
    pb: coverpoint b { bins low = {0}; bins high = {1}; }
    ab: cross pa, pb;
  endgroup
  cg c = new;
  initial begin
    #1 clk=1; #1 clk=0;
    a=1; #1 clk=1; #1 clk=0;
    b=1; #1 clk=1; #1 $finish;
  end
endmodule
"""


def invoke(root, *args):
    return subprocess.run([sys.executable, "-m", "svstudio", *args], cwd=root,
                          env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1])),
                          capture_output=True, text=True, timeout=20)


class FunctionalCoverageTests(unittest.TestCase):
    def test_clocked_bins_and_cross_counts(self):
        with source_files({"tb.sv": SOURCE}) as root:
            result = invoke(root, "run", "tb.sv", "-s", "tb")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = json.loads((root / "functional_coverage.svstudio.json").read_text())
        group = data["groups"]["tb.c"]
        self.assertEqual(group["points"]["pa"], {"low": 1, "high": 2})
        self.assertEqual(group["points"]["pb"], {"low": 2, "high": 1})
        self.assertEqual(group["crosses"]["ab"],
                         {"low,low": 1, "low,high": 0,
                          "high,low": 1, "high,high": 1})

    def test_explicit_sample_and_snapshot(self):
        source = """module tb;
          bit a=0;
          covergroup cg;
            coverpoint a { bins zero = {0}; bins one = {1}; }
          endgroup
          cg c = new();
          initial begin c.sample(); a=1; c.sample(); c.sample(); $finish; end
        endmodule"""
        with source_files({"tb.sv": source}) as root:
            build = invoke(root, "vcs", "tb.sv", "-s", "tb", "-o", "simv")
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            run = invoke(root, "simv", "--snapshot", str(root / "simv.svstudio.json"))
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            data = json.loads((root / "functional_coverage.svstudio.json").read_text())
        self.assertEqual(data["groups"]["tb.c"]["points"]["a"],
                         {"zero": 1, "one": 2})

    def test_unsupported_bin_and_cross_syntax_rejected(self):
        for item in ("coverpoint a { bins all[] = {[0:1]}; }",
                     "coverpoint a { bins illegal = {x}; }",
                     "cross a, missing;",
                     "coverpoint a;",
                     "coverpoint a { illegal_bins fail = {0}; }"):
            with self.subTest(item=item), source_files({
                    "tb.sv": f"module tb; bit a; covergroup cg; {item} endgroup cg c = new; endmodule"
                    }) as root:
                with self.assertRaises(DiagnosticError):
                    compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))


if __name__ == "__main__":
    unittest.main()
