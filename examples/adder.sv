// Parameterisable ripple-free behavioural adder for the GUI demo.
module adder #(
    parameter WIDTH = 4
) (
    input  logic [WIDTH-1:0] a,
    input  logic [WIDTH-1:0] b,
    input  logic             cin,
    output logic [WIDTH-1:0] sum,
    output logic             cout
);
  // Zero-extend both operands so the carry is not truncated by the
  // self-determined width of the addition expression.
  assign {cout, sum} = {1'b0, a} + {1'b0, b} + cin;
endmodule
