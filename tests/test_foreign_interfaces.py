import os
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .support import run_text, source_files
except ImportError:
    from support import run_text, source_files

from svstudio.cli import CliError, parse_options
from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.diagnostics import DiagnosticError


class ForeignInterfaceTests(unittest.TestCase):
    def test_pvalue_param_override(self):
        cfg = parse_options(["run", "tb.sv", "-pvalue+P=9+Q=2"])
        self.assertEqual(cfg.params, {"P": 9, "Q": 2})

    def test_p_table_file_conflict_is_explicit(self):
        with self.assertRaises(CliError) as ctx:
            parse_options(["run", "tb.sv", "-P", "pli.tab"])
        self.assertIn("pli", str(ctx.exception).lower())

    def test_unsupported_dpi_import_diagnosed(self):
        text = 'module tb; import "DPI-C" function string c_add(input string a); endmodule'
        with source_files({"tb.sv": text}) as root:
            with self.assertRaises(DiagnosticError) as ctx:
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        self.assertIn("dpi", str(ctx.exception).lower())

    def test_dpi_c_import_calls_native_symbol_in_run_and_snapshot(self):
        if sys.platform == "win32":
            library = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "msvcrt.dll"
        else:
            import ctypes.util
            library = Path(ctypes.util.find_library("c") or "")
        if not library.is_file():
            self.skipTest("no system C runtime library available")
        text = '''module tb;
          import "DPI-C" function int abs(input int n);
          initial begin $display("abs=%0d", abs(-7)); $finish; end
        endmodule'''
        with source_files({"tb.sv": text}) as root:
            command = [sys.executable, "-m", "svstudio"]
            env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            run = subprocess.run([*command, "run", "tb.sv", "-s", "tb",
                                  "-sv_lib", str(library)], cwd=root, env=env,
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("abs=7", run.stdout)
            build = subprocess.run([*command, "vcs", "tb.sv", "-s", "tb", "-o", "simv",
                                    "-sv_lib", str(library)], cwd=root, env=env,
                                   capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            simv = subprocess.run([*command, "simv", "--snapshot",
                                   str(root / "simv.svstudio.json")], cwd=root, env=env,
                                  capture_output=True, text=True)
            self.assertEqual(simv.returncode, 0, simv.stdout + simv.stderr)
            self.assertIn("abs=7", simv.stdout)

    def test_missing_symbol_is_runtime_error(self):
        text = '''module tb;
          import "DPI-C" function int missing_dpi_symbol_123(input int n);
          initial begin $display("%d", missing_dpi_symbol_123(1)); $finish; end
        endmodule'''
        _, _, output, code = run_text(text, top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("DPI-C symbol", output)

    def test_missing_library_and_bad_signature(self):
        text = '''module tb;
          import "DPI-C" function int abs(input int n);
          initial $finish;
        endmodule'''
        with source_files({"tb.sv": text}) as root:
            command = [sys.executable, "-m", "svstudio", "run", "tb.sv", "-s", "tb",
                       "-sv_lib", str(root / "missing-library.dll")]
            env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            run = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("DPI-C library not found", run.stdout)
        for source in (
            'import "DPI-C" function int bad(output int n);',
            'import "DPI-C" function int bad(input string n);',
            'import "DPI-C" context function int bad(input int n);',
        ):
            with self.subTest(source=source), source_files(
                {"tb.sv": f"module tb; {source} endmodule"}
            ) as root:
                with self.assertRaises(DiagnosticError):
                    compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))

    def test_native_backend_rejects_dpi(self):
        from svstudio.native import NativeError, NativeGenerator
        text = '''module tb; import "DPI-C" function int abs(input int n);
          initial $finish; endmodule'''
        with source_files({"tb.sv": text}) as root:
            compilation = compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
            with self.assertRaises(NativeError):
                NativeGenerator(compilation).generate()

    def test_void_dpi_task_and_argument_count(self):
        if sys.platform != "win32":
            self.skipTest("Windows C runtime fixture")
        library = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "msvcrt.dll"
        if not library.is_file():
            self.skipTest("Windows C runtime not found")
        text = '''module tb; import "DPI-C" task srand(input int seed);
          initial begin srand(12); $display("called"); $finish; end endmodule'''
        with source_files({"tb.sv": text}) as root:
            command = [sys.executable, "-m", "svstudio", "run", "tb.sv", "-s", "tb",
                       "-sv_lib", str(library)]
            env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            run = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("called", run.stdout)
        wrong = '''module tb; import "DPI-C" function int abs(input int n);
          initial begin $display("%0d",abs(1,2)); $finish; end endmodule'''
        _, _, output, code = run_text(wrong, top="tb")
        self.assertNotEqual(code, 0)
        self.assertIn("expected 1 arguments", output)

    def test_dpi_export_diagnosed(self):
        text = 'module tb; export "DPI-C" function sv_add; function int sv_add(int a, int b); return a+b; endfunction endmodule'
        with source_files({"tb.sv": text}) as root:
            with self.assertRaises(DiagnosticError) as ctx:
                compile_sources(CompilationOptions(files=[str(root / "tb.sv")], top="tb"))
        self.assertIn("dpi", str(ctx.exception).lower())


if __name__ == "__main__":
    unittest.main()
