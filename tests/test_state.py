"""Deterministic replay checkpoints verify state before continuing."""

import contextlib
import io
import json
import unittest

from svstudio import cli

try:
    from .support import source_files
except ImportError:
    from support import source_files


SOURCE = """`timescale 1ns/1ps
module tb;
  logic [3:0] q;
  initial begin
    q = 0;
    #5 q = 5;
    #5 q = 10;
    #1 $display("final=%0d", q);
    $finish;
  end
endmodule
"""


class StateTests(unittest.TestCase):
    def test_save_replay_verify_and_continue(self):
        with source_files({"tb.sv": SOURCE}) as root:
            checkpoint = root / "checkpoint.json"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(
                    cli.run_main([str(root / "tb.sv"), "--max-time", "5",
                                  "--save-state", str(checkpoint)]), 0)
            self.assertNotIn("final=", output.getvalue())
            state = json.loads(checkpoint.read_text(encoding="utf-8"))
            self.assertEqual(state["time_fs"], 5_000_000)
            self.assertEqual(state["signals"]["tb.q"]["value"], "0101")

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(cli.run_main(["--restore-state", str(checkpoint)]), 0)
            self.assertIn("checkpoint: replayed and verified 5000000 fs", output.getvalue())
            self.assertIn("final=10", output.getvalue())

    def test_replay_mismatch_is_rejected_before_continuation(self):
        with source_files({"tb.sv": SOURCE}) as root:
            checkpoint = root / "checkpoint.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    cli.run_main([str(root / "tb.sv"), "--max-time", "5",
                                  "--save-state", str(checkpoint)]), 0)
            state = json.loads(checkpoint.read_text(encoding="utf-8"))
            state["signals"]["tb.q"]["value"] = "0001"
            checkpoint.write_text(json.dumps(state), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(cli.run_main(["--restore-state", str(checkpoint)]), 1)
            self.assertIn("checkpoint replay mismatch", output.getvalue())
            self.assertNotIn("final=", output.getvalue())

    def test_restore_uses_embedded_snapshot_and_rejects_other_runtime_options(self):
        with source_files({"tb.sv": SOURCE}) as root:
            checkpoint = root / "checkpoint.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    cli.run_main([str(root / "tb.sv"), "--max-time", "5",
                                  "--save-state", str(checkpoint)]), 0)
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(
                    cli.run_main(["--restore-state", str(checkpoint),
                                  str(root / "tb.sv")]), 2)
            self.assertIn("omit source files", errors.getvalue())
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(cli.simv_main(None, ["--restore-state", str(checkpoint),
                                                      "--max-time", "6"]), 2)
            self.assertIn("cannot be combined", errors.getvalue())
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.simv_main(None, ["--restore-state", str(checkpoint)]), 0)
            self.assertIn("checkpoint: replayed and verified", output.getvalue())

    def test_invalid_checkpoints_are_diagnosed(self):
        with source_files({"bad.json": '{"format":"wrong"}'}) as root:
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(cli.run_main(["--restore-state", str(root / "bad.json")]), 2)
            self.assertIn("unsupported checkpoint format", output.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.parse_options(["--save-state=ck.json"]).save_state, "ck.json")
            self.assertEqual(cli.parse_options(["--restore-state=ck.json"]).restore_state, "ck.json")

    def test_checkpoints_are_rejected_by_gui_and_native_flows(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.run_main(["--gui", "--restore-state", "ck.json"]), 2)
        self.assertIn("batch source kernel", output.getvalue())
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(cli.run_main(["unused.sv", "--native", "--save-state", "ck.json"]), 2)
        self.assertIn("source kernel", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
