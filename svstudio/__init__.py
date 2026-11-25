"""sv_studio: an open-source SystemVerilog simulator."""

__version__ = "0.1.0"

from .cli import main as cli_main
from .compiler import Compilation, CompilationOptions, compile_sources
from .diagnostics import Diagnostic, DiagnosticBag, DiagnosticError, SourceLocation
from .elaboration import Design, Elaborator, Instance
from .kernel import Kernel

__all__ = [
    "Compilation",
    "CompilationOptions",
    "Design",
    "Diagnostic",
    "DiagnosticBag",
    "DiagnosticError",
    "Elaborator",
    "Instance",
    "Kernel",
    "SourceLocation",
    "cli_main",
    "compile_sources",
]
