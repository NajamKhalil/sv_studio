`timescale 1ns/1ps

module tb;
  logic clk = 0;
  logic rst_n = 0;
  wire [3:0] count;

  counter dut(
    .clk(clk),
    .rst_n(rst_n),
    .count(count)
  );

  always #5 clk = ~clk;

  initial begin
    #12 rst_n = 1;
    #60 $display("count=%0d at time=%0t", count, $time);
    $finish;
  end

  // Concurrent assertion sampled on every rising edge.
  assert property (@(posedge clk) !rst_n || count <= 4'd8);
endmodule
