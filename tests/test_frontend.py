"""Tests for preprocessing, lexing and parsing."""

import unittest

from svstudio import ast as A
from svstudio.diagnostics import DiagnosticBag
from svstudio.diagnostics import DiagnosticError
from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.lexer import Lexer
from svstudio.parser import Parser
from svstudio.preprocessor import Preprocessor

try:
    from .support import run_text, source_files
except ImportError:  # `unittest discover -s tests` loads modules top-level.
    from support import run_text, source_files


class FrontendTests(unittest.TestCase):
    def test_implicit_wire_and_tri_simulate(self):
        compilation, _, output, code = run_text('''`default_nettype tri
module tb;
assign inferred = 1'b1;
initial begin #1; $display("%b", inferred); $finish; end
endmodule
''')
        self.assertEqual(code, 0, output)
        self.assertEqual(output.strip(), "1")
        self.assertEqual(compilation.design.top.signals["inferred"].kind, "tri")
        self.assertEqual(compilation.design.top.signals["inferred"].width, 1)

    def test_default_nettype_none_diagnostics(self):
        cases = (
            "assign typo = 1;",
            "buf gate(typo, 1'b1);",
            "child u(typo);",
        )
        for item in cases:
            with self.subTest(item=item), self.assertRaises(DiagnosticError) as caught:
                run_text("`default_nettype none\nmodule tb;\n" + item +
                         "\nendmodule\nmodule child(input wire a); endmodule\n", top="tb")
            error = caught.exception
            self.assertIn("implicit net 'typo'", str(error))

    def test_resetall_is_not_retroactive_and_preserves_macros(self):
        compilation, _, output, code = run_text('''`define VALUE 1
`default_nettype none
module tb;
wire explicit_net;
assign explicit_net = `VALUE;
`resetall
assign inferred = explicit_net;
initial begin #1; $display("%b", inferred); $finish; end
endmodule
''')
        self.assertEqual(code, 0, output)
        self.assertEqual(output.strip(), "1")
        self.assertEqual(compilation.design.top.signals["inferred"].kind, "wire")
        with self.assertRaises(DiagnosticError):
            run_text("`default_nettype none\nmodule tb; assign bad = 1;\n`resetall\nendmodule")

    def test_nettype_include_state_and_original_location(self):
        with source_files({
            "strict.svh": "`default_nettype none\n",
            "body.svh": "assign typo = 1;\n",
            "top.sv": '`include "strict.svh"\nmodule tb;\n`include "body.svh"\nendmodule\n`resetall\n',
        }) as root:
            diag = DiagnosticBag()
            with self.assertRaises(DiagnosticError):
                compile_sources(CompilationOptions(files=[str(root / "top.sv")]), diag)
            self.assertEqual(diag.errors[0].location.file, str(root / "body.svh"))
            self.assertEqual(diag.errors[0].location.line, 1)
            self.assertEqual(diag.errors[0].location.column, 8)

    def test_repeated_include_uses_each_expansion_state(self):
        with source_files({
            "body.svh": "assign inferred = 1;\n",
            "top.sv": '''module first;
`include "body.svh"
endmodule
`default_nettype none
module second;
`include "body.svh"
endmodule
''',
        }) as root:
            options = CompilationOptions(files=[str(root / "top.sv")], top="first")
            compilation = compile_sources(options)
            self.assertIn("inferred", compilation.design.top.signals)
            options.top = "second"
            with self.assertRaises(DiagnosticError):
                compile_sources(options)

    def test_resetall_restores_timescale_for_following_modules(self):
        text = '''`timescale 10ns/1ps
module first; endmodule
`resetall
module second; endmodule
'''
        first, _, _, _ = run_text(text, top="first")
        second, _, _, _ = run_text(text, top="second")
        self.assertEqual(first.design.time_unit_multiplier, 10)
        self.assertEqual(second.design.time_unit_multiplier, 1)
        self.assertEqual(first.sources[0].modules[0].timescale, (10, "ns", 1, "ps"))
        self.assertIsNone(first.sources[0].modules[1].timescale)

    def test_source_files_keep_existing_separate_unit_defaults(self):
        with source_files({
            "strict.sv": "`default_nettype none\nmodule unused; endmodule\n",
            "top.sv": "module tb; assign inferred = 1; endmodule\n",
        }) as root:
            compilation = compile_sources(CompilationOptions(
                files=[str(root / "strict.sv"), str(root / "top.sv")], top="tb"))
            self.assertEqual(compilation.design.top.signals["inferred"].kind, "wire")

    def test_implicit_module_and_primitive_terminal_nets(self):
        compilation, _, output, code = run_text('''module child(output wire a);
assign a = 1;
endmodule
module tb;
child u(link);
buf g(result, link);
initial begin #1; $display("%b%b", link, result); $finish; end
endmodule
''', top="tb")
        self.assertEqual(code, 0, output)
        self.assertEqual(output.strip(), "11")
        self.assertEqual(set(compilation.design.top.signals), {"link", "result"})

    def test_inactive_and_commented_directives_do_not_change_state(self):
        _, _, output, code = run_text('''/*
`default_nettype none
*/
`ifdef UNDEFINED
`default_nettype none
`endif
module tb;
assign inferred = 1;
initial begin #1; $display("%b", inferred); $finish; end
endmodule
''')
        self.assertEqual(code, 0, output)
        self.assertEqual(output.strip(), "1")

    def test_nettype_invalid_and_unsupported_are_diagnosed(self):
        for directive in ("`default_nettype", "`default_nettype potato",
                          "`default_nettype wand", "`default_nettype wire extra",
                          "`resetall extra"):
            with self.subTest(directive=directive):
                diag = DiagnosticBag()
                Preprocessor(diag=diag).process_text(directive, "bad.sv")
                self.assertTrue(diag.has_errors())
                self.assertEqual(diag.errors[0].location.line, 1)

    def test_none_allows_explicit_declarations_and_reuses_implicit_net(self):
        compilation, _, _, code = run_text('''module tb;
assign inferred = 1;
`default_nettype none
wire declared;
assign declared = inferred;
assign inferred = 1;
initial #1 $finish;
endmodule
''')
        self.assertEqual(code, 0)
        self.assertEqual(set(compilation.design.top.signals), {"inferred", "declared"})

    def test_none_rejects_implicit_port_but_allows_explicit_port(self):
        for declaration in ("input a", "input [3:0] a", "input signed a"):
            with self.subTest(declaration=declaration), self.assertRaises(DiagnosticError):
                run_text(f"`default_nettype none\nmodule tb({declaration}); endmodule")
        _, _, _, code = run_text("`default_nettype none\nmodule tb(input wire a); endmodule")
        self.assertEqual(code, 0)

    def test_none_rejects_unresolved_rhs_and_procedural_names(self):
        for item in ("wire a; assign a = typo;", "initial $display(typo);",
                     "initial typo = 1;", "assign typo[0] = 1;"):
            with self.subTest(item=item), self.assertRaises(DiagnosticError):
                run_text("`default_nettype none\nmodule tb;\n" + item + "\nendmodule")

    def test_none_allows_function_arguments_and_return_variable(self):
        _, _, output, code = run_text('''`default_nettype none
module tb;
function integer twice(input integer x);
twice = x * 2;
endfunction
initial begin $display("%0d", twice(3)); $finish; end
endmodule
''')
        self.assertEqual(code, 0, output)
        self.assertEqual(output.strip(), "6")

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
