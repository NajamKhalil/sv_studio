"""Installed resources and example-export behavior."""

import contextlib
import io
from pathlib import Path
import tempfile
import unittest

from svstudio.cli import main
from svstudio.product import export_examples


class ProductTests(unittest.TestCase):
    def test_demo_needs_no_relative_source_paths(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["demo"]), 0)
        self.assertIn("count=6", output.getvalue())
        self.assertIn("assertions: 7 passed, 0 failed", output.getvalue())

    def test_export_preserves_existing_project(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            (target / "counter_tb.sv").write_text("user work")
            with self.assertRaises(ValueError):
                export_examples(folder)
            self.assertFalse((target / "counter.sv").exists())
            self.assertEqual((target / "counter_tb.sv").read_text(), "user work")

    def test_exported_filelist_runs(self):
        with tempfile.TemporaryDirectory() as folder:
            target = export_examples(folder)
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["run", "-f", str(target / "files.f"), "-s", "tb"]), 0)
            self.assertIn("count=6", output.getvalue())
