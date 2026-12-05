"""Tests for preprocessing, lexing and parsing."""

import unittest

from svstudio import ast as A
from svstudio.diagnostics import DiagnosticBag
from svstudio.lexer import Lexer
from svstudio.parser import Parser
from svstudio.preprocessor import Preprocessor

try:
    from .support import run_text, source_files
except ImportError:  # `unittest discover -s tests` loads modules top-level.
    from support import run_text, source_files


class FrontendTests(unittest.TestCase):
    def test_function_macro_compiles_and_runs_with_trailing_statements(self):
        _, _, output, code = run_text('''`define ADD(a,b) ((a)+(b))
module tb;
initial begin
  $display("sum=%0d", `ADD(`ADD(1,2),4)); $finish;
end
endmodule
''')
        self.assertEqual(code, 0, output)
        self.assertEqual(output.strip(), "sum=7")

    def test_macro_nested_arguments_preserve_trailing_source(self):
        diag = DiagnosticBag()
        source = '''`define PICK(a,b) a + b
module m; initial x = `PICK(f(1,2), {3,4}) + 9; endmodule
'''
        result = Preprocessor(diag=diag).process_text(source, "nested.sv")
        self.assertFalse(diag.has_errors())
        self.assertIn("x = f(1,2) + {3,4} + 9; endmodule", result.text)

    def test_macro_strings_and_simultaneous_substitution(self):
        source = '''`define PAIR(a,b) a b "a"
`PAIR(b,"comma,paren)")
`define CONST (3 + 4)
`CONST
'''
        result = Preprocessor().process_text(source, "strings.sv")
        self.assertIn('b "comma,paren)" "a"', result.text)
        self.assertIn("(3 + 4)", result.text)

    def test_macro_invalid_calls_are_source_located(self):
        for call in ("`F(1)", "`F(1,2", "`F"):
            with self.subTest(call=call):
                diag = DiagnosticBag()
                Preprocessor(diag=diag).process_text("`define F(a,b) a+b\n" + call, "bad.sv")
                self.assertTrue(diag.has_errors())
                self.assertEqual(diag.errors[0].location.file, "bad.sv")
                self.assertEqual(diag.errors[0].location.line, 2)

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

    def test_based_hex_and_ternary_tokens(self):
        diag = DiagnosticBag()
        tokens = Lexer("8'h3a 1?7:8", "literal.sv", diag).tokenize()
        self.assertFalse(diag.has_errors(), [str(item.format()) for item in diag.items])
        self.assertEqual([(t.kind, t.text) for t in tokens[:-1]], [
            ("number", "8'h3a"),
            ("number", "1"),
            ("symbol", "?"),
            ("number", "7"),
            ("symbol", ":"),
            ("number", "8"),
        ])

    def test_for_step_without_semicolon(self):
        source = "module m; integer i; initial for (i = 0; i < 2; i = i + 1) $finish; endmodule"
        diag = DiagnosticBag()
        parsed = Parser(Lexer(source, "m.sv", diag).tokenize(), diag).parse_source("m.sv")
        self.assertFalse(diag.has_errors(), [str(item.format()) for item in diag.items])
        block = parsed.modules[0].items[1]
        self.assertIsInstance(block.body, A.ForStmt)
        self.assertIsInstance(block.body.step, A.Assign)

    def test_function_and_task_bodies(self):
        source = """\
module m;
  function automatic integer twice(input integer x);
    twice = x * 2;
  endfunction
  task automatic show(input integer x);
    $display("%0d", x);
  endtask
endmodule
"""
        diag = DiagnosticBag()
        parsed = Parser(Lexer(source, "m.sv", diag).tokenize(), diag).parse_source("m.sv")
        self.assertFalse(diag.has_errors(), [str(item.format()) for item in diag.items])
        function, task = parsed.modules[0].items[0], parsed.modules[0].items[1]
        self.assertIsInstance(function, A.FunctionDecl)
        self.assertTrue(function.automatic)
        self.assertEqual(function.args[0].direction, "input")
        self.assertIsInstance(function.body, A.Block)
        self.assertIsInstance(task, A.TaskDecl)
        self.assertIsInstance(task.body, A.Block)


if __name__ == "__main__":
    unittest.main()
