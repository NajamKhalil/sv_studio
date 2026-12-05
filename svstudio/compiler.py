"""Compilation pipeline: preprocess, lex, parse and elaborate."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import ast as A
from .diagnostics import DiagnosticBag, DiagnosticError, read_source_lines
from .elaboration import Design, Elaborator
from .lexer import Lexer
from .parser import Parser
from .preprocessor import Preprocessor


@dataclass
class CompilationOptions:
    files: list[str] = field(default_factory=list)
    defines: dict[str, str] = field(default_factory=dict)
    include_dirs: list[str] = field(default_factory=list)
    lib_dirs: list[str] = field(default_factory=list)
    extensions: list[str] = field(default_factory=list)
    top: str | None = None
    params: dict[str | int, int] = field(default_factory=dict)
    timescale: tuple[int, str, int, str] | None = None


@dataclass
class Compilation:
    sources: list[A.SourceFile]
    design: Design
    diag: DiagnosticBag
    raw_sources: dict[str, list[str]]
    options: CompilationOptions


def compile_sources(options: CompilationOptions, diag: DiagnosticBag | None = None) -> Compilation:
    diag = diag if diag is not None else DiagnosticBag()
    sources: list[A.SourceFile] = []
    raw: dict[str, list[str]] = {}
    for filename in options.files:
        path = Path(filename)
        if not path.is_file():
            diag.error(f"source file not found: {filename}")
            continue
        raw[str(path)] = read_source_lines(path)
        preprocessor = Preprocessor(defines=options.defines, include_dirs=options.include_dirs, diag=diag)
        processed = preprocessor.process(path)
        tokens = Lexer(processed.text, str(path), diag, processed.line_map,
                       processed.nettypes, processed.timescale_map).tokenize()
        source = Parser(tokens, diag).parse_source(str(path))
        source.timescale = source.modules[0].timescale if source.modules else None
        sources.append(source)
    diag.raise_if_errors()
    elaborator = Elaborator(
        sources,
        top=options.top,
        param_overrides=options.params,
        timescale=options.timescale,
        diag=diag,
    )
    try:
        design = elaborator.elaborate()
    except ValueError as exc:
        diag.error(str(exc))
        raise DiagnosticError(diag.errors) from exc
    diag.raise_if_errors()
    return Compilation(sources=sources, design=design, diag=diag, raw_sources=raw, options=options)


def expand_filelist(path: str | Path, diag: DiagnosticBag | None = None) -> list[str]:
    """Read a VCS/Verilog style file list, following nested -f files."""
    diag = diag if diag is not None else DiagnosticBag()
    file = Path(path)
    if not file.is_file():
        diag.error(f"file list not found: {path}")
        return []
    result: list[str] = []
    seen: set[Path] = set()
    stack: list[Path] = [file]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        for line in current.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("//") or stripped.startswith("#"):
                continue
            if stripped.startswith("-f "):
                stack.append(Path(stripped[3:].strip()))
            else:
                result.append(stripped)
    return result
