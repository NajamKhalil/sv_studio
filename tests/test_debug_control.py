"""Source pause/resume and line/signal/time breakpoint integration."""

import io
import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.debug_control import DebugController
from svstudio.kernel import Kernel
from svstudio.logic import Bits
from svstudio.signals import Signal

try:
    from .support import source_files
except ImportError:
    from support import source_files


SOURCE = """module tb;
  bit a=0;
  initial begin
    #1
    a=1;
    #1
    a=0;
    #1
    $finish;
  end
endmodule
"""


class DebugControlTests(unittest.TestCase):
    def setup_kernel(self, root, source=SOURCE):
        compilation = compile_sources(CompilationOptions(
            files=[str(root / "tb.sv")], top="tb"))
        output = io.StringIO()
        kernel = Kernel(compilation.design, stdout=output)
        return kernel, DebugController(kernel), output

    def test_line_pause_precedes_execution_and_source_step_resumes(self):
        with source_files({"tb.sv": SOURCE}) as root:
            kernel, control, output = self.setup_kernel(root)
            control.add_line(str(root / "tb.sv"), 4)
            self.assertTrue(kernel.advance())
            self.assertTrue(control.paused)
            self.assertEqual(control.location.line, 4)
            self.assertEqual(control.scope, "tb")
            self.assertEqual(str(kernel.design.signal_by_path("tb.a").value), "0")
            control.lines.clear()
            control.resume(source_step=True)
            self.assertTrue(kernel.advance())
            self.assertTrue(control.paused)
            self.assertEqual(control.location.line, 5)
            self.assertEqual(str(kernel.design.signal_by_path("tb.a").value), "0")
            control.resume(source_step=True)
            self.assertTrue(kernel.advance())
            self.assertEqual(control.location.line, 6)
            self.assertEqual(str(kernel.design.signal_by_path("tb.a").value), "1")
            control.resume()
            while kernel.advance():
                pass
            self.assertEqual(str(kernel.design.signal_by_path("tb.a").value), "0")
            self.assertEqual(kernel.exit_code, 0, output.getvalue())

    def test_signal_and_time_breakpoints(self):
        with source_files({"tb.sv": SOURCE}) as root:
            kernel, control, output = self.setup_kernel(root)
            control.add_signal("tb.a")
            self.assertTrue(kernel.advance())
            self.assertTrue(control.paused)
            self.assertEqual(control.reason, "signal tb.a")
            self.assertEqual(kernel.now, kernel.time_unit_fs)
            control.signals.clear()
            control.add_time(2)
            control.resume()
            self.assertTrue(kernel.advance())
            self.assertEqual(control.reason, "time 2")
            self.assertEqual(kernel.now, 2 * kernel.time_unit_fs)
            control.resume()
            while kernel.advance():
                pass
            self.assertEqual(kernel.exit_code, 0, output.getvalue())

    def test_invalid_breakpoints_report_errors(self):
        with source_files({"tb.sv": SOURCE}) as root:
            _, control, _ = self.setup_kernel(root)
            with self.assertRaises(ValueError):
                control.add_line("tb.sv", 0)
            with self.assertRaises(ValueError):
                control.add_signal("tb.missing")
            with self.assertRaises(ValueError):
                control.add_time(-1)

    def test_deposit_force_and_release_on_live_signal(self):
        with source_files({"tb.sv": SOURCE}) as root:
            kernel, control, output = self.setup_kernel(root)
            signal = kernel.design.signal_by_path("tb.a")
            control.set_signal("deposit", "tb.a", "1")
            self.assertEqual(str(signal.value), "1")
            control.set_signal("force", "tb.a", "0")
            self.assertEqual(str(signal.value), "0")
            while kernel.advance(kernel.time_unit_fs):
                pass
            self.assertEqual(str(signal.value), "0")  # HDL assignment blocked by force
            control.set_signal("release", "tb.a")
            self.assertEqual(str(signal.value), "1")
            control.set_signal("deposit", "tb.a", "1'b1")
            while kernel.advance(2 * kernel.time_unit_fs):
                pass
            self.assertEqual(str(signal.value), "0")  # next HDL assignment supersedes deposit
            with self.assertRaises(ValueError):
                control.set_signal("deposit", "tb.missing", "1")
            with self.assertRaises(ValueError):
                control.set_signal("force", "tb.a", "not-a-number")
            control.set_signal("force", "tb.a", "1")
            with self.assertRaises(ValueError):
                signal.deposit_value(Bits("0"))
            with self.assertRaises(ValueError):
                Signal("net", kind="wire").deposit_value(Bits("0"))
            kernel.close()


if __name__ == "__main__":
    unittest.main()
