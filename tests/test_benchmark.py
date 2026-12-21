"""Benchmark correctness gates and isolated command/report regressions."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from svstudio import benchmark


class BenchmarkTests(unittest.TestCase):
    def test_workloads_execute_and_separate_memory_measurement(self):
        for case in benchmark.CASES:
            with self.subTest(case=case):
                sample = benchmark.run_sample(case, 3, 5)
                self.assertTrue(sample["validated"])
                self.assertEqual(sample["simulated_time_fs"], 6_000_000)
                self.assertEqual(sample["signals"], 4 if case == "fanout" else 3)
                memory = benchmark.run_sample(case, 3, 5, memory=True)
                self.assertEqual(sample["source_sha256"], memory["source_sha256"])
                self.assertGreater(memory["peak_traced_python_bytes"], 0)
                self.assertNotIn("simulate_seconds", memory)
                self.assertNotIn("peak_traced_python_bytes", sample)

    def test_incorrect_values_time_and_runtime_errors_fail_validation(self):
        kernel = SimpleNamespace(
            now=6, time_unit_fs=1,
            diag=SimpleNamespace(has_errors=lambda: False),
            design=SimpleNamespace(signal_by_path=lambda path:
                                   SimpleNamespace(value=SimpleNamespace(to_uint=lambda: 4))))
        with self.assertRaisesRegex(ValueError, "final-state mismatch"):
            benchmark.check_result(kernel, {"tb.q": 5}, 5, 0)
        kernel.now = 4
        with self.assertRaisesRegex(ValueError, "final time"):
            benchmark.check_result(kernel, {}, 5, 0)
        with self.assertRaisesRegex(ValueError, "reported an error"):
            benchmark.check_result(kernel, {}, 5, 1)

    def test_isolated_cli_writes_validated_report(self):
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "report.json"
            result = subprocess.run(
                [sys.executable, "-m", "svstudio", "benchmark", "--case", "nba",
                 "--lanes", "2", "--steps", "3", "--repeats", "2",
                 "--output", str(report_path)],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report, json.loads(result.stdout))
        item = report["results"][0]
        self.assertEqual(item["status"], "passed")
        self.assertEqual(len(item["samples"]), 2)
        self.assertTrue(all(sample["validated"] for sample in item["samples"]))
        self.assertTrue(item["memory_sample"]["validated"])
        self.assertEqual(report["backend"], "python-source-kernel")

    def test_worker_timeout_is_failure_not_performance_result(self):
        output = io.StringIO()
        with mock.patch.object(benchmark, "child_sample",
                               side_effect=subprocess.TimeoutExpired("worker", 1)):
            with contextlib.redirect_stdout(output):
                code = benchmark.main(["--case", "nba", "--repeats", "1"])
        self.assertEqual(code, 1)
        result = json.loads(output.getvalue())["results"][0]
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("median_simulate_seconds", result)

    def test_invalid_workloads_and_timeout_are_rejected(self):
        with self.assertRaises(ValueError):
            benchmark.workload("unknown", 1, 1)
        with self.assertRaises(ValueError):
            benchmark.workload("nba", 0, 1)
        for timeout in ("nan", "inf", "0", "-1"):
            with self.subTest(timeout=timeout), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    benchmark.main(["--timeout", timeout])
                self.assertEqual(error.exception.code, 2)
