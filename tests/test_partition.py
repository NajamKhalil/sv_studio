"""Deterministic partitioned simulation (multicore-equivalent subset).

Verifies that --partitions N runs to completion and is deterministic for a
fixed partition count and seed. This is single-threaded deterministic
scheduling (not true parallelism); results are guaranteed stable per
configuration rather than asserted identical across every count.
"""

import contextlib
import io
import unittest

from svstudio import cli

try:
    from .support import source_files
except ImportError:
    from support import source_files

SINGLE = """
module tb;
  logic [3:0] q;
  initial begin
    q = 0; #5 q = 5; #5 q = 10;
    $display("final=%0d", q);
    $finish;
  end
endmodule
"""

STAGGERED = """
module tb;
  logic [3:0] x, y;
  initial begin x = 0; #5 x = 5; end
  initial begin y = 0; #3 y = 7; end
  initial begin #10 $display("x=%0d y=%0d", x, y); $finish; end
endmodule
"""

RNG = """
module tb;
  logic [3:0] a, b;
  initial begin
    a = $urandom; b = $urandom;
    $display("a=%0d b=%0d", a, b);
    $finish;
  end
endmodule
"""


class PartitionTests(unittest.TestCase):
    def _run(self, source, count, seed=7):
        with source_files({"tb.sv": source}) as root:
            out = io.StringIO()
            err = io.StringIO()
            args = [str(root / "tb.sv"), "--partitions", str(count), "-seed", str(seed)]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.run_main(args)
            return code, out.getvalue(), err.getvalue()

    def test_single_process_finishes_across_counts(self):
        for count in (1, 2, 4):
            code, output, _ = self._run(SINGLE, count)
            self.assertEqual(code, 0, f"partitions={count}: {output}")
            self.assertIn("final=10", output)

    def test_staggered_writes_identical_across_counts(self):
        seen = set()
        for count in (1, 2, 4):
            code, output, _ = self._run(STAGGERED, count)
            self.assertEqual(code, 0, f"partitions={count}: {output}")
            self.assertIn("x=5 y=7", output)
            seen.add(output)
        self.assertEqual(len(seen), 1, "staggered result must be count-independent")

    def test_deterministic_for_fixed_count_and_seed(self):
        for count in (1, 2, 4):
            outputs = []
            for _ in range(3):
                code, output, _ = self._run(RNG, count)
                self.assertEqual(code, 0, f"partitions={count}: {output}")
                outputs.append(output)
            self.assertEqual(len(set(outputs)), 1, f"non-deterministic at partitions={count}")
            self.assertIn("a=", outputs[0])
            self.assertIn("b=", outputs[0])

    def test_partitions_must_be_positive(self):
        with source_files({"tb.sv": SINGLE}) as root:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = cli.run_main([str(root / "tb.sv"), "--partitions", "0"])
            self.assertNotEqual(code, 0)
            self.assertIn("positive", err.getvalue())
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = cli.run_main([str(root / "tb.sv"), "--partitions", "-3"])
            self.assertNotEqual(code, 0)

    def test_partitions_rejected_by_native(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = cli.run_main(["unused.sv", "--native", "--partitions", "2"])
        self.assertEqual(code, 2)
        self.assertIn("source kernel", err.getvalue())

    def test_partitions_rejected_by_gui(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.run_main(["tb.sv", "--gui", "--partitions", "2"])
        self.assertEqual(code, 2)
        self.assertIn("batch source kernel", out.getvalue())


if __name__ == "__main__":
    unittest.main()
