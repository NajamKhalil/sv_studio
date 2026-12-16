"""Integral waveform formatting and real transition measurements."""

import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.wave_controls import Markers, find_transition, format_value

try:
    from .support import source_files
except ImportError:
    from support import source_files


class WaveControlsTests(unittest.TestCase):
    def test_format_known_signed_and_unknown_vectors(self):
        self.assertEqual(format_value("11111111", "signed"), "-1")
        self.assertEqual(format_value("11111111", "unsigned"), "255")
        self.assertEqual(format_value("00001111", "hex"), "0x0f")
        self.assertEqual(format_value("111111", "octal"), "0o77")
        self.assertEqual(format_value("10xz", "binary"), "10xz")
        self.assertEqual(format_value("10xz", "hex"), "0xx")
        self.assertEqual(format_value("10xz", "signed"), "X")
        self.assertEqual(format_value("zzzz", "unsigned"), "Z")
        with self.assertRaises(ValueError):
            format_value("1001", "float")

    def test_markers_and_edge_value_search(self):
        changes = [(0, "0"), (3, "1"), (5, "x"), (5, "0"),
                   (8, "1"), (12, "0")]
        self.assertEqual(find_transition(changes, 0, "rise"), 3)
        self.assertEqual(find_transition(changes, 3, "edge"), 5)
        self.assertEqual(find_transition(changes, 3, "fall"), 12)
        self.assertEqual(find_transition(changes, 3, "value", "x"), 5)
        self.assertEqual(find_transition(changes, 5, "value", "0"), 12)
        self.assertIsNone(find_transition(changes, 12, "edge"))
        markers = Markers()
        with self.assertRaises(ValueError):
            markers.delta()
        markers.set("A", 3, 12)
        markers.set("B", 12, 12)
        self.assertEqual(markers.delta(), 9)
        with self.assertRaises(ValueError):
            markers.set("B", 13, 12)

    def test_native_live_view_measure_and_format(self):
        import tkinter as tk
        from svstudio.desktop import Debugger
        source = ("module tb;\n"
                  "  logic [7:0] a;\n"
                  "  initial begin a = 8'hff; #2 a = 8'h01; #3 a = 8'h00; $finish; end\n"
                  "endmodule\n")
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        root.withdraw()
        with source_files({"tb.sv": source}) as directory:
            compilation = compile_sources(CompilationOptions(
                files=[str(directory / "tb.sv")], top="tb"))
            app = Debugger(root, compilation)
            try:
                app.execute_text("radix tb.a signed")
                while app.kernel.advance(5 * app.kernel.time_unit_fs):
                    pass
                app.refresh()
                self.assertEqual(app.radices["tb.a"], "signed")
                app.execute_text("find tb.a value 8'h01")
                self.assertEqual(app.cursor_time, 2 * app.kernel.time_unit_fs)
                app.execute_text("marker A 2")
                app.execute_text("marker B 5")
                self.assertEqual(app.markers.delta(), 3 * app.kernel.time_unit_fs)
                self.assertIn("B - A: 3", app.measurement.get())
                app.execute_text("delta")
                self.assertIn("B - A = 3", app.console.get("1.0", "end"))
                self.assertEqual(len(app.wave.find_withtag("marker_A")), 1)
            finally:
                app.close()

    def test_native_vcd_view_search_markers_and_radix(self):
        import tkinter as tk
        from svstudio.desktop import WaveViewer
        vcd = ("$timescale 1 ns $end\n$scope module tb $end\n"
               "$var wire 4 ! data $end\n$upscope $end\n$enddefinitions $end\n"
               "#0\nb0000 !\n#2\nb1111 !\n#5\nb0101 !\n")
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        root.withdraw()
        with source_files({"trace.vcd": vcd}) as directory:
            app = WaveViewer(root, directory / "trace.vcd")
            try:
                app.tree.selection_set("tb.data")
                app.search_kind.set("value")
                app.search_value.insert(0, "1111")
                app.find_next()
                self.assertEqual(app.cursor_time, 2)
                app.set_marker("A")
                app.set_marker("B", 5)
                self.assertEqual(app.markers.delta(), 3)
                app.radix.set("hex")
                app.set_radix()
                self.assertEqual(app.radices["tb.data"], "hex")
                self.assertEqual(len(app.canvas.find_withtag("marker_A")), 1)
            finally:
                root.destroy()

    def test_bus_expansion_slice_and_virtual_wave_expression(self):
        import tkinter as tk
        from svstudio.desktop import Debugger
        source = (
            "module tb;\n"
            "  logic [3:0] a;\n"
            "  logic b;\n"
            "  initial begin a = 4'h0; b = 0; #1 a = 4'ha; b = 1; #1 a = 4'h5; b = 0; #1 $finish; end\n"
            "endmodule\n")
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        root.withdraw()
        with source_files({"tb.sv": source}) as directory:
            compilation = compile_sources(CompilationOptions(
                files=[str(directory / "tb.sv")], top="tb"))
            app = Debugger(root, compilation)
            try:
                app.execute_text("virtual diff tb.a[3] ^ tb.b")
                app.execute_text("slice tb.a [1:0]")
                app.execute_text("expand tb.a")
                self.assertIn("expr:diff", app.selected)
                self.assertIn("tb.a[1:0]", app.selected)
                self.assertIn("tb.a[3]", app.selected)
                while app.kernel.advance(3 * app.kernel.time_unit_fs):
                    pass
                app.refresh()
                diff = app.wave_changes("expr:diff")
                self.assertEqual([value for _, value in diff], ["0"])  # 0^0, 1^1, 0^0
                low = app.wave_changes("tb.a[1:0]")
                self.assertEqual([value for _, value in low], ["00", "10", "01"])
                app.execute_text("virtual top tb.a[3]")
                self.assertIn("expr:top", app.selected)
                top = app.wave_changes("expr:top")
                self.assertEqual([value for _, value in top], ["0", "1", "0"])
                app.execute_text("find expr:top value 1")
                self.assertEqual(app.cursor_time, 1 * app.kernel.time_unit_fs)
                app.execute_text("radix tb.a[1:0] hex")
                self.assertEqual(app.radices["tb.a[1:0]"], "hex")
            finally:
                app.close()


if __name__ == "__main__":
    unittest.main()
