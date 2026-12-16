"""Resumable scheduler and native debugger integration regressions."""

import io
import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.kernel import Kernel
from svstudio.waveform import read_vcd

try:
    from .support import source_files
except ImportError:
    from support import source_files


SOURCE = """
module tb;
  logic [3:0] a;
  initial begin
    a = 0;
    #2 a <= 3;
    #2 a <= 7;
    #2 $display("a=%0d", a);
    $finish;
  end
endmodule
"""


class DebuggerTests(unittest.TestCase):
    def test_pause_resume_preserves_nba_and_future_events(self):
        with source_files({"tb.sv": SOURCE}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
            output = io.StringIO()
            kernel = Kernel(compilation.design, stdout=output)
            unit = kernel.time_unit_fs
            while kernel.advance(2 * unit, budget=1):
                pass
            self.assertEqual(kernel.now, 2 * unit)
            self.assertEqual(compilation.design.signal_by_path("tb.a").value.to_uint(), 3)
            self.assertFalse(kernel.finished)
            self.assertTrue(kernel.delayed)
            while kernel.advance(3 * unit, budget=1):
                pass
            self.assertEqual(kernel.now, 3 * unit)
            self.assertEqual(compilation.design.signal_by_path("tb.a").value.to_uint(), 3)
            self.assertEqual(kernel.run(), 0)
            self.assertEqual(output.getvalue().strip(), "a=7")

    def test_vcd_scopes_aliases_and_precision(self):
        source = """$timescale 10 ps $end
$scope module tb $end
$var wire 1 ! clk $end
$scope module dut $end
$var wire 1 ! clk $end
$upscope $end
$upscope $end
$enddefinitions $end
$dumpvars
0!
$end
#15
1!
"""
        with source_files({"trace.vcd": source}) as root:
            db = read_vcd(root / "trace.vcd")
        self.assertEqual(db.timescale, "10 ps")
        self.assertEqual(db.end, 15)
        self.assertEqual(db.changes["tb.clk"], [(0, "0"), (15, "1")])
        self.assertEqual(db.changes["tb.clk"], db.changes["tb.dut.clk"])

    def test_native_window_steps_and_restarts_real_design(self):
        import tkinter as tk
        from svstudio.desktop import Debugger
        try:
            window = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        window.withdraw()
        with source_files({"tb.sv": SOURCE}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
            app = Debugger(window, compilation)
            try:
                app.step_size.set("2")
                app.step()
                self.assertFalse(app.running)
                self.assertEqual(app.kernel.now, 2 * app.kernel.time_unit_fs)
                self.assertEqual(app.kernel.design.signal_by_path("tb.a").value.to_uint(), 3)
                app.command.insert(0, "add tb.a")
                app.execute()
                self.assertIn("tb.a", app.selected)
                self.assertTrue(app.wave.find_all())
                app.restart()
                self.assertEqual(app.kernel.now, 0)
                self.assertFalse(app.kernel.started)
            finally:
                app.close()

    def test_native_source_breakpoint_and_step_source(self):
        import tkinter as tk
        from svstudio.desktop import Debugger
        try:
            window = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        window.withdraw()
        with source_files({"tb.sv": SOURCE}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
            app = Debugger(window, compilation)
            try:
                app.command.insert(0, "break line 5")
                app.execute()
                app.run()
                self.assertTrue(app.debug_control.paused)
                self.assertEqual(app.debug_control.location.line, 5)
                self.assertEqual(app.source.tag_ranges("current")[0].string, "6.0")
                app.step_source()
                self.assertTrue(app.debug_control.paused)
                self.assertEqual(app.debug_control.location.line, 6)
            finally:
                app.close()
