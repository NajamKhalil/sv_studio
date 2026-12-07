"""Verified constant-only packages and file-local compilation-unit imports."""

import io
import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError
from svstudio.kernel import Kernel

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files


class PackageTests(unittest.TestCase):
    def test_audit_import_and_qualified_reference(self):
        source = """package p; parameter N=7; endpackage
                    module tb; import p::*; localparam X=p::N+1;
                    initial begin $display("N=%0d X=%0d",N,X); $finish; end endmodule"""
        _, _, output, code = run_text(source, top="tb")
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), "N=7 X=8")

    def test_cross_file_package_and_unit_import_isolation(self):
        with source_files({
            "pkg.sv": "package p; parameter N=4, M=N+3; endpackage",
            "a.sv": "import p::M; module tb; initial begin $display(\"%0d\",M); $finish; end endmodule",
            "b.sv": "module other; localparam X=p::N; endmodule",
        }) as root:
            compilation = compile_sources(CompilationOptions(
                files=[str(root / name) for name in ("pkg.sv", "a.sv", "b.sv")], top="tb"))
            output = io.StringIO()
            self.assertEqual(Kernel(compilation.design, stdout=output).run(), 0)
            self.assertEqual(output.getvalue().strip(), "7")
            other = next(instance for instance in compilation.design.instances if instance.name == "tb")
            self.assertNotIn("N", other.imported_values)
        with source_files({
            "a.sv": "import p::N; module a; endmodule",
            "b.sv": "package p; parameter N=4; endpackage module tb; initial begin $display(\"%0d\",N); $finish; end endmodule",
        }) as root:
            compilation = compile_sources(CompilationOptions(
                files=[str(root / "a.sv"), str(root / "b.sv")], top="tb"))
            self.assertNotIn("N", compilation.design.top.imported_values)

    def test_missing_package_member_and_unsupported_item_fail(self):
        for source in (
            "module tb; import absent::*; endmodule",
            "package p; parameter N=1; endpackage module tb; import p::BAD; endmodule",
            "package p; parameter N=1; endpackage module tb; localparam X=p::BAD; endmodule",
            "package p; function int f(); endfunction endpackage module tb; endmodule",
        ):
            with self.subTest(source=source), source_files({"tb.sv": source}) as root:
                with self.assertRaises(DiagnosticError):
                    compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))


if __name__ == "__main__":
    unittest.main()
