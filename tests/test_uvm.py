"""Real (but narrow) UVM test-phase execution, not syntax-only acceptance."""

import os
from pathlib import Path
import subprocess
import sys
import unittest

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files


TEST = """\
import uvm_pkg::*;
class Smoke extends uvm_test;
  function void build_phase(uvm_phase phase);
    $display("build=%0d", $time);
  endfunction
  function void connect_phase(uvm_phase phase);
    $display("connect=%0d", $time);
  endfunction
  virtual task run_phase(uvm_phase phase);
    phase.raise_objection(this);
    #3 $display("run=%0d", $time);
    phase.drop_objection(this);
  endtask
endclass
module tb;
  initial run_test("Smoke");
endmodule
"""


class UVMTests(unittest.TestCase):
    def test_build_connect_run_order_and_objection_held_time(self):
        compilation, kernel, output, code = run_text(TEST, top="tb")
        self.assertEqual(code, 0, str(kernel.diag.items))
        self.assertEqual(output.strip(), "build=0\nconnect=0\nrun=3")
        self.assertEqual(kernel.now, 3 * kernel.time_unit_fs)
        self.assertEqual(kernel.uvm.objections, 0)
        self.assertIn("uvm_test", compilation.design.classes)

    def test_test_selection_by_plusarg_and_missing_test_fails(self):
        text = TEST.replace('run_test("Smoke")', "run_test()")
        _, kernel, output, code = run_text(
            text, top="tb", kernel_options={"plusargs": {"UVM_TESTNAME=Smoke"}})
        self.assertEqual(code, 0, str(kernel.diag.items))
        self.assertIn("run=3", output)
        text = TEST.replace('run_test("Smoke")', 'run_test("Unknown")')
        _, kernel, _, code = run_text(text, top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("not a registered uvm_test", str(kernel.diag.items))

    def test_objection_imbalance_and_unimported_run_test_fail(self):
        text = TEST.replace("phase.raise_objection(this);", "")
        _, kernel, _, code = run_text(text, top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("must raise an objection", str(kernel.diag.items))
        text = TEST.replace("phase.raise_objection(this);", "").replace(
            "#3 $display(\"run=%0d\", $time);", "")
        _, kernel, _, code = run_text(text, top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("objection underflow", str(kernel.diag.items))
        _, kernel, _, code = run_text("module tb; initial run_test(\"Smoke\"); endmodule", top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("requires import uvm_pkg", str(kernel.diag.items))

    def test_invalid_phase_signature_and_unknown_uvm_type_rejected(self):
        text = TEST.replace("build_phase(uvm_phase phase)", "build_phase()")
        _, kernel, _, code = run_text(text, top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("requires one uvm_phase argument", str(kernel.diag.items))
        with source_files({"tb.sv": "class T extends uvm_test; endclass module tb; endmodule"}) as root:
            with self.assertRaises(DiagnosticError):
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        with source_files({
            "test.sv": "class T extends uvm_test; endclass",
            "tb.sv": "import uvm_pkg::*; module tb; initial run_test(\"T\"); endmodule",
        }) as root:
            with self.assertRaises(DiagnosticError):
                compile_sources(CompilationOptions(
                    files=[str(root / "test.sv"), str(root / "tb.sv")], top="tb"))

    def test_vcs_snapshot_and_simv_plusarg_select_test(self):
        source = TEST.replace('run_test("Smoke")', "run_test()")
        with source_files({"tb.sv": source}) as root:
            env = dict(os.environ)
            env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
            output = root / "simv"
            compiled = subprocess.run(
                [sys.executable, "-m", "svstudio", "vcs", str(root / "tb.sv"),
                 "-s", "tb", "-o", str(output)],
                cwd=root, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(compiled.returncode, 0, compiled.stdout + compiled.stderr)
            run = subprocess.run(
                [sys.executable, "-m", "svstudio", "simv", "--snapshot",
                 str(output.with_suffix(".svstudio.json")), "+UVM_TESTNAME=Smoke"],
                cwd=root, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("build=0\nconnect=0\nrun=3", run.stdout)


if __name__ == "__main__":
    unittest.main()
