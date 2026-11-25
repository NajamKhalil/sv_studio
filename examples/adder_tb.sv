// Self-checking testbench that also produces a VCD trace for the GUI viewer.
`timescale 1ns/1ps
module adder_tb;
  logic [3:0] a, b;
  logic       cin;
  wire  [3:0] sum;
  wire        cout;
  wire  [4:0] expected;

  adder #(.WIDTH(4)) dut (
    .a(a), .b(b), .cin(cin), .sum(sum), .cout(cout)
  );

  assign expected = {1'b0, a} + {1'b0, b} + cin;

  initial begin
    $dumpfile("examples/adder.vcd");
    $dumpvars;

    a = 4'h0; b = 4'h0; cin = 1'b0; #1;
    $display("t=%0t a=%h b=%h cin=%b -> sum=%h cout=%b", $time, a, b, cin, sum, cout);
    assert ({cout, sum} === expected);

    a = 4'h7; b = 4'h1; cin = 1'b0; #1;
    $display("t=%0t a=%h b=%h cin=%b -> sum=%h cout=%b", $time, a, b, cin, sum, cout);
    assert ({cout, sum} === expected);

    a = 4'hf; b = 4'h1; cin = 1'b0; #1;
    $display("t=%0t a=%h b=%h cin=%b -> sum=%h cout=%b", $time, a, b, cin, sum, cout);
    assert ({cout, sum} === expected);

    a = 4'hf; b = 4'h1; cin = 1'b1; #1;
    $display("t=%0t a=%h b=%h cin=%b -> sum=%h cout=%b", $time, a, b, cin, sum, cout);
    assert ({cout, sum} === expected);

    a = 4'ha; b = 4'h5; cin = 1'b1; #1;
    $display("t=%0t a=%h b=%h cin=%b -> sum=%h cout=%b", $time, a, b, cin, sum, cout);
    assert ({cout, sum} === expected);

    #1 $finish;
  end
endmodule
