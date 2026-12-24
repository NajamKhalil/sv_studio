"""Memory/MDA, process/object inspectors and bounded VCS utility entry points."""

import contextlib
import io
import json
import os
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

from svstudio import cli
from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.debug_inspect import (
    inspect_objects, inspect_processes, parse_debug_literal, set_object_field,
)
from svstudio.debug_session import validate_session_startup
from svstudio.environment import describe_environment, format_environment
from svstudio.kernel import Kernel
from svstudio.logic import Bits, SignedBits
from svstudio.objects import ClassObject

try:
    from .support import source_files
except ImportError:
    from support import source_files

INSPECT_SOURCE = """\
class Packet;
  int signed value;
  bit [7:0] data;
endclass
module tb;
  logic [7:0] mem [0:3];
  initial begin
    Packet pkt;
    pkt = new();
    pkt.value = -1;
    pkt.data = 8'h0a;
    mem[0] = 8'h12;
    #5;
    pkt.value = -2;
    #5 $finish;
  end
endmodule
"""

VCD_REF = """\
$timescale 1ns $end
$scope module tb $end
$var wire 1 ! a $end
$upscope $end
$enddefinitions $end
$dumpvars
0!
$end
#5
1!
#10
0!
"""

VCD_MATCH = VCD_REF
VCD_DIFF = VCD_REF.replace("#5\n1!", "#5\n0!")


def run_cli(func, args, cwd):
    out, err = io.StringIO(), io.StringIO()
    previous = os.getcwd()
    os.chdir(cwd)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = func(list(args))
    finally:
        os.chdir(previous)
    return code, out.getvalue(), err.getvalue()


class InspectorTests(unittest.TestCase):
    def test_debug_literal_and_signed_object_field_edit(self):
        signed = parse_debug_literal("-3", 8, signed=True)
        self.assertIsInstance(signed, SignedBits)
        self.assertEqual(signed.text, "11111101")
        self.assertEqual(signed.to_int(True), -3)
        unsigned = parse_debug_literal("-1", 8)
        self.assertNotIsInstance(unsigned, SignedBits)
        self.assertEqual(unsigned.text, "11111111")
        self.assertEqual(parse_debug_literal("8'h5a", 8).text, "01011010")
        for literal in ("", "-x", "8'hgg"):
            with self.subTest(literal=literal):
                with self.assertRaises(ValueError):
                    parse_debug_literal(literal, 8)
        obj = ClassObject("Packet", fields={
            "value": Bits.from_int(-1, 32).as_signed(),
            "data": Bits.from_int(10, 8),
        })
        record = {
            "id": 1, "class_name": "Packet", "handles": ["tb.pkt"],
            "fields": {name: str(value) for name, value in obj.fields.items()},
            "field_widths": {name: value.width for name, value in obj.fields.items()},
            "object": obj,
        }
        value = set_object_field(record, "value", "-3")
        self.assertEqual(value.to_int(True), -3)
        self.assertEqual(obj.fields["value"].to_int(True), -3)
        self.assertEqual(record["fields"]["value"], "1" * 30 + "01")
        with self.assertRaises(ValueError):
            set_object_field(record, "missing", "1")

    def test_process_and_class_object_inspection_headless(self):
        with source_files({"tb.sv": INSPECT_SOURCE}) as root:
            compilation = compile_sources(CompilationOptions(
                files=[str(root / "tb.sv")], top="tb"))
        kernel = Kernel(compilation.design, stdout=io.StringIO())
        try:
            kernel.start()
            self.assertEqual(len(compilation.design.all_memories), 1)
            memory = compilation.design.memory_by_path("tb.mem")
            self.assertIs(memory, compilation.design.all_memories[0])
            self.assertEqual(str(memory.read(0)), "00010010")
            self.assertIsNone(compilation.design.memory_by_path("tb.missing"))
            rows = inspect_processes(kernel)
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["name"], "tb.initial")
            self.assertEqual(row["state"], "waiting")
            self.assertEqual(row["wait"], "delay 5 ns")
            self.assertTrue(row["location"].endswith("tb.sv:13"))
            self.assertEqual(row["scope"], "tb")
            self.assertGreater(row["steps"], 0)
            objects = inspect_objects(kernel)
            self.assertEqual(len(objects), 1)
            record = objects[0]
            self.assertEqual(record["class_name"], "Packet")
            self.assertTrue(any(handle.endswith("pkt") for handle in record["handles"]))
            self.assertEqual(record["fields"]["data"], "00001010")
            self.assertEqual(record["field_widths"]["value"], 32)
            set_object_field(record, "value", "-3")
            self.assertEqual(record["fields"]["value"], "1" * 30 + "01")
        finally:
            kernel.close()

    def test_memory_thread_object_views_and_console(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        root.withdraw()
        with source_files({"tb.sv": INSPECT_SOURCE}) as directory:
            compilation = compile_sources(CompilationOptions(
                files=[str(directory / "tb.sv")], top="tb"))
            from svstudio.desktop import Debugger
            app = Debugger(root, compilation)
            try:
                app.step_size.set("2")
                app.step()
                app.show_memory()
                root.update()
                self.assertEqual(app.memory_path.get(), "tb.mem")
                self.assertEqual(len(app.memory_table.get_children()), 4)
                self.assertEqual(
                    app.memory_table.item("0", "values")[1], "00010010")
                app.memory_radix_choice.set("Hex")
                app.refresh_memory()
                self.assertEqual(app.memory_table.item("0", "values")[1], "0x12")
                written = app.write_memory_cell("tb.mem", "1", "-3")
                self.assertEqual(str(written), "11111101")
                self.assertEqual(str(app.kernel.design.memory_by_path("tb.mem").read(1)),
                                 "11111101")
                with self.assertRaises(ValueError):
                    app.write_memory_cell("tb.mem", "9", "1")
                with self.assertRaises(ValueError):
                    app.write_memory_cell("tb.mem", "0", "bogus")
                app.show_threads()
                root.update()
                rows = app.threads_table.get_children()
                self.assertGreaterEqual(len(rows), 1)
                values = app.threads_table.item(rows[0], "values")
                self.assertEqual(values[1], "tb.initial")
                self.assertEqual(values[4], "waiting")
                app.show_objects()
                root.update()
                self.assertEqual(len(app.inspect_objects_rows), 1)
                object_root = app.inspect_objects_tree.get_children()[0]
                self.assertIn("Packet", app.inspect_objects_tree.item(
                    object_root, "values")[0])
                record = next(iter(app.inspect_objects_rows.values()))
                app.execute_text(f"object set {record['id']} value -3")
                self.assertIn("= 11111111111111111111111111111101",
                              app.console.get("1.0", "end"))
                app.memory_radix_choice.set("Binary")
                app.execute_text("memory list")
                app.execute_text("memory show tb.mem")
                app.execute_text("memory set tb.mem 0 8'hA5")
                app.execute_text("memory get tb.mem 0")
                app.execute_text("threads")
                app.execute_text("objects")
                console = app.console.get("1.0", "end")
                self.assertIn("tb.mem [0:3] width=8 size=4", console)
                self.assertIn("memory view: tb.mem", console)
                self.assertIn("memory tb.mem[0] = 10100101", console)
                self.assertIn("tb.mem[0] = 10100101", console)
                self.assertIn("thread 0: tb.initial", console)
                self.assertIn("object ", console)
            finally:
                app.close()
        try:
            root.destroy()
        except tk.TclError:
            pass


class UtilityCliTests(unittest.TestCase):
    def test_environment_variable_defaults_and_report(self):
        variables = {
            "VCS_HOME": "/opt/vcs", "VC_HOME": "/opt/vc",
            "VCS_LOG": "from_env.log", "VCS_CC": "custom-cc",
            "SNPS_SIM_DEFAULT_GUI": "dve",
        }
        with mock.patch.dict(os.environ, variables, clear=True):
            cfg = cli.parse_options(["tb.sv"])
            self.assertEqual(cfg.log, "from_env.log")
            self.assertTrue(cfg.gui)
            self.assertFalse(cfg.cc)
            explicit = cli.parse_options(["tb.sv", "-l", "explicit.log"])
            self.assertEqual(explicit.log, "explicit.log")
            native = cli.parse_options(["--native", "tb.sv"])
            self.assertTrue(native.native)
            self.assertEqual(native.cc, "custom-cc")
        with mock.patch.dict(os.environ, {"SNPS_SIM_DEFAULT_GUI": "none"}, clear=True):
            self.assertFalse(cli.parse_options(["tb.sv"]).gui)
        with mock.patch.dict(os.environ, {"SNPS_SIM_DEFAULT_GUI": "verdi"}, clear=True):
            with self.assertRaises(cli.CliError) as caught:
                cli.parse_options(["tb.sv"])
            self.assertIn("SNPS_SIM_DEFAULT_GUI", str(caught.exception))
        rows = dict((name, value) for name, value, _ in describe_environment({
            "VCS_HOME": "/opt/vcs", "VCS_LOG": "log.txt"}))
        self.assertEqual(rows["VCS_HOME"], "/opt/vcs")
        self.assertEqual(rows["VCS_LOG"], "log.txt")
        self.assertEqual(rows["SNPS_SIM_DEFAULT_GUI"], "(unset)")
        text = format_environment({"VCS_HOME": "/opt/vcs"})
        self.assertIn("Environment compatibility", text)
        self.assertIn("VCS_HOME = /opt/vcs", text)

    def test_vlogan_analysis_summary_and_guards(self):
        source = "module tb;\n  logic [3:0] a;\n  initial a = 4'h5;\nendmodule\n"
        with source_files({"tb.sv": source}) as root:
            code, out, err = run_cli(
                cli.vlogan_main, [str(root / "tb.sv"), "-s", "tb",
                                  "-work", "worklib"], root)
            self.assertEqual(code, 0, err + out)
            self.assertIn("analyzed 1 source file(s)", out)
            summary = json.loads((root / "worklib.svstudio.json").read_text(
                encoding="utf-8"))
            self.assertEqual(summary["format"], "svstudio-analysis-v1")
            self.assertEqual(summary["top"], "tb")
            self.assertEqual(summary["modules"], ["tb"])
            self.assertIn("not a Synopsys VCS work library", summary["note"])
            code, out, _ = run_cli(cli.vlogan_main, ["--help"], root)
            self.assertEqual(code, 0)
            self.assertIn("not a Synopsys VCS work library", out)
            code, _, err = run_cli(
                cli.vlogan_main, [str(root / "tb.sv"), "-gui=dve"], root)
            self.assertEqual(code, 2)
            self.assertIn("analysis-only", err)
            code, _, err = run_cli(cli.vlogan_main, [], root)
            self.assertEqual(code, 2)
            self.assertIn("no source files", err)
            broken = root / "broken.sv"
            broken.write_text("module broken(;\n", encoding="utf-8")
            code, out, _ = run_cli(
                cli.vlogan_main, [str(broken), "-work", "bad"], root)
            self.assertEqual(code, 1)
            self.assertIn("error", out.lower())
            self.assertFalse((root / "bad.svstudio.json").exists())
            with self.assertRaises(cli.CliError):
                cli.parse_options(["tb.sv", "-work", "lib"])
            cfg = cli.parse_options(["tb.sv", "-work", "lib"], allow_work=True)
            self.assertEqual(cfg.work, "lib")

    def test_urg_reports_from_files_directory_and_json(self):
        with source_files({
            "dbs/first.json": json.dumps({
                "format": "svstudio-coverage-v1", "modes": ["line", "tgl"],
                "lines": [{"file": "tb.sv", "line": 1, "hits": 2},
                          {"file": "tb.sv", "line": 2, "hits": 0}],
                "toggles": {"tb.a": {"0->1": 1}},
            }),
            "dbs/second.json": json.dumps({
                "format": "svstudio-coverage-v1", "modes": ["line", "tgl"],
                "lines": [{"file": "tb.sv", "line": 1, "hits": 1},
                          {"file": "tb.sv", "line": 2, "hits": 3}],
                "toggles": {"tb.a": {"1->0": 2}},
            }),
            "dbs/note.json": json.dumps({"unrelated": True}),
        }) as root:
            first = root / "dbs" / "first.json"
            code, out, err = run_cli(cli.urg_main, [str(first)], root)
            self.assertEqual(code, 0, err)
            self.assertIn("not Synopsys URG HTML/VDB", out)
            self.assertIn("Line coverage: 1/2", out)
            self.assertIn("Toggle coverage: 1/1", out)
            code, out, err = run_cli(
                cli.urg_main, [str(first), "-format", "json"], root)
            self.assertEqual(code, 0, err)
            report = json.loads(out)
            self.assertEqual(report["format"], "svstudio-urg-report-v1")
            self.assertEqual(report["line"]["covered"], 1)
            self.assertEqual(report["line"]["total"], 2)
            code, out, err = run_cli(
                cli.urg_main,
                ["-dir", str(root / "dbs"), "-format=json",
                 "-report", str(root / "out")], root)
            self.assertEqual(code, 0, err)
            self.assertIn("wrote", out)
            merged = json.loads((root / "out" / "urg_report.json").read_text(
                encoding="utf-8"))
            self.assertEqual(merged["line"]["covered"], 2)
            self.assertEqual(merged["line"]["total"], 2)
            self.assertEqual(merged["toggle"]["total"], 2)
            self.assertEqual(merged["toggle"]["covered"], 2)
            code, _, err = run_cli(cli.urg_main, [str(root / "missing.json")], root)
            self.assertEqual(code, 1)
            self.assertIn("not found", err)
            code, _, err = run_cli(
                cli.urg_main, [str(first), "-format", "html"], root)
            self.assertEqual(code, 2)
            self.assertIn("unsupported report format", err)
            code, out, _ = run_cli(cli.urg_main, ["--help"], root)
            self.assertEqual(code, 0)
            self.assertIn("not Synopsys URG HTML", out)

    def test_session_startup_validation_and_descriptor(self):
        valid = {
            "format": "svstudio-native-session-v1",
            "waves": [], "watches": [], "groups": {},
            "breakpoints": {"lines": [], "signals": [], "times": []},
            "zoom": 1, "scope": "", "window_geometry": "1280x800",
            "active_view": 0,
        }
        with source_files({
            "empty.tcl": "",
            "setup.tcl": "# comment\ngroup create g tb.a\n",
            "bad.tcl": "run 1\n",
            "bad.json": "{not json",
            "wrong.json": "{}",
            "session.json": json.dumps(valid),
        }) as root:
            self.assertEqual(validate_session_startup(str(root / "empty.tcl")),
                             {"kind": "empty", "data": None, "commands": []})
            script = validate_session_startup(str(root / "setup.tcl"))
            self.assertEqual(script["kind"], "script")
            self.assertEqual(script["commands"],
                             [["group", "create", "g", "tb.a"]])
            data = validate_session_startup(str(root / "session.json"))
            self.assertEqual(data["kind"], "json")
            self.assertEqual(data["data"]["format"],
                             "svstudio-native-session-v1")
            for invalid in ("bad.tcl", "bad.json", "wrong.json", "missing.tcl"):
                with self.subTest(invalid=invalid):
                    with self.assertRaises(ValueError):
                        validate_session_startup(str(root / invalid))
            code, out, err = run_cli(
                cli.dve_main, ["-session", str(root / "empty.tcl")], root)
            self.assertEqual((code, out, err), (0, "", ""))
            code, _, err = run_cli(
                cli.dve_main, ["-session", str(root / "session.json")], root)
            self.assertEqual(code, 0, err)
            code, _, err = run_cli(
                cli.dve_main, ["-session", str(root / "bad.tcl")], root)
            self.assertEqual(code, 2)
            self.assertIn("dve:", err)
            code, _, err = run_cli(cli.dve_main, ["-session"], root)
            self.assertEqual(code, 2)
            self.assertIn("missing value", err)
            trace = root / "trace.vcd"
            trace.write_text(VCD_REF, encoding="utf-8")
            seen = []
            with mock.patch(
                    "svstudio.desktop.launch_waveform",
                    side_effect=lambda path, session_data=None: seen.append(
                        (path, session_data))):
                code, out, err = run_cli(
                    cli.dve_main,
                    ["-session", str(root / "session.json"), str(trace)], root)
                self.assertEqual((code, out, err), (0, "", ""))
                self.assertEqual(seen[-1][0], trace)
                self.assertEqual(seen[-1][1]["waves"], [])
                code, out, err = run_cli(
                    cli.dve_main,
                    ["-session", str(root / "setup.tcl"), str(trace)], root)
                self.assertEqual(code, 0)
                self.assertEqual(seen[-1][0], trace)
                self.assertIsNone(seen[-1][1])
                self.assertIn("without applying them", err)

    def test_unsupported_vpd_converters(self):
        for func, name in ((cli.vcd2vpd_main, "vcd2vpd"),
                           (cli.vpd2vcd_main, "vpd2vcd")):
            with self.subTest(tool=name):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = func(["in.vcd", "out.vpd"])
                self.assertEqual(code, 2)
                self.assertIn("not implemented", err.getvalue())
                self.assertIn("unsupported", err.getvalue())
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = func(["--help"])
                self.assertEqual(code, 0)
                self.assertIn("not implemented", out.getvalue())


class WaveIndexAndMultiCompareTests(unittest.TestCase):
    def test_value_at_uses_time_ordered_lookup(self):
        from svstudio.waveform import value_at
        changes = [(0, "0"), (10, "1"), (20, "x"), (30, "0")]
        self.assertEqual(value_at(changes, 0), "0")
        self.assertEqual(value_at(changes, 9), "0")
        self.assertEqual(value_at(changes, 10), "1")
        self.assertEqual(value_at(changes, 25), "x")
        self.assertEqual(value_at(changes, 100), "0")
        self.assertIsNone(value_at([(10, "1")], 5))

    def test_compare_baseline_against_multiple_databases(self):
        from svstudio.waveform import (
            compare_wave_database_set, read_vcd,
        )
        with source_files({
            "ref.vcd": VCD_REF, "same.vcd": VCD_MATCH, "diff.vcd": VCD_DIFF,
        }) as root:
            ref = read_vcd(root / "ref.vcd")
            report = compare_wave_database_set(
                "ref.vcd", ref,
                [("same.vcd", read_vcd(root / "same.vcd")),
                 ("diff.vcd", read_vcd(root / "diff.vcd"))])
            self.assertFalse(report.ok)
            self.assertEqual(len(report.reports), 2)
            self.assertEqual(report.differences, 1)
            self.assertTrue(report.reports[0].ok)
            self.assertFalse(report.reports[1].ok)
            with self.assertRaises(ValueError):
                compare_wave_database_set("ref.vcd", ref, [])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["wave-compare", str(root / "ref.vcd"),
                                 str(root / "same.vcd"), str(root / "diff.vcd")])
            self.assertEqual(code, 1)
            text = out.getvalue()
            self.assertIn("Waveform compare set: DIFFERENT", text)
            same_label = f"[{root / 'same.vcd'}]"
            diff_label = f"[{root / 'diff.vcd'}]"
            self.assertIn(same_label, text)
            self.assertIn("Waveform compare: MATCH", text)
            self.assertIn("DIFFERENT", text.split(diff_label)[1])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["wave-compare", str(root / "ref.vcd"),
                                 str(root / "same.vcd"), str(root / "same.vcd")])
            self.assertEqual(code, 0)
            self.assertIn("Waveform compare set: MATCH", out.getvalue())

    def test_wave_viewer_session_restore_and_multi_compare(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"desktop display unavailable: {exc}")
        root.withdraw()
        try:
            with source_files({
                "ref.vcd": VCD_REF, "same.vcd": VCD_MATCH,
                "diff.vcd": VCD_DIFF,
            }) as directory:
                from svstudio.desktop import WaveViewer
                viewer = WaveViewer(root, directory / "ref.vcd")
                viewer.apply_session_data({
                    "waves": ["tb.a", "tb.missing"], "zoom": 2,
                    "radices": {"tb.a": "hex", "tb.missing": "hex"},
                    "breakpoints": {}, "groups": {},
                })
                root.update()
                self.assertEqual(viewer.tree.selection(), ("tb.a",))
                self.assertEqual(viewer.zoom, 2)
                self.assertEqual(viewer.radices, {"tb.a": "hex"})
                self.assertTrue(viewer.canvas.find_all())
                report, text = viewer.compare_vcd_paths([
                    directory / "same.vcd", directory / "diff.vcd"])
                self.assertFalse(report.ok)
                self.assertEqual(len(report.reports), 2)
                self.assertIn("Waveform compare set: DIFFERENT", text)
                self.assertIn("Waveform compare: DIFFERENT", text)
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass


if __name__ == "__main__":
    unittest.main()
