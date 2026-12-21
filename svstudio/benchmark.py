"""Correctness-gated source-kernel microbenchmarks, available after installation."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .compiler import CompilationOptions, compile_sources
from .kernel import Kernel


CASES = ("nba", "hierarchy", "fanout")


def source_fingerprint() -> str | None:
    """Fingerprint available package sources; frozen bundles may omit them."""
    paths = sorted(Path(__file__).parent.glob("*.py"))
    if not paths:
        return None
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode("utf-8") + b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def workload(case: str, lanes: int, steps: int) -> tuple[str, dict[str, int]]:
    """Return deterministic HDL and an independently calculated final-state oracle."""
    if lanes <= 0 or steps <= 0:
        raise ValueError("lanes and steps must be positive")
    if case == "nba":
        declarations = "\n".join(f"bit [31:0] q{i};" for i in range(lanes))
        processes = "\n".join(
            f"initial begin q{i}=0; repeat ({steps}) begin #1 q{i}<=q{i}+1; end end"
            for i in range(lanes))
        body = f"{declarations}\n{processes}"
        expected = {f"tb.q{i}": steps % (1 << 32) for i in range(lanes)}
        source = f"module tb;\n{body}\ninitial begin #{steps + 1} $finish; end\nendmodule\n"
    elif case == "hierarchy":
        leaf = ("module leaf;\nbit [31:0] q;\n"
                f"initial begin q=0; repeat ({steps}) begin #1 q=q+1; end end\n"
                "endmodule\n")
        instances = "\n".join(f"leaf u{i}();" for i in range(lanes))
        source = (f"{leaf}module tb;\n{instances}\n"
                  f"initial begin #{steps + 1} $finish; end\nendmodule\n")
        expected = {f"tb.u{i}.q": steps % (1 << 32) for i in range(lanes)}
    elif case == "fanout":
        connections = "\n".join(f"wire y{i}; assign y{i}=clk;" for i in range(lanes))
        source = (f"module tb;\nbit clk=0;\n{connections}\n"
                  f"initial begin repeat ({steps}) begin #1 clk=~clk; end "
                  "#1 $finish; end\nendmodule\n")
        expected = {f"tb.y{i}": steps % 2 for i in range(lanes)}
        expected["tb.clk"] = steps % 2
    else:
        raise ValueError(f"unknown benchmark: {case}")
    return "`timescale 1ns/1ps\n" + source, expected


def check_result(kernel: Kernel, expected: dict[str, int], steps: int, code: int) -> None:
    if code or kernel.diag.has_errors():
        raise ValueError("benchmark simulation reported an error")
    if kernel.now != (steps + 1) * kernel.time_unit_fs:
        raise ValueError("benchmark did not reach the expected final time")
    for path, value in expected.items():
        signal = kernel.design.signal_by_path(path)
        if signal is None or signal.value.to_uint() != value:
            raise ValueError(f"benchmark final-state mismatch: {path}, expected {value}")


def run_sample(case: str, lanes: int, steps: int, memory: bool = False) -> dict:
    source, expected = workload(case, lanes, steps)
    output = io.StringIO()
    with tempfile.TemporaryDirectory(prefix="svstudio-benchmark-") as directory:
        path = Path(directory) / "benchmark.sv"
        path.write_text(source, encoding="utf-8")
        # Memory runs are separate: tracemalloc overhead must not contaminate
        # the uninstrumented timing samples.
        if memory:
            tracemalloc.start()
        try:
            start = time.perf_counter()
            compilation = compile_sources(CompilationOptions(files=[str(path)], top="tb"))
            compiled = time.perf_counter()
            kernel = Kernel(compilation.design, stdout=output)
            code = kernel.run()
            finished = time.perf_counter()
            check_result(kernel, expected, steps, code)
            result = {
                "case": case, "lanes": lanes, "steps": steps,
                "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
                "validated": True,
                "signals": len(compilation.design.all_signals),
                "processes": len(kernel.processes),
                "simulated_time_fs": kernel.now,
            }
            if memory:
                result["peak_traced_python_bytes"] = tracemalloc.get_traced_memory()[1]
            else:
                result["compile_seconds"] = compiled - start
                result["simulate_seconds"] = finished - compiled
            return result
        finally:
            if memory:
                tracemalloc.stop()


def _positive(value: str) -> int:
    result = int(value)
    if result <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return result


def _timeout(value: str) -> float:
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise argparse.ArgumentTypeError("must be a finite positive number")
    return result


def child_sample(case: str, args, memory: bool = False) -> dict:
    # Both installed Python and frozen console distributions dispatch through
    # the ordinary CLI entry point. No checkout paths or external tools needed.
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.extend(["-m", "svstudio"])
    command.extend(["benchmark", "--worker", "--case", case,
                    "--lanes", str(args.lanes), "--steps", str(args.steps)])
    if memory:
        command.append("--memory-worker")
    completed = subprocess.run(command, capture_output=True, text=True, timeout=args.timeout)
    if completed.returncode:
        raise ValueError(f"{case} worker failed: {completed.stderr.strip() or completed.stdout.strip()}")
    result = json.loads(completed.stdout)
    if result.get("validated") is not True:
        raise ValueError(f"{case} worker did not validate its result")
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="svstudio benchmark",
                                     description="Correctness-gated source-kernel microbenchmarks.")
    parser.add_argument("--case", choices=(*CASES, "all"), default="all")
    parser.add_argument("--lanes", type=_positive, default=8)
    parser.add_argument("--steps", type=_positive, default=100)
    parser.add_argument("--repeats", type=_positive, default=3)
    parser.add_argument("--timeout", type=_timeout, default=60.0,
                        help="wall-clock timeout per isolated worker (seconds)")
    parser.add_argument("--output", type=Path, help="write JSON report")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--memory-worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.worker:
        if args.case == "all":
            parser.error("worker requires one case")
        try:
            print(json.dumps(run_sample(args.case, args.lanes, args.steps, args.memory_worker)))
        except Exception as exc:
            sys.stderr.write(f"benchmark: {exc}\n")
            return 1
        return 0
    report = {
        "format": "svstudio-benchmark-v1", "version": __version__,
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "package_source_sha256": source_fingerprint(),
        "backend": "python-source-kernel",
        "environment": {
            "platform": platform.platform(), "machine": platform.machine(),
            "processor": platform.processor(), "logical_cpus": os.cpu_count(),
            "python": platform.python_version(), "executable": sys.executable,
            "frozen": bool(getattr(sys, "frozen", False)),
        },
        "configuration": {"lanes": args.lanes, "steps": args.steps,
                          "repeats": args.repeats, "timeout_seconds": args.timeout},
        "scope": "Synthetic microbenchmarks; no commercial-scale or VCS comparison claim.",
        "results": [],
    }
    failed = False
    for case in CASES if args.case == "all" else (args.case,):
        try:
            samples = [child_sample(case, args) for _ in range(args.repeats)]
            memory = child_sample(case, args, memory=True)
            report["results"].append({
                "case": case, "status": "passed", "samples": samples,
                "median_compile_seconds": statistics.median(s["compile_seconds"] for s in samples),
                "median_simulate_seconds": statistics.median(s["simulate_seconds"] for s in samples),
                "memory_sample": memory,
            })
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            failed = True
            report["results"].append({"case": case, "status": "failed", "error": str(exc)})
    text = json.dumps(report, indent=2) + "\n"
    if args.output:
        try:
            args.output.write_text(text, encoding="utf-8")
        except OSError as exc:
            sys.stderr.write(f"benchmark: cannot write report: {exc}\n")
            return 1
    sys.stdout.write(text)
    return 1 if failed else 0
