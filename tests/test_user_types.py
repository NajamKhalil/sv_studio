"""Supported packed aggregate and enum semantics, with explicit gaps."""

import unittest

from svstudio.diagnostics import DiagnosticError

try:
    from .support import run_text
except ImportError:
    from support import run_text


class UserTypeTests(unittest.TestCase):
    def check_output(self, body, expected):
        _, _, output, code = run_text("module tb;\n" + body + "\nendmodule")
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), expected)

    def test_audit_enum_and_struct(self):
        self.check_output("""
typedef enum {IDLE, BUSY} state_t;
typedef struct packed {logic [3:0] a;} word_t;
state_t state;
word_t word;
initial begin
  state=BUSY; word.a=5;
  $display("value=%0d", word.a); $finish;
end
""", "value=5")

    def test_enum_explicit_values_and_alias(self):
        self.check_output("""
typedef enum logic [3:0] {A=2, B, C=9, D} e_t;
typedef e_t alias_t;
alias_t value;
initial begin
  value=D; $display("%0d %0d %0d %0d %0d", A,B,C,D,value); $finish;
end
""", "2 3 9 10 10")

    def test_packed_struct_layout_and_field_preservation(self):
        self.check_output("""
typedef struct packed {logic [3:0] hi; logic [3:0] lo;} pair_t;
pair_t pair;
initial begin
  pair=8'hA5;
  $display("%h %h",pair.hi,pair.lo);
  pair.lo=4'h3; $display("%h",pair); $finish;
end
""", "a 5\na3")

    def test_union_overlay_and_whole_copy(self):
        self.check_output("""
typedef union packed {logic [7:0] all; logic [7:0] other;} u_t;
u_t a,b;
initial begin
  a.all=8'hC2; b=a;
  $display("%h %h",a.other,b.all); $finish;
end
""", "c2 c2")

    def test_typedef_packed_scalar_and_nested_fields(self):
        self.check_output("""
typedef logic [3:0] nibble_t;
typedef struct packed {nibble_t high; nibble_t low;} pair_t;
typedef struct packed {pair_t pair; bit flag;} outer_t;
outer_t value;
initial begin
  value=9'h0ab;
  $display("%h %h %b", value.pair.high, value.pair.low, value.flag);
  value.pair.low=4'h3;
  $display("%h", value); $finish;
end
""", "5 5 1\na7")

    def test_combinational_field_dependency(self):
        self.check_output("""
typedef struct packed {logic [3:0] data;} word_t;
word_t word;
logic [3:0] seen;
always_comb seen=word.data;
initial begin
  word.data=7;
  #1; $display("%0d",seen); $finish;
end
""", "7")

    def test_unsupported_unpacked_and_array_types_diagnosed(self):
        for source in (
            "module tb; typedef struct {int a;} s_t; endmodule",
            "module tb; typedef struct packed {int a[0:1];} s_t; endmodule",
            "module tb; typedef struct packed {int a;} s_t; s_t a[]; endmodule",
            "module tb; typedef struct packed {int a;} s_t; s_t a[0:1]; endmodule",
            "module tb; typedef union packed {bit [3:0] a; bit [7:0] b;} u_t; endmodule",
        ):
            with self.subTest(source=source), self.assertRaises(DiagnosticError):
                run_text(source)


if __name__ == "__main__":
    unittest.main()
