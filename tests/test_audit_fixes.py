"""Regressions for correctness defects reproduced by the compatibility audit."""

import unittest

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files


class AuditFixTests(unittest.TestCase):
    def simulate(self, body, expected, **options):
        _, kernel, output, code = run_text("module tb;\n" + body + "\nendmodule", **options)
        self.assertEqual(code, 0, output)
        self.assertEqual(output.strip(), expected)
        return kernel

    def test_file_modes_and_missing_read_preserve_inputs(self):
        with source_files({"input.txt": "KEEP"}) as root:
            name = (root / "input.txt").as_posix()
            missing = (root / "missing.txt").as_posix()
            self.simulate(f'''integer fd;
initial begin
  fd=$fopen("{name}","r"); $fclose(fd);
  fd=$fopen("{missing}","r"); $display("missing=%0d",fd);
  fd=$fopen("{name}","a"); $fwrite(fd,"_APPEND"); $fclose(fd);
  $finish;
end''', "missing=0")
            self.assertEqual((root / "input.txt").read_text(), "KEEP_APPEND")
            self.assertFalse((root / "missing.txt").exists())
            self.simulate(f'integer fd; initial begin fd=$fopen("{name}","w"); $fwrite(fd,"NEW"); $finish; end', "")
            self.assertEqual((root / "input.txt").read_text(), "NEW")

    def test_unknown_system_task_fails_visibly(self):
        _, _, output, code = run_text("module tb; initial $made_up_task(); endmodule")
        self.assertNotEqual(code, 0)
        self.assertIn("unsupported system task", output.lower())

    def test_types_defaults_and_independent_declarations(self):
        self.simulate('''logic a; bit b;
byte by; shortint sh; int i; longint lo;
logic [3:0] x=1,y=2;
initial begin
  b='x;
  $display("default=%b bit=%b widths=%0d,%0d,%0d,%0d values=%0d,%0d",
    a,b,$bits(by),$bits(sh),$bits(i),$bits(lo),x,y);
  $finish;
end''', "default=x bit=0 widths=8,16,32,64 values=1,2")

    def test_four_state_context_and_shift(self):
        self.simulate('''logic [7:0] a; logic signed [7:0] s; logic [3:0] b;
initial begin
  a='1; s=8'h80; b=1'bx ? 4'b1010 : 4'b1000;
  $display("%b %b %0d",a,s>>>1,b===4'b10x0);
  $finish;
end''', "11111111 11000000 1")

    def test_scheduler_regions_and_final(self):
        self.simulate('''logic a;
initial begin
  a=0; a<=1;
  $strobe("strobe=%b",a);
  #0 $display("inactive=%b",a);
  #1 $display("RUN");
  $finish; $display("UNREACHABLE");
end
final $display("FINAL");''', "inactive=0\nstrobe=1\nRUN\nFINAL")

    def test_task_time_and_output_argument(self):
        self.simulate('''integer result;
task tick(output integer n);
  #5 n=7;
endtask
initial begin
  tick(result); $display("time=%0d result=%0d",$time,result); $finish;
end''', "time=5 result=7")

    def test_assertion_actions(self):
        self.simulate('''initial begin
  assert(1) $display("PASS"); else $display("WRONG");
  assert(1) else $display("WRONG");
  $finish;
end''', "PASS")

    def test_zero_time_loop_is_bounded(self):
        _, _, output, code = run_text("module tb; initial forever begin end endmodule",
                                     kernel_options={"max_statement_steps": 1000})
        self.assertNotEqual(code, 0)
        self.assertIn("statement limit", output)

    def test_force_release_overrides_drivers(self):
        self.simulate('''logic [3:0] a; wire clk;
assign clk = 0;
initial begin
  a = 4'b0011;
  force a = 4'b1100;
  a = 4'b0001;
  #1 $display("forced=%b", a);
  release a;
  #1 $display("released=%b", a);
  force clk = 1;
  #1 $display("clk=%b", clk);
  release clk;
  #1 $display("clk2=%b", clk);
  $finish;
end''', "forced=1100\nreleased=0001\nclk=1\nclk2=0")

    def test_basic_gate_primitives(self):
        self.simulate('''logic a=1, b=0, y_and, y_nand, y_or, y_xor, y_not, y_buf;
and (y_and, a, b);
nand (y_nand, a, b);
or (y_or, a, b);
xor (y_xor, a, b);
not (y_not, a);
buf (y_buf, b);
initial begin
  #1 $display("and=%b nand=%b or=%b xor=%b not=%b buf=%b", y_and, y_nand, y_or, y_xor, y_not, y_buf);
  $finish;
end''', "and=0 nand=1 or=1 xor=1 not=0 buf=0")

    def test_x_edges(self):
        self.simulate('''logic clk; integer n=0;
always @(posedge clk) n=n+1;
initial begin #1 clk=1; #1 $display("n=%0d",n); $finish; end''', "n=1")

    def test_plusarg_prefix(self):
        self.simulate('initial begin $display("%0d",$test$plusargs("FOO")); $finish; end',
                      "1", kernel_options={"plusargs": {"FOOBAR"}})
