"""Class handle storage, inheritance and virtual dispatch subset."""

import unittest
import io

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError
from svstudio.kernel import Kernel

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files


class ClassTests(unittest.TestCase):
    def test_independent_objects_and_aliasing(self):
        text = """class Item;
                    bit [7:0] value;
                  endclass
                  module tb;
                    Item a,b,c;
                    initial begin
                      a=new(); b=new(); c=a;
                      a.value=7; b.value=4;
                      $display("%0d %0d %0d %b", a.value,b.value,c.value,a==c);
                      $finish;
                    end
                  endmodule"""
        _, _, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), "7 4 7 1")

    def test_inherited_field_and_virtual_dispatch_through_base_handle(self):
        text = """class Base;
                    int x;
                    virtual function int get(); return x; endfunction
                  endclass
                  class Child extends Base;
                    int y;
                    function int get(); return x+y; endfunction
                  endclass
                  module tb;
                    Base base;
                    Child child;
                    initial begin
                      child=new(); child.x=3; child.y=4;
                      base=child;
                      $display("%0d %0d", base.get(),child.get());
                      $finish;
                    end
                  endmodule"""
        _, _, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), "7 7")

    def test_local_handles_and_null_assignment(self):
        text = """class C; bit a; endclass
                  module tb;
                    initial begin
                      C p = new();
                      p.a=1;
                      $display("%b",p.a);
                      p=null;
                      $display("%b",p==null);
                      $finish;
                    end
                  endmodule"""
        _, _, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), "1\n1")

    def test_class_definition_in_another_source_file(self):
        with source_files({
            "class.sv": "class C; int value; endclass",
            "tb.sv": """module tb; C c;
                       initial begin c=new(); c.value=12;
                       $display("%0d",c.value); $finish; end endmodule""",
        }) as root:
            compiled = compile_sources(CompilationOptions(
                files=[str(root / "tb.sv"), str(root / "class.sv")], top="tb"))
            out = io.StringIO()
            self.assertEqual(Kernel(compiled.design, stdout=out).run(), 0)
            self.assertEqual(out.getvalue().strip(), "12")

    def test_nonvirtual_dispatch_uses_declared_handle_type(self):
        text = """class Base;
                    function int get(); return 2; endfunction
                  endclass
                  class Child extends Base;
                    function int get(); return 5; endfunction
                  endclass
                  module tb; Base base; Child child;
                    initial begin child=new(); base=child;
                      $display("%0d %0d",base.get(),child.get()); $finish;
                    end
                  endmodule"""
        _, _, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), "2 5")

    def test_method_arguments_and_this_field_mutation(self):
        text = """class Acc;
                    int total = 0;
                    function int add(input int amount);
                      this.total = total + amount;
                      return total;
                    endfunction
                  endclass
                  module tb; Acc a;
                    initial begin a=new(); $display("%0d %0d",a.add(3),a.add(4)); $finish; end
                  endmodule"""
        _, _, output, code = run_text(text, top="tb")
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), "3 7")

    def test_unknown_base_and_unsupported_class_syntax_rejected(self):
        for source in (
            "class C extends Missing; endclass module tb; endmodule",
            "class C; rand string a; endclass module tb; endmodule",
            "class C; bit a; endclass module tb; C p; initial p=new(3); endmodule",
        ):
            with self.subTest(source=source), source_files({"tb.sv": source}) as root:
                with self.assertRaises(DiagnosticError):
                    compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))

    def test_incompatible_assignment_fails_instead_of_coercing(self):
        text = """class Base; endclass
                  class Child extends Base; endclass
                  module tb; Base base; Child child;
                    initial begin base=new(); child=base; $finish; end
                  endmodule"""
        _, kernel, _, code = run_text(text, top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("incompatible class handle", str(kernel.diag.items))


if __name__ == "__main__":
    unittest.main()
