"""Bounded class constraint solving and explicit unsupported cases."""

import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files


class RandomizationTests(unittest.TestCase):
    def test_audit_constrained_class_and_wide_equality_anchor(self):
        text = """class Packet;
                    rand bit [7:0] value;
                    constraint c { value == 7; }
                  endclass
                  class Wide;
                    rand int number;
                    constraint fixed_value { number == 19; }
                  endclass
                  module tb; Packet p; Wide w;
                    initial begin p=new; w=new;
                      $display("%0d %0d %0d %0d",
                               p.randomize(),p.value,w.randomize(),w.number);
                      $finish;
                    end
                  endmodule"""
        _, _, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), "1 7 1 19")

    def test_multiple_variables_and_inherited_constraints(self):
        text = """class Base;
                    rand bit [2:0] a;
                    constraint low { a > 1; }
                  endclass
                  class Child extends Base;
                    rand bit [2:0] b;
                    constraint pair { a < b; b < 5; }
                  endclass
                  module tb; Child p;
                    initial begin p=new();
                      if (p.randomize()) $display("a=%0d b=%0d",p.a,p.b);
                      $finish;
                    end
                  endmodule"""
        for seed in (1, 3, 17):
            _, _, output, code = run_text(text, top="tb", kernel_options={"seed": seed})
            self.assertEqual(code, 0)
            parts = output.strip().split()
            self.assertEqual(len(parts), 2)
            a, b = (int(part.split("=")[1]) for part in parts)
            self.assertTrue(1 < a < b < 5)

    def test_unsatisfiable_preserves_fields_and_returns_zero(self):
        text = """class P;
                    rand bit [2:0] x;
                    constraint impossible { x == 2; x == 3; }
                  endclass
                  module tb; P p; bit ok;
                    initial begin p=new(); p.x=5;
                      ok=p.randomize(); $display("ok=%b x=%0d",ok,p.x); $finish;
                    end
                  endmodule"""
        _, _, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), "ok=0 x=5")

    def test_seed_reproducibility_and_randc_cycle(self):
        text = """class P; randc bit [1:0] n; endclass
                  module tb; P p; initial begin p=new();
                    repeat (4) begin
                      if (p.randomize()) $display("%0d", p.n);
                    end
                    $finish;
                  end endmodule"""
        first = run_text(text, top="tb", kernel_options={"seed": 42})
        second = run_text(text, top="tb", kernel_options={"seed": 42})
        self.assertEqual(first[3], 0)
        self.assertEqual(first[2], second[2])
        self.assertEqual(set(first[2].split()), {"0", "1", "2", "3"})

    def test_unsupported_constraints_and_excessive_domain_fail(self):
        for source in (
            "class P; randc bit [2:0] x; constraint c {x<2;} endclass module tb; endmodule",
            "class P; rand bit [2:0] x; constraint c {x inside {[1:3]};} endclass module tb; endmodule",
            "class P; rand bit [2:0] x; constraint c {unknown==1;} endclass module tb; endmodule",
        ):
            with self.subTest(source=source), source_files({"tb.sv": source}) as root:
                with self.assertRaises(DiagnosticError):
                    compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        text = """class P; rand int x; endclass
                  module tb; P p; initial begin p=new(); p.randomize(); $finish; end endmodule"""
        _, kernel, _, code = run_text(text, top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("12-bit search domain", str(kernel.diag.items))
        text = """module tb; int x;
                  initial begin std::randomize(x); $finish; end endmodule"""
        _, kernel, _, code = run_text(text, top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("std::randomize is not implemented", str(kernel.diag.items))


if __name__ == "__main__":
    unittest.main()
