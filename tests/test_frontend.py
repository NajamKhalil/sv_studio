"""Tests for preprocessing, lexing and parsing."""

import unittest

from svstudio import ast as A
from svstudio.diagnostics import DiagnosticBag
from svstudio.lexer import Lexer
from svstudio.parser import Parser
from svstudio.preprocessor import Preprocessor

from support import source_files


class FrontendTests(unittest.TestCase):
    def test_macro_expansion_and_conditionals(self):
        text = """\
`define WIDTH 4
`ifdef WIDTH
module m #(parameter W = `WIDTH) ();
endmodule
`else
module wrong; endmodule
`endif
"""
        processed = Preprocessor().process_text(text, "macros.sv")
        self.assertIn("parameter W = 4", processed.text)
        self.assertNotIn("module wrong", processed.text)

    def test_include_directive(self):
        with source_files(
            {
                "defs.svh": "`define N 3\n",
                "top.sv": '`include "defs.svh"\nmodule m; localparam integer K = `N; endmodule\n',
            }
        ) as root:
            processed = Preprocessor(include_dirs=[str(root)]).process(root / "top.sv")
            self.assertIn("K = 3", processed.text)

    def test_lexer_reports_source_location(self):
        diag = DiagnosticBag()
        tokens = Lexer('module m; initial $display("oops); endmodule', "bad.sv", diag).tokenize()
        self.assertTrue(diag.has_errors())
        self.assertEqual(diag.errors[0].location.line, 1)
        self.assertTrue(any(token.text == "module" for token in tokens))

    def test_parser_builds_module_ast(self):
        source = """\
module m #(parameter WIDTH = 2) (input logic clk, output logic [WIDTH-1:0] q);
  always_ff @(posedge clk) q <= 2'b01;
endmodule
"""
        diag = DiagnosticBag()
        tokens = Lexer(source, "m.sv", diag).tokenize()
        parsed = Parser(tokens, diag).parse_source("m.sv")
        self.assertFalse(diag.has_errors(), [str(item.format()) for item in diag.items])
        self.assertEqual(len(parsed.modules), 1)
        module = parsed.modules[0]
        self.assertEqual(module.name, "m")
        self.assertEqual(module.params[0].name, "WIDTH")
        self.assertEqual([port.name for port in module.ports], ["clk", "q"])
        self.assertIsInstance(module.items[0], A.ProceduralBlock)
        self.assertEqual(module.items[0].kind, "always_ff")

    def test_system_task_without_parentheses_is_a_call(self):
        diag = DiagnosticBag()
        tokens = Lexer("module m; initial $finish; endmodule", "m.sv", diag).tokenize()
        parsed = Parser(tokens, diag).parse_source("m.sv")
        block = parsed.modules[0].items[0]
        self.assertIsInstance(block.body, A.ExprStmt)
        self.assertIsInstance(block.body.expr, A.Call)
        self.assertEqual(block.body.expr.name, "$finish")


if __name__ == "__main__":
    unittest.main()
