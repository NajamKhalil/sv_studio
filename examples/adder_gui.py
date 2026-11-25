"""Run the adder example and build a self-contained browser GUI from its trace."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from svstudio.compiler import CompilationOptions, compile_sources  # noqa: E402
from svstudio.gui import generate_html, open_html  # noqa: E402
from svstudio.kernel import Kernel  # noqa: E402

SOURCES = (ROOT / "examples/adder.sv", ROOT / "examples/adder_tb.sv")
VCD_PATH = ROOT / "examples/adder.vcd"
OUTPUT_HTML = ROOT / "examples/adder_gui.html"


def main() -> int:
    os.chdir(ROOT)
    compilation = compile_sources(
        CompilationOptions(files=[str(path) for path in SOURCES], top="adder_tb")
    )
    stdout = io.StringIO()
    kernel = Kernel(compilation.design, options={"max_time": 100}, stdout=stdout)
    exit_code = kernel.run()

    stats = kernel.assertion_stats.get("assert", {})
    passed, failed = stats.get("pass", 0), stats.get("fail", 0)
    print(stdout.getvalue().strip())
    print(f"assertions: {passed} passed, {failed} failed")

    html_path = generate_html(
        VCD_PATH,
        OUTPUT_HTML,
        title="sv_studio · 4-bit adder GUI",
        sources={path.name: path.read_text(encoding="utf-8") for path in SOURCES},
    )
    print(f"generated {html_path.relative_to(ROOT)}")
    if os.environ.get("SVSTUDIO_OPEN_GUI"):
        open_html(html_path)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
