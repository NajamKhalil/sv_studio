"""Conditional X propagation executes shadow branches without side effects."""

import contextlib
import io
import json
import unittest

from svstudio import cli
from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.kernel import Kernel

try:
    from .support import source_files
except ImportError:
    from support import source_files


class XpropTests(unittest.TestCase):
    def run_design(self, body, mode="tmerge"):
        source = f"module tb; logic c; logic [3:0] q, r; initial begin {body} end endmodule"
        with source_files({"tb.sv": source}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
            output = io.StringIO()
            kernel = Kernel(compilation.design, options={"xprop": mode}, stdout=output)
            code = kernel.run()
        values = {name: compilation.design.signal_by_path(f"tb.{name}").value.text
                  for name in ("q", "r")}
        return code, values, output.getvalue()

    def test_tmerge_keeps_agreeing_bits_and_xmerge_corrupts(self):
        body = "q=15; if(c) q=4'b1010; else q=4'b1000;"
        self.assertEqual(self.run_design(body)[1]["q"], "10x0")
        self.assertEqual(self.run_design(body, "xmerge")[1]["q"], "xxxx")
        self.assertEqual(self.run_design(body, "vmerge")[1]["q"], "1000")
        equal = "if(c) q=4'b1z0x; else q=4'b1z0x;"
        self.assertEqual(self.run_design(equal)[1]["q"], "1z0x")

    def test_missing_else_and_read_after_write_are_merged(self):
        self.assertEqual(self.run_design("q=4'b1011; if(c) q=4'b1001;")[1]["q"], "10x1")
        body = ("if(c) begin q=4; r=q+1; end "
                "else begin q=6; r=q-1; end")
        code, values, _ = self.run_design(body)
        self.assertEqual(code, 0)
        self.assertEqual(values, {"q": "01x0", "r": "0101"})

    def test_nested_unknown_and_known_vector_truth(self):
        body = ("if(c) begin if(c) q=4'b0010; else q=4'b0011; end "
                "else q=4'b0010; if(2'bx1) r=7; else r=8;")
        code, values, _ = self.run_design(body)
        self.assertEqual(code, 0)
        self.assertEqual(values, {"q": "001x", "r": "0111"})
        self.assertEqual(self.run_design("c=1; if(c) q=2; else q=9;", "xmerge")[1]["q"], "0010")

    def test_unsupported_ambiguous_branches_fail_before_mutation(self):
        for branch in ("begin q=1; $display(\"SIDE_EFFECT\"); end",
                       "q <= 1;", "q = $urandom;", "#1 q=1;",
                       "q[0]=1;", "begin int i; q=1; end"):
            with self.subTest(branch=branch):
                code, values, output = self.run_design(f"q=15; if(c) {branch} else q=0;")
                self.assertEqual(code, 1)
                self.assertEqual(values["q"], "1111")
                self.assertIn("xprop:", output)
                self.assertNotIn("\nSIDE_EFFECT\n", output)

    def test_only_merged_value_notifies_listeners(self):
        source = ("module tb; logic c; logic [3:0] q=15;"
                  "initial if(c) q=4'b1010; else q=4'b1000; endmodule")
        with source_files({"tb.sv": source}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
            kernel = Kernel(compilation.design, options={"xprop": "tmerge"}, stdout=io.StringIO())
            signal = compilation.design.signal_by_path("tb.q")
            observed = []
            signal.add_listener(lambda: observed.append(signal.value.text))
            self.assertEqual(kernel.run(), 0)
        self.assertEqual(observed, ["10x0"])

    def test_cli_snapshot_and_runtime_override(self):
        source = ("module tb; logic c; logic [3:0] q;"
                  "initial begin if(c) q=10; else q=8;"
                  "$display(\"merged=%0d false=%0d corrupt=%0d\","
                  "q===4'b10x0, q===4'b1000, q===4'bxxxx); end endmodule")
        with source_files({"tb.sv": source}) as root:
            simulator = root / "simv"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(cli.vcs_main(["-xprop=tmerge", str(root / "tb.sv"),
                                              "-o", str(simulator)]), 0)
            snapshot = str(simulator) + cli.SNAPSHOT_SUFFIX
            self.assertEqual(json.loads((root / "simv.svstudio.json").read_text())["run"]["xprop"],
                             "tmerge")
            for args, expected in (([], "merged=1 false=0 corrupt=0"),
                                   (["-xprop=vmerge"], "merged=0 false=1 corrupt=0"),
                                   (["-xprop=xmerge"], "merged=0 false=0 corrupt=1")):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(cli.simv_main(snapshot, args), 0)
                self.assertIn(expected, output.getvalue())
        with self.assertRaises(cli.CliError):
            cli.parse_options(["-xprop=unknown"])
        self.assertEqual(cli.parse_options(["-xprop"]).xprop, "tmerge")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["run", "--native", "-xprop", "unused.sv"]), 2)
