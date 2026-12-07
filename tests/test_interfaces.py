"""Native simulator interface-instance subset and explicit unsupported syntax."""

import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files


class InterfaceTests(unittest.TestCase):
    def test_audit_instance_hierarchical_signal(self):
        text = """interface bus_if; logic a; endinterface
                  module tb; bus_if b(); initial begin
                    b.a=1; $display("a=%b", b.a); $finish;
                  end endmodule"""
        compilation, _, output, code = run_text(text)
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), "a=1")
        self.assertEqual(compilation.design.top.module.name, "tb")
        self.assertEqual(compilation.design.signal_by_path("tb.b.a").value.text, "1")

    def test_interface_process_and_module_observe_shared_signal(self):
        text = """interface bus_if;
                    logic a;
                    initial begin a=0; #1 a=1; end
                  endinterface
                  module tb;
                    bus_if b();
                    initial begin #2 $display("seen=%b",b.a); $finish; end
                  endmodule"""
        _, _, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), "seen=1")

    def test_modport_virtual_and_interface_top_are_rejected(self):
        for text in (
            "interface bus_if; logic a; modport m(input a); endinterface module tb; bus_if b(); endmodule",
            "interface bus_if; logic a; endinterface module tb; virtual bus_if b; endmodule",
            "interface bus_if; logic a; endinterface",
        ):
            with self.subTest(text=text), source_files({"tb.sv": text}) as root:
                with self.assertRaises(DiagnosticError):
                    compile_sources(CompilationOptions(files=[str(root / "tb.sv")]))


if __name__ == "__main__":
    unittest.main()
