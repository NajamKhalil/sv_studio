"""Source locations and diagnostic reporting for sv_studio."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence


@dataclass(frozen=True)
class SourceLocation:
    file: str
    line: int
    column: int

    def __str__(self) -> str:
        return f"{self.file}:{self.line}:{self.column}"


@dataclass
class Diagnostic:
    severity: str
    message: str
    location: SourceLocation | None = None

    def format(self, source_line: str | None = None) -> str:
        head = f"{self.severity}: {self.message}"
        if self.location is not None:
            head = f"{self.location}: {head}"
        if source_line is None:
            return head
        caret = " " * max(self.location.column - 1 if self.location else 0, 0) + "^"
        return f"{head}\n    {source_line.rstrip()}\n    {caret}"


class DiagnosticBag:
    """Collects diagnostics produced by lexing, parsing and elaboration."""

    def __init__(self) -> None:
        self.items: list[Diagnostic] = []

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.items if d.severity == "error"]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.items if d.severity == "warning"]

    def add(self, severity: str, message: str, location: SourceLocation | None = None) -> Diagnostic:
        diag = Diagnostic(severity, message, location)
        self.items.append(diag)
        return diag

    def error(self, message: str, location: SourceLocation | None = None) -> Diagnostic:
        return self.add("error", message, location)

    def warning(self, message: str, location: SourceLocation | None = None) -> Diagnostic:
        return self.add("warning", message, location)

    def note(self, message: str, location: SourceLocation | None = None) -> Diagnostic:
        return self.add("note", message, location)

    def extend(self, others: Iterable[Diagnostic]) -> None:
        self.items.extend(others)

    def has_errors(self) -> bool:
        return bool(self.errors)

    def raise_if_errors(self) -> None:
        if self.errors:
            raise DiagnosticError(self.errors)

    def render(self, sources: dict[str, Sequence[str]] | None = None) -> str:
        lines: list[str] = []
        sources = sources or {}
        for diag in self.items:
            text = None
            if diag.location and diag.location.file in sources:
                src = sources[diag.location.file]
                idx = diag.location.line - 1
                if 0 <= idx < len(src):
                    text = src[idx]
            lines.append(diag.format(text))
        return "\n".join(lines)

    def __bool__(self) -> bool:
        return bool(self.items)

    def __len__(self) -> int:
        return len(self.items)


class DiagnosticError(Exception):
    """Raised when compilation cannot continue because of diagnostics."""

    def __init__(self, diagnostics: Sequence[Diagnostic]):
        self.diagnostics = list(diagnostics)
        first = self.diagnostics[0] if self.diagnostics else None
        super().__init__(str(first) if first else "compilation failed")


def read_source_lines(path: str | Path) -> list[str]:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
