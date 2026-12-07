"""Real object/executable generation for the explicitly checked native subset."""

import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.native import NativeError, NativeGenerator

try:
    from .support import source_files
except ImportError:
    from support import source_files


def toolchain():
    return os.environ.get("SVSTUDIO_CC") or next(
        (path for name in ("zig", "clang", "gcc", "cc") if (path := shutil.which(name))), None)


def invoke(*args, cwd):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    return subprocess.run([sys.executable, "-m", "svstudio", *map(str, args)],
                          env=env, cwd=cwd, text=True, capture_output=True, timeout=120)


class NativeTests(unittest.TestCase):
    def test_incremental_requires_native_backend(self):
        with source_files({"tb.sv": "module tb; initial $finish; endmodule"}) as root:
            result = invoke("vcs", "-Mupdate", root / "tb.sv", "-s", "tb", cwd=root)
        self.assertEqual(result.returncode, 2)
        self.assertIn("-Mupdate requires --native", result.stderr)
        with source_files({"tb.sv": "module tb; initial $finish; endmodule"}) as root:
            result = invoke("vcs", "--native-partition", root / "tb.sv", cwd=root)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--native-partition requires --native", result.stderr)

    def test_generator_rejects_four_state_and_behavior_it_cannot_compile(self):
        for source in (
            "module tb; logic a; initial a=1; endmodule",
            "module tb; bit a; always #1 a=~a; endmodule",
            "module tb; bit a; initial begin if (a) a=0; end endmodule",
            "module tb; bit a; initial begin a=1'bx; end endmodule",
        ):
            with self.subTest(source=source), source_files({"tb.sv": source}) as root:
                compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
                with self.assertRaises(NativeError):
                    NativeGenerator(compilation).generate()

    def test_codegen_contains_processes_and_nba_region(self):
        source = """module tb; bit [7:0] a;
                    initial begin a=3; a<=7; #1 $display("a=%0d",a); $finish; end
                    endmodule"""
        with source_files({"tb.sv": source}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
            code = NativeGenerator(compilation).generate()
        self.assertIn("static void step_0(Process *p)", code)
        self.assertIn("pending_0", code)
        self.assertIn("v_0 = nba_0", code)
        self.assertNotIn("Python", code)

    @unittest.skipUnless(toolchain(), "a C compiler is required to verify native artifacts")
    def test_native_executable_and_object_run_without_source_or_python(self):
        source = """module tb; bit [7:0] a;
                    initial begin a=5; a<=7; #1 $display("a=%0d %b",a,a); $finish; end
                    endmodule"""
        with source_files({"tb.sv": source}) as root:
            output = root / "simv"
            built = invoke("vcs", "--native", "--cc", toolchain(), "-o", output,
                           root / "tb.sv", "-s", "tb", cwd=root)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            executable = output.with_suffix(".exe" if sys.platform == "win32" else "")
            obj = output.with_suffix(".obj" if sys.platform == "win32" else ".o")
            self.assertTrue(executable.is_file())
            self.assertTrue(obj.is_file())
            self.assertGreater(obj.stat().st_size, 100)
            self.assertEqual(executable.read_bytes()[:2], b"MZ" if sys.platform == "win32" else b"\x7fE")
            self.assertFalse(output.with_suffix(".svstudio.json").exists())
            (root / "tb.sv").unlink()
            result = subprocess.run([str(executable)], cwd=root, capture_output=True,
                                    text=True, timeout=30, env={"PATH": os.environ.get("PATH", "")})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout.strip(), "a=7 00000111")

    @unittest.skipUnless(toolchain(), "a C compiler is required to verify native execution")
    def test_native_run_rejects_unsupported_code_without_fallback(self):
        with source_files({"tb.sv": "module tb; logic a; initial begin a=1; $finish; end endmodule"}) as root:
            result = invoke("run", "--native", "--cc", toolchain(), "-o", root / "out",
                            root / "tb.sv", "-s", "tb", cwd=root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("native backend does not support", result.stdout)
            self.assertFalse((root / "out.exe").exists())

    @unittest.skipUnless(toolchain(), "a C compiler is required to verify scheduler ordering")
    def test_parallel_initial_processes_and_captured_nba(self):
        source = """module tb; bit [7:0] a; bit [7:0] b;
                    initial begin a=3; a<=7; b<=a; #2 $display("%0d %0d", a, b); $finish; end
                    initial begin #1 b=9; end endmodule"""
        with source_files({"tb.sv": source}) as root:
            result = invoke("run", "--native", "--cc", toolchain(), "-o", root / "compiled",
                            root / "tb.sv", "-s", "tb", cwd=root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("7 9", result.stdout)

    @unittest.skipUnless(toolchain(), "a C compiler is required for cache validation")
    def test_mupdate_reuses_verified_artifacts_and_invalidates_changes(self):
        source = """module tb; bit [7:0] a; initial begin a=3;
                    $display("value=%0d",a); $finish; end endmodule"""
        with source_files({"tb.sv": source}) as root:
            source_file = root / "tb.sv"
            output = root / "simv"
            args = ("vcs", "--native", "-Mupdate", "--cc", toolchain(), "-o",
                    output, source_file, "-s", "tb")
            first = invoke(*args, cwd=root)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            self.assertIn("object compiled, link performed", first.stdout)
            obj = output.with_suffix(".obj" if sys.platform == "win32" else ".o")
            exe = output.with_suffix(".exe" if sys.platform == "win32" else "")
            object_time, exe_time = obj.stat().st_mtime_ns, exe.stat().st_mtime_ns
            second = invoke(*args, cwd=root)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertIn("object reused, link reused", second.stdout)
            self.assertEqual(obj.stat().st_mtime_ns, object_time)
            self.assertEqual(exe.stat().st_mtime_ns, exe_time)
            source_file.write_text(source.replace("a=3", "a=7"), encoding="utf-8")
            changed = invoke(*args, cwd=root)
            self.assertEqual(changed.returncode, 0, changed.stdout + changed.stderr)
            self.assertIn("object compiled, link performed", changed.stdout)
            result = subprocess.run([str(exe)], cwd=root, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.stdout.strip(), "value=7")
            exe.write_bytes(b"corrupt")
            relink = invoke(*args, cwd=root)
            self.assertEqual(relink.returncode, 0, relink.stdout + relink.stderr)
            self.assertIn("object reused, link performed", relink.stdout)
            self.assertTrue(exe.stat().st_size > len(b"corrupt"))

    @unittest.skipUnless(toolchain(), "a C compiler is required for partition validation")
    def test_partition_rebuilds_only_changed_process(self):
        source = """module tb; bit [7:0] a;
                    initial begin a=3; #1 $display("value=%0d", a); $finish; end
                    initial begin #2 a=9; end endmodule"""
        with source_files({"tb.sv": source}) as root:
            source_file, output = root / "tb.sv", root / "simv"
            args = ("vcs", "--native", "--native-partition", "-Mupdate", "--cc",
                    toolchain(), "-o", output, source_file, "-s", "tb")
            first = invoke(*args, cwd=root)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            self.assertIn("objects 0 reused, 3 compiled, link performed", first.stdout)
            suffix = ".obj" if sys.platform == "win32" else ".o"
            runtime = output.with_suffix(suffix)
            part0 = root / ("simv.part0" + suffix)
            part1 = root / ("simv.part1" + suffix)
            times = [p.stat().st_mtime_ns for p in (runtime, part0, part1)]
            again = invoke(*args, cwd=root)
            self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
            self.assertIn("objects 3 reused, 0 compiled, link reused", again.stdout)
            source_file.write_text(source.replace("#2 a=9", "#2 a=8"), encoding="utf-8")
            changed = invoke(*args, cwd=root)
            self.assertEqual(changed.returncode, 0, changed.stdout + changed.stderr)
            self.assertIn("objects 2 reused, 1 compiled, link performed", changed.stdout)
            self.assertEqual([p.stat().st_mtime_ns for p in (runtime, part0)], times[:2])
            executable = output.with_suffix(".exe" if sys.platform == "win32" else "")
            run = subprocess.run([str(executable)], cwd=root, capture_output=True,
                                 text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stdout.strip(), "value=3")


if __name__ == "__main__":
    unittest.main()
