"""Native DVE-style desktop chrome, views and dialog regressions."""

import tkinter as tk
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.desktop import Debugger, WaveViewer
from svstudio.product import example_files

try:
    from .support import source_files
except ImportError:
    from support import source_files


def _descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from _descendants(child)


class DveUiTests(unittest.TestCase):
    def test_menus_views_dialogs_and_toggles(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        root.withdraw()
        try:
            compilation = compile_sources(CompilationOptions(
                files=example_files(), top="tb"))
            app = Debugger(root, compilation)
            root.update()
            labels = [app.menu.entrycget(index, "label")
                      for index in range(app.menu.index("end") + 1)]
            self.assertEqual(labels, ["File", "Edit", "View", "Simulator",
                                      "Signal", "Scope", "Trace", "Window", "Help"])
            self.assertTrue(app.source.tag_ranges("keyword"))
            self.assertTrue(app.source.tag_ranges("lineno"))
            self.assertEqual(app.views.tab(app.views.tabs()[1], "state"), "hidden")
            rows = app.objects.get_children()
            self.assertGreaterEqual(len(rows), 2)
            app.objects.selection_set(rows[:2])
            app.add_wave()
            app.add_to_list()
            app.add_watch()
            self.assertIn("Group1", app.wave_table.get_children())
            self.assertEqual(len(app.list_signals), 2)
            for show in (app.show_schematic, app.show_assertions, app.show_list):
                show()
                root.update()
            app.draw_schematic()
            self.assertTrue(app.schematic_canvas.find_all())
            app.show_list()
            root.update()
            self.assertGreater(len(app.list_table.get_children()), 0)
            app.focus_source()
            for toggle in (app.toggle_console, app.toggle_hierarchy, app.toggle_objects):
                toggle()
                root.update()
                toggle()
                root.update()
            # Non-modal dialogs open without requiring event-loop input.
            for open_dialog in (
                    app.open_search_dialog, app.set_bus_dialog,
                    app.set_expressions_dialog, app.signal_groups_dialog,
                    app.set_breakpoint_dialog, app.breakpoints_dialog,
                    app.simulator_setup_dialog, app.compare_dialog,
                    lambda: app.force_dialog("deposit")):
                open_dialog()
                root.update()
                for child in list(root.winfo_children()):
                    if isinstance(child, tk.Toplevel):
                        child.destroy()
            app.close()
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass

    def test_trace_drivers_and_loads(self):
        source = ("module tb;\n"
                  "  logic a, b, c;\n"
                  "  assign b = a;\n"
                  "  assign c = b;\n"
                  "  initial begin a = 0; #1 a = 1; #1 $finish; end\n"
                  "endmodule\n")
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        root.withdraw()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "tb.sv"
            path.write_text(source, encoding="utf-8")
            compilation = compile_sources(CompilationOptions(
                files=[str(path)], top="tb"))
            app = Debugger(root, compilation)
            root.update()
            try:
                app.objects.selection_set(["tb.b"])
                app.trace_selected("drivers")
                root.update()
                win = root.winfo_children()[-1]
                table = next(widget for widget in _descendants(win)
                             if widget.winfo_class() == "Treeview")
                values = [table.item(row, "values")
                          for row in table.get_children()]
                self.assertIn("tb.a", [value[1] for value in values])
                self.assertEqual(values[0][0], "driver")
                win.destroy()
                app.trace_selected("loads")
                root.update()
                win = root.winfo_children()[-1]
                table = next(widget for widget in _descendants(win)
                             if widget.winfo_class() == "Treeview")
                values = [table.item(row, "values")
                          for row in table.get_children()]
                self.assertIn("tb.c", [value[1] for value in values])
                self.assertEqual(values[0][0], "load")
                win.destroy()
            finally:
                app.close()

    def test_wave_viewer_dve_chrome(self):
        vcd = ("$timescale 1 ns $end\n$scope module tb $end\n"
               "$var wire 4 ! data $end\n$upscope $end\n"
               "$enddefinitions $end\n#0\nb0000 !\n#2\nb1111 !\n")
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        root.withdraw()
        try:
            with source_files({"trace.vcd": vcd}) as directory:
                app = WaveViewer(root, directory / "trace.vcd")
                self.assertTrue(str(root.title()).startswith("DVE -"))
                labels = [app.root.nametowidget(app.root["menu"]).entrycget(
                    index, "label")
                    for index in range(app.root.nametowidget(
                        app.root["menu"]).index("end") + 1)]
                self.assertEqual(labels, ["File", "Edit", "View", "Signal",
                                          "Window", "Help"])
                self.assertEqual(app.canvas.cget("background"), "#000000")
                app.tree.selection_set("tb.data")
                app.set_marker("A", 0)
                app.set_marker("B", 2)
                self.assertEqual(app.markers.delta(), 2)
                self.assertEqual(len(app.canvas.find_withtag("marker_A")), 1)
                self.assertEqual(app.tree.item("tb.data", "values")[0], "1111")
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass


if __name__ == "__main__":
    unittest.main()
