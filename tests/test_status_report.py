"""Status report freshness and safe offline rendering."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.update_status import render_status, update


class StatusReportTests(unittest.TestCase):
    def setUp(self):
        self.matrix = {
            "meta": {"date": "2026-12-05", "warning": "Not certified",
                     "scoring": {"implemented": 1, "partial": 0.5}},
            "areas": [{"name": "HDL", "features": [
                {"name": "<script>alert(1)</script>", "status": "partial", "note": "A & B"},
            ]}],
        }

    def test_report_escapes_source_and_shows_inventory_evidence(self):
        html = render_status(self.matrix, "Next: <unsafe>", {"results": [{"status": "MATCH"}]})
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("Next: &lt;unsafe&gt;", html)
        self.assertIn("50.0% weighted inventory score", html)
        self.assertIn("MATCH: 1", html)

    def test_generation_and_stale_check_cover_all_sources(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs/audit").mkdir(parents=True)
            (root / "svstudio/resources").mkdir(parents=True)
            matrix = root / "docs/audit/feature_matrix.json"
            matrix.write_text(json.dumps(self.matrix), encoding="utf-8")
            handoff = root / "DEVELOPMENT_STATUS.md"
            handoff.write_text("First milestone", encoding="utf-8")
            probes = root / "docs/audit/probe_results.json"
            probes.write_text('{"results": []}', encoding="utf-8")
            self.assertFalse(update(root, check=True))
            self.assertFalse((root / "STATUS.html").exists())
            update(root)
            self.assertTrue(update(root, check=True))
            for source, content in (
                (handoff, "Second milestone"),
                (probes, '{"results": [{"status": "MATCH"}]}'),
                (matrix, json.dumps({**self.matrix, "meta": {
                    **self.matrix["meta"], "date": "2026-12-06"}})),
            ):
                source.write_text(content, encoding="utf-8")
                self.assertFalse(update(root, check=True))
                update(root)
                self.assertTrue(update(root, check=True))
            self.assertEqual(
                matrix.read_text(encoding="utf-8"),
                (root / "svstudio/resources/feature_matrix.json").read_text(encoding="utf-8"),
            )
