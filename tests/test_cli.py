"""Command line driver tests, including the VCS-compatible flow."""

import contextlib
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from svstudio import cli

try:
    from .support import source_files
except ImportError:  # `unittest discover -s tests` loads modules top-level.
    from support import source_files

REPO_ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def svstudio(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [PYTHON, "-m", "svstudio", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=60,
    )


class CliTests(unittest.TestCase):
    def test_run_command(self):
        source = """\
module tb;
  initial begin
    $display("hello=%0d", 7);
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": source}) as root:
            result = svstudio("run", str(root / "tb.sv"), "-s", "tb", cwd=REPO_ROOT)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("hello=7", result.stdout)

    def test_vcs_and_simv_round_trip(self):
        source = """\
module tb;
  initial begin
    $display("vcs-flow=%0d", 42);
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": source}) as root:
            simulator = root / "simv"
            compiled = svstudio(
                "vcs", str(root / "tb.sv"), "-s", "tb", "-o", str(simulator), cwd=REPO_ROOT
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr + compiled.stdout)
            self.assertTrue(simulator.exists())
            self.assertTrue((root / "simv.svstudio.json").exists())
            run = subprocess.run(
                [PYTHON, str(simulator), "--stats"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=60,
            )
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        self.assertIn("vcs-flow=42", run.stdout)
        self.assertIn("assertions: 0 passed", run.stdout)

    def test_filelist_defines_and_plusargs(self):
        counter = """\
module tb;
  localparam integer W = `WIDTH;
  initial begin
    if (W == 4 && $test$plusargs("CHECK")) $display("config-ok");
    else $display("config-bad");
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": counter, "files.f": "tb.sv\n"}) as root:
            result = svstudio(
                "-f",
                str(root / "files.f"),
                "-s",
                "tb",
                "+define+WIDTH=4",
                "+CHECK=1",
                cwd=REPO_ROOT,
            )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("config-ok", result.stdout)

    def test_help_and_version(self):
        result = svstudio("--version", cwd=REPO_ROOT)
        self.assertEqual(result.returncode, 0)
        self.assertIn("sv_studio", result.stdout)

    def test_nested_filelist_include_and_define(self):
        sources = {
            "defs.svh": "`define WIDTH 4\n",
            "tb.sv": """\
`include "defs.svh"
module tb;
  initial begin
    if (`WIDTH == 4 && `EXTRA == 3) $display("include-ok");
    else $display("include-bad");
    $finish;
  end
endmodule
""",
            "inner.f": "tb.sv\n",
            "files.f": "-f inner.f\n+define+EXTRA=3\n",
        }
        with source_files(sources) as root:
            result = svstudio(
                "-f", str(root / "files.f"), "-s", "tb",
                f"+incdir+{root}", cwd=REPO_ROOT,
            )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("include-ok", result.stdout)

    def test_parameter_override_and_timescale(self):
        source = """\
module tb #(parameter P = 2);
  initial begin
    #2 $display("p=%0d time=%0t", P, $time);
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": source}) as root:
            result = svstudio(
                "run", str(root / "tb.sv"), "-s", "tb",
                "-P", "P=9", "-timescale", "1ps/1ps", cwd=REPO_ROOT,
            )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("p=9 time=2", result.stdout)

    def test_assert_exit_and_max_time(self):
        failing = """\
module tb;
  initial begin
    assert (0);
    $finish;
  end
endmodule
"""
        with source_files({"fail.sv": failing}) as root:
            result = svstudio(
                "run", str(root / "fail.sv"), "-s", "tb",
                "--assert-exit", cwd=REPO_ROOT,
            )
        self.assertEqual(result.returncode, 1)
        self.assertIn("assertions: 0 passed, 1 failed", result.stdout)

        endless = """\
module tb;
  logic clk = 0;
  always #1 clk = ~clk;
endmodule
"""
        with source_files({"endless.sv": endless}) as root:
            result = svstudio(
                "run", str(root / "endless.sv"), "-s", "tb",
                "-max_time", "5", cwd=REPO_ROOT,
            )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_seed_determinism(self):
        source = """\
module tb;
  initial begin
    $display("r=%0d", $random);
    $finish;
  end
endmodule
"""
        outputs = []
        with source_files({"tb.sv": source}) as root:
            for _ in range(2):
                result = svstudio(
                    "run", str(root / "tb.sv"), "-s", "tb",
                    "-seed", "7", cwd=REPO_ROOT,
                )
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                outputs.append(result.stdout.strip())
        self.assertEqual(outputs[0], outputs[1])
        self.assertIn("r=", outputs[0])

    def test_log_and_run_after_compile(self):
        source = """\
module tb;
  initial begin
    $display("logged");
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": source}) as root:
            simulator = root / "simv_log"
            log = root / "compile.log"
            result = svstudio(
                "vcs", str(root / "tb.sv"), "-s", "tb",
                "-o", str(simulator), "-l", str(log), "-R", cwd=REPO_ROOT,
            )
            log_text = log.read_text(encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("logged", result.stdout)
        self.assertIn("logged", log_text)
        self.assertIn("generated", log_text)

    def test_syntax_error_is_reported(self):
        with source_files({"bad.sv": 'module tb; initial $display("oops\n'}) as root:
            result = svstudio("run", str(root / "bad.sv"), "-s", "tb", cwd=REPO_ROOT)
        self.assertEqual(result.returncode, 1)
        self.assertIn("error", result.stdout.lower())

    def test_simv_runtime_overrides(self):
        source = """\
module tb;
  initial begin
    if ($test$plusargs("CHECK")) $display("runtime-ok");
    else $display("runtime-bad");
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": source}) as root:
            simulator = root / "simv_runtime"
            compiled = svstudio(
                "vcs", str(root / "tb.sv"), "-s", "tb",
                "-o", str(simulator), cwd=REPO_ROOT,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr + compiled.stdout)
            run = subprocess.run(
                [PYTHON, str(simulator), "+CHECK=1", "--stats"],
                cwd=root, capture_output=True, text=True, timeout=60,
            )
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        self.assertIn("runtime-ok", run.stdout)
        self.assertIn("assertions: 0 passed, 0 failed", run.stdout)

    def test_parse_options_accepts_vcs_switches(self):
        cfg = cli.parse_options([
            "-sverilog", "-full64", "-debug_all", "-kdb", "-ntb", "-lca",
            "-timescale=1ns/1ps", "+vcs+lic+wait", "-gui=dve",
            "-vpd", "waves.vpd", "+CHECK=1",
        ])
        self.assertEqual(cfg.timescale, (1, "ns", 1, "ps"))
        self.assertTrue(cfg.gui)
        self.assertEqual(cfg.vcd, "waves.vpd")
        self.assertEqual(cfg.plusargs, {"CHECK=1"})

    def test_vcs_switches_and_gui_round_trip(self):
        source = """\
module tb;
  logic [3:0] a;
  initial begin
    a = 0;
    #1 a = 5;
    $display("gui-flow=%0d", a);
    $finish;
  end
endmodule
"""
        with source_files({"tb.sv": source}) as root:
            simulator = root / "simv_gui"
            compiled = svstudio(
                "vcs", "-sverilog", "-full64", "-debug_all",
                str(root / "tb.sv"), "-s", "tb", "-o", str(simulator),
                "-timescale=1ns/1ps", "+vcs+lic+wait", cwd=REPO_ROOT,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr + compiled.stdout)

            previous = Path.cwd()
            os.chdir(root)
            try:
                output = io.StringIO()
                with mock.patch.object(cli, "open_html", return_value=True) as opener:
                    with contextlib.redirect_stdout(output):
                        code = cli.simv_main(
                            str(simulator) + cli.SNAPSHOT_SUFFIX, ["-gui=dve"]
                        )
                html = root / "waves.html"
                self.assertEqual(code, 0)
                self.assertIn("gui-flow=5", output.getvalue())
                self.assertIn("GUI generated", output.getvalue())
                self.assertTrue(html.is_file())
                self.assertIn("Simulation waveform", html.read_text(encoding="utf-8"))
                opener.assert_called_once()
            finally:
                os.chdir(previous)

    def test_ucli_dump_and_dve_flow(self):
        source = """\
module tb;
  logic [1:0] state;
  initial begin
    state = 0;
    #1 state = 2;
    $display("dump-flow");
    $finish;
  end
endmodule
"""
        script = """\
dumpfile -format vpd+ wavedump.vpd
dumpvars
"""
        with source_files({"tb.sv": source, "dump.tcl": script}) as root:
            simulator = root / "simv_dump"
            compiled = svstudio(
                "vcs", str(root / "tb.sv"), "-s", "tb", "-o", str(simulator),
                cwd=REPO_ROOT,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr + compiled.stdout)

            previous = Path.cwd()
            os.chdir(root)
            try:
                dumped = subprocess.run(
                    [PYTHON, str(simulator), "-ucli", "-i", "dump.tcl"],
                    cwd=root, capture_output=True, text=True, timeout=60,
                )
                self.assertEqual(dumped.returncode, 0, dumped.stderr + dumped.stdout)
                self.assertIn("dump-flow", dumped.stdout)
                vcd = root / "wavedump.vcd"
                self.assertTrue(vcd.is_file())

                output = io.StringIO()
                with mock.patch.object(cli, "open_html", return_value=True) as opener:
                    with contextlib.redirect_stdout(output):
                        code = cli.dve_main(["-vpd", "wavedump.vpd"])
                html = root / "wavedump.html"
                self.assertEqual(code, 0)
                self.assertTrue(html.is_file())
                self.assertIn("wavedump.vcd", html.read_text(encoding="utf-8"))
                opener.assert_called_once()
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
