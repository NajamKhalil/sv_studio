import unittest

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files

from svstudio.cli import CliError, parse_options
from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError


class ForeignInterfaceTests(unittest.TestCase):
    def test_pvalue_param_override(self):
        cfg = parse_options(["run", "tb.sv", "-pvalue+P=9+Q=2"])
        self.assertEqual(cfg.params, {"P": 9, "Q": 2})

    def test_p_table_file_conflict_is_explicit(self):
        with self.assertRaises(CliError) as ctx:
            parse_options(["run", "tb.sv", "-P", "pli.tab"])
        self.assertIn("pli", str(ctx.exception).lower())

    def test_dpi_import_diagnosed(self):
        text = 'module tb; import "DPI-C" function int c_add(int a, int b); endmodule'
        with source_files({"tb.sv": text}) as root:
            with self.assertRaises(DiagnosticError) as ctx:
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        self.assertIn("dpi", str(ctx.exception).lower())

    def test_dpi_export_diagnosed(self):
        text = 'module tb; export "DPI-C" function sv_add; function int sv_add(int a, int b); return a+b; endfunction endmodule'
        with source_files({"tb.sv": text}) as root:
            with self.assertRaises(DiagnosticError) as ctx:
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        self.assertIn("dpi", str(ctx.exception).lower())


if __name__ == "__main__":
    unittest.main()
