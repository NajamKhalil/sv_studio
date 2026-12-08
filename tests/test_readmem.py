"""$readmemh/$readmemb subset tests."""

import io
import os
import unittest
from pathlib import Path

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.kernel import Kernel


class ReadMemTests(unittest.TestCase):
    def test_readmemh_loads_hex_file(self):
        src = r"""
module tb;
  reg [7:0] mem [0:3];
  initial begin
    $readmemh("mem.hex", mem);
    $display("m0=%0h m1=%0h m2=%0h m3=%0h", mem[0], mem[1], mem[2], mem[3]);
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": src, "mem.hex": "0a\n1b\n2c\n3d\n"}) as root:
            design = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb")).design
            out = io.StringIO()
            k = Kernel(design, stdout=out)
            old = Path.cwd()
            try:
                import os
                os.chdir(root)
                rc = k.run()
            finally:
                os.chdir(old)
        self.assertEqual(rc, 0)
        self.assertIn("m0=a m1=1b m2=2c m3=3d", out.getvalue())

    def test_readmemb_loads_binary_with_address(self):
        src = r"""
module tb;
  reg [3:0] mem [0:3];
  initial begin
    $readmemb("mem.bin", mem);
    $display("m0=%b m2=%b m3=%b", mem[0], mem[2], mem[3]);
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": src, "mem.bin": "0001\n0010\n@2\n1010\n1011\n"}) as root:
            design = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb")).design
            out = io.StringIO()
            k = Kernel(design, stdout=out)
            old = Path.cwd()
            try:
                import os
                os.chdir(root)
                rc = k.run()
            finally:
                os.chdir(old)
        self.assertEqual(rc, 0)
        # mem[0]=0001, mem[1] unchanged by @2 then 1010 writes to 2, 1011 to 3
        self.assertIn("m0=0001 m2=1010 m3=1011", out.getvalue())

    def test_missing_file_diagnosed(self):
        src = r"""
module tb;
  reg [7:0] mem [0:1];
  initial begin
    $readmemh("nope.hex", mem);
    $finish;
  end
endmodule
"""
        _, kernel, output, code = run_text(src, top="tb")
        self.assertNotEqual(code, 0)
        messages = output + "\n" + "\n".join(str(i) for i in kernel.diag.items)
        self.assertIn("readmemh", messages.lower())
        self.assertIn("cannot read", messages.lower())

    def test_readmemh_bad_target_diagnosed(self):
        src = r"""
module tb;
  reg [7:0] x;
  initial begin
    $readmemh("mem.hex", x);
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": src, "mem.hex": "00\n"}) as root:
            design = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb")).design
            out = io.StringIO()
            k = Kernel(design, stdout=out)
            old = Path.cwd()
            try:
                import os
                os.chdir(root)
                rc = k.run()
            finally:
                os.chdir(old)
            messages = out.getvalue() + "\n" + "\n".join(str(i) for i in k.diag.items)
        self.assertNotEqual(rc, 0)
        self.assertIn("memory", messages.lower())


if __name__ == "__main__":
    unittest.main()
