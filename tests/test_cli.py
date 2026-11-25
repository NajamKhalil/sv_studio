"""Command line driver tests, including the VCS-compatible flow."""

import subprocess
import sys
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
