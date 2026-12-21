"""Hierarchy, precision and native history regressions."""

import unittest
from types import SimpleNamespace

from svstudio.signals import Signal
from svstudio.vcd import VCDWriter
from svstudio.waveform import read_vcd

try:
    from .support import source_files
except ImportError:
    from support import source_files


class VCDRoundTripTests(unittest.TestCase):
    def test_simulator_nested_instance_round_trip(self):
        from svstudio.compiler import CompilationOptions, compile_sources
        from svstudio.kernel import Kernel
        source = """`timescale 1fs/1fs
module child;
  logic a;
  initial begin a=0; #1 a=1; #1 a=0; end
endmodule
module tb;
  child dut();
  initial begin #3 $finish; end
endmodule
"""
        with source_files({"tb.sv": source}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
            path = root / "trace.vcd"
            kernel = Kernel(compilation.design, options={"vcd": str(path)})
            self.assertEqual(kernel.run(), 0)
            db = read_vcd(path)
        self.assertIn("tb.dut.a", db.widths)
        self.assertIn((1, "1"), db.changes["tb.dut.a"])
        self.assertIn((2, "0"), db.changes["tb.dut.a"])

    def test_hierarchy_collisions_and_femtosecond_values(self):
        signals = [Signal("a_b", 1, path="tb.a_b"),
                   Signal("b", 1, path="tb.a.b"),
                   Signal("data", 4, path="tb.other.data")]
        with source_files({}) as root:
            path = root / "trace.vcd"
            writer = VCDWriter(path, SimpleNamespace(all_signals=signals), 1)
            try:
                writer.dump_values(0, signals, force="x")
                writer.dump_values(1, signals, force="z")
                writer.dump_values(999, signals, force="1")
                writer.dump_values(1000, signals, force="0")
            finally:
                writer.close()
            db = read_vcd(path)
        self.assertEqual(db.timescale, "1fs")
        self.assertEqual(db.widths, {"tb.a_b": 1, "tb.a.b": 1, "tb.other.data": 4})
        self.assertEqual(db.changes["tb.other.data"],
                         [(0, "xxxx"), (1, "zzzz"), (999, "1111"), (1000, "0000")])

    def test_native_history_preserves_same_tick_values(self):
        import tkinter as tk
        from svstudio.desktop import WaveViewer
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        try:
            with source_files({"trace.vcd": (
                    "$timescale 1fs $end\n$scope module tb $end\n"
                    "$var wire 1 ! a $end\n$upscope $end\n"
                    "$enddefinitions $end\n#0\nx!\n#1\n0!\n1!\nz!\n")}) as directory:
                app = WaveViewer(root, directory / "trace.vcd")
                app.tree.selection_set("tb.a")
                table = app.show_history()
                values = [table.item(row, "values") for row in table.get_children()]
                self.assertEqual(values, [("0", "tb.a", "x"), ("1", "tb.a", "0"),
                                          ("1", "tb.a", "1"), ("1", "tb.a", "z")])
        finally:
            root.destroy()
