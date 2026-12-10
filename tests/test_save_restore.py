import unittest

try:
    from .support import run_text
except ImportError:
    from support import run_text

from svstudio.cli import parse_options


class SaveRestoreTests(unittest.TestCase):
    def test_srandom_reseeds_urandom(self):
        src = r"""
module tb;
  initial begin
    $srandom(42);
    $display("a=%0d", $urandom());
    $srandom(42);
    $display("b=%0d", $urandom());
    $finish;
  end
endmodule
"""
        _, kernel, output, code = run_text(src, top="tb")
        self.assertEqual(code, 0, output)
        lines = [l for l in output.splitlines() if l.startswith("a=") or l.startswith("b=")]
        self.assertEqual(lines[0].split("=")[1], lines[1].split("=")[1])

    def test_seed_option_affects_random(self):
        src = r"""
module tb;
  initial begin
    $display("v=%0d", $urandom());
    $finish;
  end
endmodule
"""
        _, _, out1, code1 = run_text(src, top="tb", kernel_options={"seed": 99})
        _, _, out2, code2 = run_text(src, top="tb", kernel_options={"seed": 99})
        _, _, out3, code3 = run_text(src, top="tb", kernel_options={"seed": 1})
        self.assertEqual(code1, 0)
        self.assertEqual(code2, 0)
        self.assertEqual(code3, 0)
        self.assertEqual(out1, out2)
        self.assertNotEqual(out1, out3)

    def test_ntb_random_seed_plusarg_sets_seed(self):
        cfg = parse_options(["run", "tb.sv", "+ntb_random_seed=123"])
        self.assertEqual(cfg.seed, 123)

    def test_save_restore_checkpoint_diagnosed(self):
        for task in ("$save", "$restore", "$checkpoint", "$restart", "$reseed"):
            with self.subTest(task=task):
                _, kernel, output, code = run_text(
                    f"module tb; initial begin {task}(\"x\"); $finish; end endmodule", top="tb")
                self.assertNotEqual(code, 0)
                self.assertIn("unsupported", output.lower())


if __name__ == "__main__":
    unittest.main()
