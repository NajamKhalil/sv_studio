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
    libraries: list[tuple[str, str]] = field(default_factory=list)
    top: str | None = None
    params: dict[str | int, int] = field(default_factory=dict)
    timescale: tuple[int, str, int, str] | None = None
    protected_keys: dict[str, str] = field(default_factory=dict)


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
    tokenized = []
    for filename in options.files:
        path = Path(filename)
        if not path.is_file():
            diag.error(f"source file not found: {filename}")
            continue
        raw[str(path)] = read_source_lines(path)
        if path.suffix.lower() in (".vhd", ".vhdl"):
            from .vhdl import parse_vhdl
            from .protected_ip import decrypt_envelopes
            text = decrypt_envelopes(path.read_text(encoding="utf-8"), str(path),
                                     options.protected_keys, diag, vhdl=True)
            source = parse_vhdl(text, str(path), diag)
            sources.append(source)
            continue
        if path.suffix.lower() not in (".v", ".sv", ".vh", ".svh"):
            diag.error(f"unsupported HDL source type {path.suffix!r}: {filename}")
            continue
        preprocessor = Preprocessor(defines=options.defines, include_dirs=options.include_dirs,
                                    diag=diag, protected_keys=options.protected_keys)
        processed = preprocessor.process(path)
        tokens = Lexer(processed.text, str(path), diag, processed.line_map,
                       processed.nettypes, processed.timescale_map).tokenize()
        tokenized.append((str(path), tokens))
    class_names = {tokens[index + 1].text for _, tokens in tokenized
                   for index, token in enumerate(tokens[:-1])
                   if token.text == "class" and tokens[index + 1].kind == "ident"}
    for filename, tokens in tokenized:
        source = Parser(tokens, diag, class_names=class_names).parse_source(filename)
        source.timescale = source.modules[0].timescale if source.modules else None
        sources.append(source)
    diag.raise_if_errors()
    resolve_libraries(options, sources, raw, diag)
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


def resolve_libraries(options: CompilationOptions, sources: list[A.SourceFile],
                      raw: dict[str, list[str]], diag: DiagnosticBag) -> None:
    """Load only library modules required by the explicit source graph."""
    libraries = list(options.libraries) + [("-y", path) for path in options.lib_dirs]
    if not libraries:
        return
    extensions = options.extensions or [".v"]
    for extension in extensions:
        if not extension.startswith(".") or any(c in extension for c in "/\\"):
            diag.error(f"invalid library extension: {extension!r}")
    for kind, filename in libraries:
        path = Path(filename)
        if kind == "-y" and not path.is_dir():
            diag.error(f"library directory not found: {filename}")
        elif kind == "-v" and not path.is_file():
            diag.error(f"library source file not found: {filename}")
    diag.raise_if_errors()
    loaded = {module.name for source in sources for module in source.modules}
    cache: dict[Path, A.SourceFile] = {}

    def dependencies(item: A.Node):
        if isinstance(item, A.InstanceDecl):
            yield item.module
        elif isinstance(item, A.GenerateDecl):
            for child in (*item.items, *item.else_items):
                yield from dependencies(child)

    def candidates(name: str):
        for kind, filename in libraries:
            path = Path(filename)
            if kind == "-v":
                yield path
            elif kind == "-y":
                for ext in extensions:
                    yield path / (name + ext)

    while True:
        needed = ([options.top] if options.top and options.top not in loaded else [])
        needed += [dep for source in sources for module in source.modules
                   for item in module.items for dep in dependencies(item)
                   if dep not in loaded and dep not in needed]
        if not needed:
            break
        progress = False
        for name in needed:
            for candidate in candidates(name):
                if not candidate.is_file():
                    continue
                path = candidate.resolve()
                if path not in cache:
                    library_diag = DiagnosticBag()
                    preprocessor = Preprocessor(defines=options.defines,
                                                include_dirs=options.include_dirs, diag=library_diag,
                                                protected_keys=options.protected_keys)
                    processed = preprocessor.process(path)
                    tokens = Lexer(processed.text, str(path), library_diag, processed.line_map,
                                   processed.nettypes, processed.timescale_map).tokenize()
                    known_classes = {cls.name for source in sources for cls in source.classes}
                    cache[path] = Parser(tokens, library_diag,
                                         class_names=known_classes).parse_source(str(path))
                    if library_diag.has_errors():
                        diag.items.extend(library_diag.items)
                        diag.raise_if_errors()
                source = cache[path]
                match = next((module for module in source.modules if module.name == name), None)
                if match is None:
                    continue
                first_use = not any(item.filename == str(path) for item in sources)
                sources.append(A.SourceFile(filename=str(path), modules=[match],
                                            packages=source.packages if first_use else [],
                                            classes=source.classes if first_use else [],
                                            timescale=match.timescale,
                                            loc=source.loc))
                raw[str(path)] = read_source_lines(path)
                loaded.add(name)
                progress = True
                break
        if not progress:
            break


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
