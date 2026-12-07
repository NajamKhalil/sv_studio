"""Native debugger smoke checks; skip when no desktop display is available."""

import tkinter as tk
import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.desktop import Debugger
from svstudio.product import example_files


class DebuggerTests(unittest.TestCase):
    def test_linked_views_and_wave_controls(self):
        closed = False
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no Tk display")
        try:
            compilation = compile_sources(CompilationOptions(files=example_files(), top="tb"))
            debugger = Debugger(root, compilation)
            root.update()
            self.assertTrue(debugger.objects.get_children())
            self.assertIn("module", debugger.source.get("1.0", "end"))
            self.assertEqual(debugger.views.tab(debugger.views.tabs()[0], "text"), "Source")
            self.assertEqual(debugger.views.tab(debugger.views.tabs()[1], "state"), "hidden")
            self.assertEqual(debugger.data_tabs.tab(debugger.data_tabs.tabs()[1], "state"),
                             "hidden")
            root_path = debugger.hierarchy.selection()[0]
            debugger.scope_filter.set("no_matching_scope")
            self.assertFalse(debugger.hierarchy.get_children())
            debugger.scope_filter.set("")
            self.assertEqual(debugger.hierarchy.selection()[0], root_path)
            watched = debugger.objects.get_children()[0]
            debugger.objects.selection_set(watched)
            debugger.add_watch()
            self.assertIn(watched, debugger.watched)
            self.assertEqual(debugger.data_tabs.tab(debugger.data_tabs.select(), "text"),
                             "Watch")
            debugger.step_size.set("1")
            debugger.step()
            root.update()
            signal = debugger.kernel.design.signal_by_path(watched)
            self.assertEqual(debugger.watch.item(watched, "values")[0], str(signal.value))
            debugger.restart()
            self.assertIn(watched, debugger.watched)
            self.assertTrue(debugger.watch.exists(watched))
            debugger.watch.selection_set(watched)
            debugger.remove_watch()
            self.assertFalse(debugger.watched)
            debugger.add_scope_waves()
            self.assertEqual(len(debugger.selected), len(debugger.objects.get_children()))
            self.assertEqual(debugger.views.tab(debugger.views.select(), "text"), "Wave")
            debugger.focus_source()
            self.assertEqual(debugger.views.tab(debugger.views.select(), "text"), "Source")
            debugger.command.insert(0, "time")
            debugger.execute()
            self.assertEqual(debugger.command_history.get(0), "time")
            debugger.resize_wave(2)
            self.assertEqual(debugger.zoom, 2)
            debugger.remove_wave()
            self.assertEqual(len(debugger.selected), len(debugger.objects.get_children()) - 1)
            debugger.step_size.set("1")
            debugger.step()
            root.update()
            debugger.restart()
            self.assertEqual(debugger.kernel.now, 0)
            debugger.close()
            closed = True
        finally:
            if not closed:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
