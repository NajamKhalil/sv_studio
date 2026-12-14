"""Protected-source rejection must fail closed, never silently compile a stub."""

import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError

try:
    from .support import source_files
except ImportError:
    from support import source_files


class ProtectedIPTests(unittest.TestCase):
    def test_active_protected_verilog_block_rejected(self):
        source = """module secret(output wire y);
`pragma protect begin_protected
`pragma protect version=1
`pragma protect key_keyowner="Synopsys", key_method="rsa"
`pragma protect data_method="aes128-cbc"
`pragma protect data_block
U0VDUkVU
`pragma protect end_protected
endmodule
"""
        with source_files({"secret.sv": source}) as root:
            with self.assertRaises(DiagnosticError) as caught:
                compile_sources(CompilationOptions(files=[str(root / "secret.sv")],
                                                   top="secret"))
        diagnostic = caught.exception.diagnostics[0]
        self.assertEqual(diagnostic.location.line, 2)
        self.assertIn("IEEE 1735", diagnostic.message)

    def test_protected_include_is_rejected_at_original_location(self):
        with source_files({
            "tb.sv": '`include "encrypted.svh"\nmodule tb; endmodule\n',
            "encrypted.svh": "`pragma protect begin_protected\n`pragma protect data_block\nAA==\n",
        }) as root:
            with self.assertRaises(DiagnosticError) as caught:
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        self.assertTrue(caught.exception.diagnostics[0].location.file.endswith("encrypted.svh"))

    def test_inactive_and_commented_pragma_does_not_reject(self):
        source = """// `pragma protect data_block
`ifdef MISSING
`pragma protect begin_protected
`endif
module tb; initial $finish; endmodule
"""
        with source_files({"tb.sv": source}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        self.assertEqual(compilation.design.top.name, "tb")

    def test_vhdl_protect_is_diagnosed(self):
        source = """entity tb is port(a: in std_logic; y: out std_logic); end tb;
architecture rtl of tb is begin
`protect begin_protected
`protect data_block
AA==
`protect end_protected
end rtl;
"""
        with source_files({"tb.vhd": source}) as root:
            with self.assertRaises(DiagnosticError) as caught:
                compile_sources(CompilationOptions(files=[str(root / "tb.vhd")], top="tb"))
        self.assertEqual(caught.exception.diagnostics[0].location.line, 3)
        self.assertIn("IEEE 1735", caught.exception.diagnostics[0].message)


if __name__ == "__main__":
    unittest.main()
