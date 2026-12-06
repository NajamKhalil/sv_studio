"""On-demand library lookup through CLI, filelists and snapshots."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .support import source_files
except ImportError:
    from support import source_files


def run(*args, cwd):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    return subprocess.run([sys.executable, "-m", "svstudio", *map(str, args)],
                          cwd=cwd, env=env, text=True, capture_output=True, timeout=60)


class LibraryTests(unittest.TestCase):
    TOP = """module tb; wire result; cell u(result); initial begin #1;
             $display("result=%b", result); $finish; end endmodule"""

    def test_directory_lookup_custom_extensions_and_unused_file(self):
        files = {"tb.sv": self.TOP,
                 "lib/cell.sv": "module cell(output logic o); assign o=1'b1; endmodule",
                 "lib/unused.sv": "this is invalid SystemVerilog"}
        with source_files(files) as root:
            result = run("run", root / "tb.sv", "-s", "tb", "-y",
                         root / "lib", "+libext+.sv", cwd=root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("result=1", result.stdout)

    def test_default_v_extension_and_recursive_lookup(self):
        files = {"tb.sv": self.TOP,
                 "lib/cell.v": "module cell(output wire o); leaf u(); assign o=1'b1; endmodule",
                 "lib/leaf.v": "module leaf; endmodule"}
        with source_files(files) as root:
            result = run("run", root / "tb.sv", "-s", "tb", "-y",
                         root / "lib", cwd=root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("result=1", result.stdout)

    def test_v_file_selects_only_required_module(self):
        files = {"tb.sv": self.TOP,
                 "lib.sv": """module unused; initial $display("BAD"); endmodule
                             module cell(output wire o); assign o=1'b1; endmodule"""}
        with source_files(files) as root:
            result = run("run", root / "tb.sv", "-s", "tb",
                         "-v", root / "lib.sv", cwd=root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("result=1", result.stdout)
        self.assertNotIn("BAD", result.stdout)

    def test_extension_precedence_and_missing_module(self):
        files = {"tb.sv": self.TOP,
                 "lib/cell.v": "module cell(output wire o); assign o=1'b0; endmodule",
                 "lib/cell.sv": "module cell(output wire o); assign o=1'b1; endmodule"}
        with source_files(files) as root:
            result = run("run", root / "tb.sv", "-s", "tb", "-y", root / "lib",
                         "+libext+.sv+.v", cwd=root)
            missing = run("run", root / "tb.sv", "-s", "tb", "-y", root / "lib",
                          "+libext+.vh", cwd=root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("result=1", result.stdout)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("cell", missing.stdout)

    def test_explicit_source_precedes_library(self):
        files = {"tb.sv": self.TOP,
                 "cell.sv": "module cell(output wire o); assign o=1'b1; endmodule",
                 "lib/cell.v": "module cell(output wire o); assign o=1'b0; endmodule"}
        with source_files(files) as root:
            result = run("run", root / "tb.sv", root / "cell.sv",
                         "-s", "tb", "-y", root / "lib", cwd=root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("result=1", result.stdout)

    def test_snapshot_round_trip_with_library_settings(self):
        files = {"tb.sv": self.TOP,
                 "lib/cell.sv": "module cell(output wire o); assign o=1'b1; endmodule"}
        with source_files(files) as root:
            built = run("vcs", root / "tb.sv", "-s", "tb", "-o", root / "simv",
                        "-y", root / "lib", "+libext+.sv", cwd=root)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            data = json.loads((root / "simv.svstudio.json").read_text())
            self.assertEqual(data["compile"]["extensions"], [".sv"])
            result = run("simv", "--snapshot", root / "simv.svstudio.json", cwd=root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("result=1", result.stdout)

    def test_filelist_relative_library_and_validation(self):
        files = {"tb.sv": self.TOP, "lib/cell.v":
                 "module cell(output wire o); assign o=1'b1; endmodule",
                 "args.f": "tb.sv\n-y lib\n"}
        with source_files(files) as root:
            result = run("run", "-f", root / "args.f", "-s", "tb", cwd=root)
            missing = run("run", root / "tb.sv", "-s", "tb", "-y",
                          root / "absent", cwd=root)
            invalid = run("run", root / "tb.sv", "+libext+bad", cwd=root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("result=1", result.stdout)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("library directory not found", missing.stdout)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertIn("invalid +libext", invalid.stderr)


if __name__ == "__main__":
    unittest.main()
