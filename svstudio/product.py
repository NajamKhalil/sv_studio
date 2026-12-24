"""Installed application resources and onboarding commands."""

from __future__ import annotations

import sys
from importlib.resources import files
from pathlib import Path


def resource_path(relative: str) -> str:
    """Locate a shipped resource in source, wheel and frozen installs."""
    candidate = Path(relative)
    roots = [Path(__file__).resolve().parent.parent]  # source checkout
    if getattr(sys, "frozen", False):
        roots.insert(0, Path(sys.executable).resolve().parent)  # installed app
        if getattr(sys, "_MEIPASS", None):
            roots.insert(0, Path(sys._MEIPASS))
    for root in roots:
        path = root / candidate
        if path.exists():
            return str(path)
    return str(roots[0] / candidate)


def example_files() -> list[str]:
    base = files("svstudio").joinpath("examples")
    return [str(base.joinpath(name)) for name in ("counter.sv", "counter_tb.sv")]


def export_examples(destination: str) -> Path:
    target = Path(destination).expanduser().resolve()
    names = ("counter.sv", "counter_tb.sv", "files.f")
    # Check every destination first, so an existing project is never overwritten.
    for name in names:
        if (target / name).exists():
            raise ValueError(f"file already exists: {target / name}")
    target.mkdir(parents=True, exist_ok=True)
    base = files("svstudio").joinpath("examples")
    for name in names:
        (target / name).write_bytes(base.joinpath(name).read_bytes())
    return target


def doctor(args: list[str]) -> int:
    """Check resources and optionally the actual native GUI runtime."""
    import sys
    from . import __version__
    if args not in ([], ["--desktop"]):
        print("usage: svstudio doctor [--desktop]", file=sys.stderr)
        return 2
    try:
        from .compiler import CompilationOptions, compile_sources
        compile_sources(CompilationOptions(files=example_files(), top="tb"))
        print(f"SV Studio {__version__}")
        print("Runtime: " + ("standalone" if getattr(sys, "frozen", False) else "Python package"))
        print("Bundled example: OK")
        from .environment import format_environment
        print(format_environment().rstrip("\n"))
        if args:
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()
            root.update()
            print(f"Native desktop: Tk {root.tk.call('info', 'patchlevel')} OK")
            root.destroy()
        return 0
    except Exception as exc:
        print(f"Installation check failed: {exc}", file=sys.stderr)
        return 1
