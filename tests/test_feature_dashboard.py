"""Headless checks for the live feature dashboard scoring."""

import unittest

from svstudio.feature_dashboard import load_matrix, probe_summary, score_matrix
from svstudio.product import resource_path


class FeatureDashboardTests(unittest.TestCase):
    def test_matrix_scores_and_counts(self):
        matrix = load_matrix(resource_path("svstudio/resources/feature_matrix.json"))
        score = score_matrix(matrix)
        self.assertGreater(score["total_features"], 100)
        self.assertGreaterEqual(score["overall"], 0.0)
        self.assertLessEqual(score["overall"], 100.0)
        self.assertEqual(len(score["areas"]), len(matrix["areas"]))
        self.assertEqual(sum(score["counts"].values()), score["total_features"])
        for area in score["areas"]:
            self.assertGreaterEqual(area["percent"], 0.0)
            self.assertLessEqual(area["percent"], 100.0)

    def test_scoring_weights(self):
        matrix = {
            "meta": {"scoring": {"implemented": 1.0, "partial": 0.5, "missing": 0.0}},
            "areas": [{"name": "x", "features": [
                {"name": "a", "status": "implemented", "weight": 2},
                {"name": "b", "status": "partial", "weight": 1},
                {"name": "c", "status": "missing", "weight": 1},
            ]}],
        }
        score = score_matrix(matrix)
        self.assertEqual(score["overall"], 62.5)
        self.assertEqual(score["areas"][0]["percent"], 62.5)

    def test_probe_summary(self):
        summary = probe_summary(resource_path("svstudio/resources/probe_results.json"))
        self.assertIn("MATCH", summary)
        self.assertGreater(sum(summary.values()), 0)


if __name__ == "__main__":
    unittest.main()
