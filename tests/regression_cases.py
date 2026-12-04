"""Golden simulation programs used by the regression suite.

Each case is compiled and simulated end-to-end; ``expected`` is compared with
the complete simulator output after stripping leading/trailing whitespace.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RegressionCase:
    name: str
    source: str
    expected: str = ""
    compile_options: dict = field(default_factory=dict)
    kernel_options: dict = field(default_factory=dict)
    assertion_stats: dict[str, dict[str, int]] | None = None
    expect_exit: int = 0


DISPLAY_FORMATS = r"""
module tb;
  initial begin
    $display("d=%0d b=%b h=%h s=%s c=%c pct=%%", 8'd10, 4'b1010, 8'h3a, "OK", 8'd65);
    $display("scope=%m");
    $finish;
  end
endmodule
"""

OPERATORS = r"""
module tb;
  initial begin
    $display("arith=%0d bit=%0d shl=%0d shr=%0d", 2+3*4, 8'b1010 & 8'b1100, 1<<3, 8'b1010>>2);
    $display("red=%0d %0d %0d", &4'b1111, |4'b0000, ^4'b1011);
    $display("cmp=%0d %0d %0d", 4'd3==4'd3, 4'd3!=4'd4, 4'd3<4'd4);
    $display("tern=%0d not=%b equ=%0d", (1?7:8), ~4'b1010, 4'hx === 4'hx);
    $finish;
  end
endmodule
"""

NBA_ORDERING = r"""
module tb;
  logic [3:0] a, b;
  initial begin
    a = 1; b = 2;
    #1 a <= a + 1; b = a + 1;
    #1 $display("a=%0d b=%0d", a, b);
    $finish;
  end
endmodule
"""

CONTINUOUS_AND_COMB = r"""
module tb;
  logic [3:0] x;
  wire [3:0] y;
  logic [3:0] z;
  assign y = x + 1;
  always_comb z = x * 2;
  initial begin
    x = 1;
    #1 $display("x=%0d y=%0d z=%0d", x, y, z);
    x = 3;
    #1 $display("x=%0d y=%0d z=%0d", x, y, z);
    $finish;
  end
endmodule
"""

LOOPS_AND_JUMPS = r"""
module tb;
  integer i;
  initial begin
    for (i = 0; i < 5; i = i + 1) begin
      if (i == 2) continue;
      if (i == 4) break;
      $write("%0d", i);
    end
    $write("|");
    i = 0;
    while (i < 3) i = i + 1;
    repeat (2) $write("R");
    $display(" i=%0d", i);
    $finish;
  end
endmodule
"""

CASE_STATEMENTS = r"""
module tb;
  logic [1:0] s=0;
  logic [3:0] y;
  always_comb begin
    case (s)
      2'd0: y = 4'd1;
      2'd1, 2'd2: y = 4'd2;
      default: y = 4'd3;
    endcase
  end
  initial begin
    #1 $display("y0=%0d", y);
    s = 2; #1 $display("y2=%0d", y);
    s = 3; #1 $display("y3=%0d", y);
    $finish;
  end
endmodule
"""

FUNCTION_RETURN = r"""
module tb;
  function automatic integer twice(input integer x);
    twice = x * 2;
  endfunction
  initial begin
    $display("f=%0d", twice(21));
    $finish;
  end
endmodule
"""

TASK_CALL = r"""
module tb;
  task automatic show(input integer x);
    $display("task=%0d", x);
  endtask
  initial begin
    show(9);
    $finish;
  end
endmodule
"""

GENERATE_IF = r"""
module tb #(parameter P = 1);
  logic [3:0] y;
  generate
    if (P) begin : yes
      assign y = 4'd5;
    end else begin : no
      assign y = 4'd6;
    end
  endgenerate
  initial begin
    #1 $display("p=%0d y=%0d", P, y);
    $finish;
  end
endmodule
"""

HIERARCHICAL_READ = r"""
module sub(output logic [3:0] q);
  always_comb q = 4'd7;
endmodule
module tb;
  wire [3:0] q;
  sub u(.q(q));
  initial begin
    #1 $display("local=%0d hier=%0d", q, u.q);
    $finish;
  end
endmodule
"""

IMPLICATION_SEQUENCE = r"""
module tb;
  logic clk = 0;
  logic a = 0, b = 0, c = 0;
  always #5 clk = ~clk;
  assert property (@(posedge clk) a |=> b);
  assert property (@(posedge clk) b ##1 c);
  initial begin
    #7 a = 1;
    #10 b = 1;
    #10 c = 1;
    #10 $finish;
  end
endmodule
"""

MONITOR_CHANGES = r"""
module tb;
  logic [3:0] x;
  initial begin
    $monitor("m=%0d", x);
    x = 1;
    #1 x = 2;
    #1 $finish;
  end
endmodule
"""

VALUE_PLUSARGS = r"""
module tb;
  integer v;
  initial begin
    v = 0;
    if ($value$plusargs("NAME=%d", v)) $display("name=%0d", v);
    else $display("no-plusarg");
    $finish;
  end
endmodule
"""

CASES: tuple[RegressionCase, ...] = (
    RegressionCase(
        "display_formats",
        DISPLAY_FORMATS,
        "d=10 b=1010 h=3a s=OK c=A pct=%\nscope=tb",
    ),
    RegressionCase(
        "operators",
        OPERATORS,
        "arith=14 bit=8 shl=8 shr=2\n"
        "red=1 0 1\n"
        "cmp=1 1 1\n"
        "tern=7 not=0101 equ=1",
    ),
    RegressionCase("nba_ordering", NBA_ORDERING, "a=2 b=2"),
    RegressionCase(
        "continuous_and_comb",
        CONTINUOUS_AND_COMB,
        "x=1 y=2 z=2\nx=3 y=4 z=6",
    ),
    RegressionCase("loops_and_jumps", LOOPS_AND_JUMPS, "013|RR i=3"),
    RegressionCase("case_statements", CASE_STATEMENTS, "y0=1\ny2=2\ny3=3"),
    RegressionCase("function_return", FUNCTION_RETURN, "f=42"),
    RegressionCase("task_call", TASK_CALL, "task=9"),
    RegressionCase("generate_if_enabled", GENERATE_IF, "p=1 y=5"),
    RegressionCase(
        "generate_if_disabled",
        GENERATE_IF,
        "p=0 y=6",
        compile_options={"params": {"P": 0}},
    ),
    RegressionCase("hierarchical_read", HIERARCHICAL_READ, "local=7 hier=7"),
    RegressionCase(
        "implication_sequence",
        IMPLICATION_SEQUENCE,
        assertion_stats={"assert": {"pass": 8, "fail": 0}},
    ),
    RegressionCase("monitor_changes", MONITOR_CHANGES, "m=1\nm=2"),
    RegressionCase(
        "value_plusargs",
        VALUE_PLUSARGS,
        "name=17",
        kernel_options={"plusargs": {"NAME=17"}},
    ),
)
