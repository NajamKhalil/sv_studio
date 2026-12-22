"""Strict UPF-inspired power-domain collapse subset (not IEEE 1801)."""

import contextlib
import io
import unittest

from svstudio import cli

try:
    from .support import source_files
except ImportError:
    from support import source_files

SOURCE = """
module tb;
  logic pwr, gnd;
  logic [3:0] q;
  initial begin
    pwr = 1; gnd = 0; q = 4'ha;
    #1;
    pwr = 0; #1;
    $display("during=%h", q);
    pwr = 1; #1;
    q = 4'h5; #1;
    $display("q=%h", q);
    $finish;
  end
endmodule
"""

UPF = """
create_power_domain PD_TOP -elements {tb}
set_domain_supply_net PD_TOP -primary_power_net tb/pwr -primary_ground_net tb/gnd
"""

HIER_SOURCE = """
module leaf(input logic pwr, output logic [3:0] y);
  logic [3:0] q;
  initial q = 4'b1010;
  assign y = q;
endmodule
module tb;
  logic pwr, gnd;
  logic [3:0] a, b;
  leaf u_a(.pwr(pwr), .y(a));
  leaf u_b(.pwr(1'b1), .y(b));
  initial begin
    pwr = 1; gnd = 0;
    #1;
    gnd = 1; #1;
    $display("collapsed a=%h b=%h", a, b);
    gnd = 0; #1;
    $display("restored a=%h b=%h", a, b);
    $finish;
  end
endmodule
"""


class UPFTests(unittest.TestCase):
    def test_power_collapse_and_restore(self):
        with source_files({"tb.sv": SOURCE, "p.upf": UPF}) as root:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.run_main([str(root / "tb.sv"), "--upf", str(root / "p.upf")])
            text = out.getvalue()
            self.assertEqual(code, 0)
            self.assertIn("during=x", text)
            self.assertIn("q=5", text)
            self.assertIn("UPF domain PD_TOP: ON,", text)

    def test_hierarchical_domain_and_ground_collapse(self):
        upf = ("create_power_domain PD_A -elements {tb/u_a}\n"
               "set_domain_supply_net PD_A -primary_power_net pwr -primary_ground_net gnd\n")
        with source_files({"tb.sv": HIER_SOURCE, "p.upf": upf}) as root:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.run_main([str(root / "tb.sv"), "--upf", str(root / "p.upf")])
            text = out.getvalue()
            self.assertEqual(code, 0)
            self.assertIn("collapsed a=x b=a", text)
            self.assertIn("restored a=a b=a", text)
            self.assertIn("UPF domain PD_A: ON,", text)

    def test_unknown_supply_keeps_state(self):
        src = SOURCE.replace("pwr = 0; #1;", "pwr = 1'bx; #1;")
        with source_files({"tb.sv": src, "p.upf": UPF}) as root:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.run_main([str(root / "tb.sv"), "--upf", str(root / "p.upf")])
            text = out.getvalue()
            self.assertEqual(code, 0)
            self.assertIn("during=a", text)
            self.assertIn("q=5", text)

    def test_explicit_force_is_not_overridden_by_collapse(self):
        src = SOURCE.replace("pwr = 0; #1;", "force q = 4'hc; pwr = 0; #1;")
        src = src.replace("pwr = 1; #1;\n    q = 4'h5;", "release q; pwr = 1; #1;\n    q = 4'h5;")
        with source_files({"tb.sv": src, "p.upf": UPF}) as root:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.run_main([str(root / "tb.sv"), "--upf", str(root / "p.upf")])
            text = out.getvalue()
            self.assertEqual(code, 0)
            self.assertIn("during=c", text)
            self.assertIn("q=5", text)

    def test_snapshot_retains_upf_and_runtime_can_replace(self):
        with source_files({"tb.sv": SOURCE, "p.upf": UPF,
                           "bad.upf": "set_power_switch psw"}) as root:
            simulator = root / "simv"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.vcs_main([str(root / "tb.sv"), "--upf",
                                               str(root / "p.upf"), "-o", str(simulator)]), 0)
            snapshot = str(simulator) + cli.SNAPSHOT_SUFFIX
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.simv_main(snapshot, []), 0)
            self.assertIn("UPF domain PD_TOP: ON,", out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.simv_main(snapshot, ["--upf", str(root / "bad.upf")]), 1)
            self.assertIn("UPF:", out.getvalue())

    def test_unsupported_and_malformed_upf_is_rejected(self):
        bad_files = [
            "set_power_switch psw",
            "create_power_domain PD\nset_domain_supply_net PD -primary_power_net missing",
            "create_power_domain PD -elements {tb}\nset_domain_supply_net PD -primary_power_net gnd; puts hacked",
            "create_power_domain PD -elements {tb}\nset_domain_supply_net PD -primary_power_net q -primary_power_net gnd",
            "create_power_domain PD -elements {tb}\nset_domain_supply_net PD -primary_power_net q -unknown 1",
            "create_power_domain PD -elements {no_such_instance}",
        ]
        for intent in bad_files:
            with self.subTest(intent=intent), source_files({"tb.sv": SOURCE, "p.upf": intent}) as root:
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = cli.run_main([str(root / "tb.sv"), "--upf", str(root / "p.upf")])
                self.assertNotEqual(code, 0)
                self.assertIn("UPF:", out.getvalue())

    def test_gui_and_native_flows_reject_upf(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.run_main(["tb.sv", "--gui", "--upf", "p.upf"]), 2)
        self.assertIn("batch source kernel", output.getvalue())
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(cli.run_main(["unused.sv", "--native", "--upf", "p.upf"]), 2)
        self.assertIn("source kernel", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
