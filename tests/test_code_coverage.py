"""Measured line/toggle coverage, not merely accepted -cm switches."""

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


SOURCE = """module tb;
  bit a=0;
  initial begin
    #1 a=1;
    #1 a=0;
    #1 $finish;
  end
  initial begin
    #10
    a=1;
  end
endmodule
"""


def invoke(root, *args):
    return subprocess.run([sys.executable, "-m", "svstudio", *args], cwd=root,
                          env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1])),
                          capture_output=True, text=True, timeout=20)


class CodeCoverageTests(unittest.TestCase):
    def test_line_and_toggle_db_direct_run(self):
        with source_files({"tb.sv": SOURCE}) as root:
            result = invoke(root, "run", "tb.sv", "-s", "tb", "-cm", "line+tgl",
                            "--coverage-db", "hits.json")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = json.loads((root / "hits.json").read_text(encoding="utf-8"))
            self.assertEqual(data["format"], "svstudio-coverage-v1")
            lines = {record["line"]: record["hits"] for record in data["lines"]}
            self.assertGreater(lines[4], 0)
            self.assertGreater(lines[5], 0)
            self.assertEqual(lines[10], 0)
            self.assertEqual(data["toggles"]["tb.a"], {"0->1": 1, "1->0": 1})

    def test_snapshot_inherits_coverage_and_missing_modes_fail(self):
        with source_files({"tb.sv": SOURCE}) as root:
            build = invoke(root, "vcs", "tb.sv", "-s", "tb", "-o", "simv",
                           "-cm", "line+tgl", "--coverage-db", "snapshot-hits.json")
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            run = invoke(root, "simv", "--snapshot", str(root / "simv.svstudio.json"))
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertTrue((root / "snapshot-hits.json").is_file())
            for options in (("-cm", "cond"), ("-cm", "line+branch"),
                            ("-cm", "fsm"), ("--coverage-db", "unconfigured.json")):
                with self.subTest(options=options):
                    result = invoke(root, "run", "tb.sv", *options)
                    self.assertNotEqual(result.returncode, 0)
            native = invoke(root, "vcs", "--native", "-cm", "tgl", "tb.sv")
            self.assertNotEqual(native.returncode, 0)
            self.assertIn("coverage instrumentation", native.stderr)
            debugger = invoke(root, "run", "-gui=dve", "-cm", "line", "tb.sv")
            self.assertNotEqual(debugger.returncode, 0)
            self.assertIn("interactive debugger is not implemented", debugger.stdout)

    def test_merge_sums_counts_and_rejects_different_inventories(self):
        with source_files({"tb.sv": SOURCE}) as root:
            for target in ("first.json", "second.json"):
                result = invoke(root, "run", "tb.sv", "-cm", "line+tgl",
                                "--coverage-db", target)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            merge = invoke(root, "coverage-merge", "merged.json",
                           "first.json", "second.json")
            self.assertEqual(merge.returncode, 0, merge.stderr)
            merged = json.loads((root / "merged.json").read_text(encoding="utf-8"))
            self.assertEqual(merged["toggles"]["tb.a"]["0->1"], 2)
            first = json.loads((root / "first.json").read_text(encoding="utf-8"))
            self.assertEqual(next(row["hits"] for row in merged["lines"]
                                  if row["line"] == 4),
                             2 * next(row["hits"] for row in first["lines"]
                                      if row["line"] == 4))
            mismatch = {"format": "svstudio-coverage-v1", "modes": ["tgl"],
                        "lines": [], "toggles": {}}
            (root / "mismatch.json").write_text(json.dumps(mismatch), encoding="utf-8")
            invalid = invoke(root, "coverage-merge", "invalid.json",
                             "first.json", "mismatch.json")
            self.assertNotEqual(invalid.returncode, 0)
            self.assertFalse((root / "invalid.json").exists())


if __name__ == "__main__":
    unittest.main()
