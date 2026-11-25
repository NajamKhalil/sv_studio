"""End-to-end simulation tests."""

import io
import unittest
from pathlib import Path

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.kernel import Kernel

try:
    from .support import run_text, source_files
except ImportError:  # `unittest discover -s tests` loads modules top-level.
    from support import run_text, source_files


COUNTER = """\
module counter #(parameter WIDTH = 4) (
    input logic clk,
    input logic rst_n,
    output logic [WIDTH-1:0] count
);
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) count <= '0;
    else count <= count + 1'b1;
  end
endmodule

module tb;
  logic clk = 0;
  logic rst_n = 0;
  wire [3:0] count;
  counter dut(.clk(clk), .rst_n(rst_n), .count(count));
  always #5 clk = ~clk;
  initial begin
    #12 rst_n = 1;
    #50 $display("count=%0d time=%0t", count, $time);
    $finish;
  end
  assert property (@(posedge clk) !rst_n || count <= 4'd5);
endmodule
"""


class SimulationTests(unittest.TestCase):
    def test_counter_with_hierarchical_ports_and_assertion(self):
        compilation, kernel, output, code = run_text(COUNTER, top="tb")
        self.assertEqual(code, 0)
        self.assertIn("count=5 time=62", output)
        self.assertEqual(compilation.design.signal_by_path("tb.count").value.to_uint(), 5)
        self.assertEqual(kernel.assertion_stats["assert"]["fail"], 0)

    def test_concurrent_assertion_reports_failure(self):
        source = """\
module checks(input logic clk, input logic a, input logic b);
  assert property (@(posedge clk) a |-> b);
endmodule

module tb;
  logic clk = 0;
  logic a = 0;
  logic b = 1;
  checks u(.clk(clk), .a(a), .b(b));
  always #5 clk = ~clk;
  initial begin
    #7 a = 1; b = 1;
    #10 b = 0;
    #10 b = 1;
    #10 $finish;
  end
endmodule
"""
        _, kernel, output, _ = run_text(source, top="tb")
        self.assertEqual(kernel.assertion_stats["assert"]["fail"], 1)
        self.assertIn("Assertion failure", output)

    def test_generate_for_creates_scoped_signals(self):
        source = """\
module tb;
  genvar i;
  generate
    for (i = 0; i < 3; i = i + 1) begin : g
      logic [1:0] x;
      always_comb x = i;
    end
  endgenerate
  initial begin
    #1 $display("x0=%0d x1=%0d x2=%0d", g[0].x, g[1].x, g[2].x);
    $finish;
  end
endmodule
"""
        compilation, _, output, _ = run_text(source, top="tb")
        paths = {signal.path for signal in compilation.design.all_signals}
        self.assertIn("tb.g[0].x", paths)
        self.assertIn("tb.g[2].x", paths)
        self.assertIn("x0=0 x1=1 x2=2", output)

    def test_parameter_override(self):
        with source_files({"tb.sv": COUNTER}) as root:
            path = root / "tb.sv"
            compilation = compile_sources(
                CompilationOptions(files=[str(path)], top="tb", params={"WIDTH": 8})
            )
            signal = compilation.design.signal_by_path("tb.dut.count")
            self.assertEqual(signal.width, 8)

    def test_vcd_waveform_is_written(self):
        with source_files({"tb.sv": COUNTER}) as root:
            vcd = root / "waves.vcd"
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
            output = io.StringIO()
            kernel = Kernel(
                compilation.design,
                options={"vcd": str(vcd), "max_time": 1000},
                stdout=output,
            )
            kernel.run()
            text = vcd.read_text(encoding="utf-8")
            self.assertIn("$timescale", text)
            self.assertIn("$var reg 4", text)
            self.assertIn("#55000", text)
            self.assertIn("b0101 n5", text)


if __name__ == "__main__":
    unittest.main()
