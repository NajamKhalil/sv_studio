"""End-to-end golden regression tests for the simulator."""

from __future__ import annotations

import io
import os
import unittest
from contextlib import contextmanager
from pathlib import Path

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.kernel import Kernel

try:
    from .regression_cases import CASES
    from .support import run_text, source_files
except ImportError:  # `unittest discover -s tests` loads modules top-level.
    from regression_cases import CASES
    from support import run_text, source_files


@contextmanager
def working_directory(path: Path):
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


class GoldenRegressionTests(unittest.TestCase):
    def test_golden_cases(self):
        for case in CASES:
            with self.subTest(case=case.name):
                _, kernel, output, code = run_text(
                    case.source,
                    kernel_options=case.kernel_options,
                    **case.compile_options,
                )
                self.assertEqual(code, case.expect_exit, output)
                self.assertEqual(output.strip(), case.expected)
                errors = [item.format() for item in kernel.diag.items if item.severity == "error"]
                self.assertEqual(errors, [])
                if case.assertion_stats is not None:
                    self.assertEqual(kernel.assertion_stats, case.assertion_stats)

    def test_file_tasks_write_and_close_output(self):
        source = r"""
module tb;
  integer fd;
  initial begin
    fd = $fopen("regression_out.txt", "w");
    $fdisplay(fd, "v=%0d", 5);
    $fwrite(fd, "tail");
    $fclose(fd);
    $display("fd=%0d", fd);
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": source}) as root:
            with working_directory(root):
                compilation = compile_sources(
                    CompilationOptions(files=[str(root / "tb.sv")], top="tb")
                )
                output = io.StringIO()
                kernel = Kernel(compilation.design, stdout=output)
                self.assertEqual(kernel.run(), 0)
                self.assertEqual(output.getvalue().strip(), "fd=32")
                self.assertEqual(
                    (root / "regression_out.txt").read_text(encoding="utf-8"),
                    "v=5\ntail",
                )

    def test_dump_tasks_create_vcd(self):
        source = r"""
module tb;
  logic [3:0] x;
  initial begin
    $dumpfile("dump_tasks.vcd");
    $dumpvars;
    x = 1;
    #1 x = 2;
    #1 $dumpoff;
    #1 $dumpon;
    #1 $finish;
  end
endmodule
"""
        with source_files({"tb.sv": source}) as root:
            with working_directory(root):
                compilation = compile_sources(
                    CompilationOptions(files=[str(root / "tb.sv")], top="tb")
                )
                Kernel(compilation.design, stdout=io.StringIO()).run()
                vcd = root / "dump_tasks.vcd"
                self.assertTrue(vcd.exists())
                text = vcd.read_text(encoding="utf-8")
                self.assertIn("$date", text)
                self.assertIn("$var reg 4", text)
                self.assertIn("b0010 n0", text)
                self.assertIn("bxxxx n0", text)


if __name__ == "__main__":
    unittest.main()
