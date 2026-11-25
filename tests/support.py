"""Shared helpers for sv_studio tests."""

from __future__ import annotations

import io
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator

from svstudio.compiler import CompilationOptions, compile_sources
from svstudio.kernel import Kernel


@contextmanager
def source_files(sources: dict[str, str]) -> Iterator[Path]:
    """Write one or more source files into a fresh temporary directory."""
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for name, text in sources.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        yield root


def run_text(text: str, kernel_options: dict | None = None, **compile_options):
    """Compile and simulate an inline source, capturing simulator output."""
    with source_files({"design.sv": text}) as root:
        path = root / "design.sv"
        compilation = compile_sources(CompilationOptions(files=[str(path)], **compile_options))
        output = io.StringIO()
        options = {"max_time": 1000}
        options.update(kernel_options or {})
        kernel = Kernel(compilation.design, options=options, stdout=output)
        code = kernel.run()
        return compilation, kernel, output.getvalue(), code
