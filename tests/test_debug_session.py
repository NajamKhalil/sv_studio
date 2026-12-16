"""Native Tcl-style console parsing and session persistence."""

import json
import tkinter as tk
import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.debug_session import parse_command

try:
    from .support import source_files
except ImportError:
    from support import source_files


SOURCE = """module tb;
  bit a=0;
  initial begin #1 a=1; #1 a=0; #1 $finish; end
endmodule"""


class DebugSessionTests(unittest.TestCase):
    def test_tcl_list_quoting_without_script_evaluation(self):
        self.assertEqual(parse_command("session save {a path with spaces.json}"),
                         ["session", "save", "a path with spaces.json"])
        self.assertEqual(parse_command("force tb.a 1'b1"), ["force", "tb.a", "1'b1"])
        with self.assertRaises(ValueError):
            parse_command("force tb.a 1; release tb.a")
        with self.assertRaises(ValueError):
            parse_command("session save {unterminated")

    def test_gui_controls_groups_script_and_round_trip(self):
        from svstudio.desktop import Debugger
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        root.withdraw()
        with source_files({"tb.sv": SOURCE}) as directory:
            compilation = compile_sources(CompilationOptions(
                files=[str(directory / "tb.sv")], top="tb"))
            app = Debugger(root, compilation)
            try:
                app.execute_text("deposit tb.a 1")
                self.assertEqual(str(app.kernel.design.signal_by_path("tb.a").value), "1")
                app.execute_text("force tb.a 0")
                self.assertEqual(str(app.kernel.design.signal_by_path("tb.a").value), "0")
                app.execute_text("release tb.a")
                self.assertEqual(str(app.kernel.design.signal_by_path("tb.a").value), "1")
                script = directory / "setup.tcl"
                script.write_text("group create {my signals} tb.a\n"
                                  "group show {my signals}\n"
                                  "break signal tb.a\n", encoding="utf-8")
                app.execute_text(f"source {{{script}}}")
                self.assertIn("tb.a", app.selected)
                self.assertEqual(app.signal_groups["my signals"], ["tb.a"])
                app.execute_text("break time 3")
                app.execute_text("radix tb.a hex")
                app.execute_text("virtual a_copy tb.a")
                app.execute_text("slice tb.a [0:0]")
                path = directory / "session with spaces.json"
                app.execute_text(f"session save {{{path}}}")
                saved = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(saved["groups"]["my signals"], ["tb.a"])
                self.assertEqual(saved["virtual_waves"]["a_copy"], "tb.a")
                app.selected.clear()
                app.signal_groups.clear()
                app.radices.clear()
                app.virtual_waves.clear()
                app.execute_text(f"session load {{{path}}}")
                self.assertEqual(app.signal_groups["my signals"], ["tb.a"])
                self.assertIn("tb.a", app.selected)
                self.assertIn("expr:a_copy", app.selected)
                self.assertIn("tb.a[0]", app.selected)
                self.assertIn("tb.a", app.debug_control.signals)
                self.assertEqual(app.radices["tb.a"], "hex")
                self.assertEqual(app.virtual_waves["a_copy"], "tb.a")
                invalid = dict(saved, waves=["tb.missing"])
                path.write_text(json.dumps(invalid), encoding="utf-8")
                before = (list(app.selected), dict(app.signal_groups))
                app.execute_text(f"session load {{{path}}}")
                self.assertEqual((app.selected, app.signal_groups), before)
                self.assertIn("session references an unknown signal",
                              app.console.get("1.0", "end"))
                path.write_text(json.dumps(saved), encoding="utf-8")
                script.write_text("group create one tb.a\nnot-a-command\n"
                                  "group create two tb.a\n", encoding="utf-8")
                app.execute_text(f"source {{{script}}}")
                self.assertIn("error:", app.console.get("1.0", "end"))
                self.assertNotIn("two", app.signal_groups)
            finally:
                app.close()


if __name__ == "__main__":
    unittest.main()
