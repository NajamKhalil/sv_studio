"""VCD database reader and native waveform comparison utilities."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class WaveDatabase:
    widths: dict[str, int] = field(default_factory=dict)
    changes: dict[str, list[tuple[int, str]]] = field(default_factory=dict)
    timescale: str = "1 s"
    end: int = 0


def read_vcd(path: str | Path) -> WaveDatabase:
    with Path(path).open(encoding="utf-8") as stream:
        return _read_vcd_tokens(part for line in stream for part in line.split())


def _read_vcd_tokens(parts) -> WaveDatabase:
    db = WaveDatabase()
    tokens = iter(parts)
    scopes = []
    aliases: dict[str, list[str]] = {}
    time = 0
    for token in tokens:
        if token.startswith("$") and token not in ("$dumpvars", "$dumpall", "$dumpon", "$dumpoff", "$end"):
            body = []
            for part in tokens:
                if part == "$end":
                    break
                body.append(part)
            if token == "$scope":
                scopes.append(body[1])
            elif token == "$upscope":
                scopes.pop()
            elif token == "$timescale":
                db.timescale = " ".join(body)
            elif token == "$var":
                _, width, ident, reference, *extra = body
                name = ".".join(scopes + [reference])
                db.widths[name] = int(width)
                db.changes[name] = []
                aliases.setdefault(ident, []).append(name)
        elif token.startswith("#"):
            time = int(token[1:])
            db.end = max(db.end, time)
        elif token and token[0].lower() in "01xzbr":
            if token[0].lower() in "br":
                value, ident = token[1:].lower(), next(tokens)
            else:
                value, ident = token[0].lower(), token[1:]
            for name in aliases.get(ident, []):
                db.changes[name].append((time, value))
    return db


@dataclass(frozen=True)
class WaveDiff:
    time: int
    signal: str
    ref: str | None
    actual: str | None


@dataclass
class WaveCompareReport:
    ref_path: str
    actual_path: str
    compared: list[str] = field(default_factory=list)
    missing_in_ref: list[str] = field(default_factory=list)
    missing_in_actual: list[str] = field(default_factory=list)
    width_mismatches: dict[str, tuple[int, int]] = field(default_factory=dict)
    differences: list[WaveDiff] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.missing_in_ref or self.missing_in_actual or self.width_mismatches or self.differences)


def value_at(changes: list[tuple[int, str]], time: int) -> str | None:
    """Return the last recorded value at or before *time*.

    Recorded transition lists are time ordered, so the lookup uses a binary
    search instead of scanning the full history. This is an in-memory index;
    it does not provide persistent/lazy trace storage.
    """
    index = bisect_right(changes, time, key=lambda item: item[0])
    if index == 0:
        return None
    return changes[index - 1][1]


def _normalize(value: str | None, width: int | None = None) -> str | None:
    if value is None:
        return None
    value = value.lower()
    if width is not None and len(value) < width:
        fill = value[0] if value and value[0] in "xz" else "0"
        value = fill * (width - len(value)) + value
    return value


def compare_wave_databases(ref: WaveDatabase, actual: WaveDatabase, *,
                           signals: list[str] | None = None,
                           start: int = 0, end: int | None = None,
                           ref_path: str = "<ref>", actual_path: str = "<actual>",
                           limit: int | None = None) -> WaveCompareReport:
    """Compare two VCD databases by sampled value at each recorded change.

    This is a native, deterministic subset: it compares selected/common signal
    names at all change timestamps in the compared window. It is not VCS VPD
    compare, does not understand analog/transaction semantics, and does not
    perform timing-tolerance or glitch-aware equivalence.
    """
    if start < 0:
        raise ValueError("compare start must be non-negative")
    stop = max(ref.end, actual.end) if end is None else end
    if stop < start:
        raise ValueError("compare end must be >= start")
    names = signals if signals is not None else sorted(set(ref.changes) & set(actual.changes))
    report = WaveCompareReport(ref_path=ref_path, actual_path=actual_path)
    seen = set()
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        in_ref = name in ref.changes
        in_actual = name in actual.changes
        if not in_ref or not in_actual:
            if not in_ref:
                report.missing_in_ref.append(name)
            if not in_actual:
                report.missing_in_actual.append(name)
            continue
        rw = ref.widths.get(name)
        aw = actual.widths.get(name)
        if rw != aw:
            report.width_mismatches[name] = (rw or 0, aw or 0)
            continue
        report.compared.append(name)
        times = sorted({t for t, _ in ref.changes[name] if start <= t <= stop} |
                       {t for t, _ in actual.changes[name] if start <= t <= stop})
        # Also sample the window start so steady-state mismatches are visible.
        if start not in times and (value_at(ref.changes[name], start) is not None or
                                   value_at(actual.changes[name], start) is not None):
            times.insert(0, start)
        for tick in times:
            rv = _normalize(value_at(ref.changes[name], tick), rw)
            av = _normalize(value_at(actual.changes[name], tick), aw)
            if rv != av:
                report.differences.append(WaveDiff(tick, name, rv, av))
                if limit is not None and len(report.differences) >= limit:
                    return report
    return report


@dataclass
class WaveCompareSet:
    """Pairwise comparison of a baseline VCD against one or more other VCDs."""

    ref_path: str
    reports: list[WaveCompareReport] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(report.ok for report in self.reports)

    @property
    def differences(self) -> int:
        return sum(len(report.differences) for report in self.reports)


def compare_wave_database_set(
    baseline_path: str,
    baseline: WaveDatabase,
    others: list[tuple[str, WaveDatabase]],
    *,
    signals: list[str] | None = None,
    start: int = 0,
    end: int | None = None,
    limit: int | None = None,
) -> WaveCompareSet:
    """Compare a baseline database pairwise with multiple other databases."""
    if not others:
        raise ValueError("at least one comparison database is required")
    reports = [
        compare_wave_databases(
            baseline, other, signals=signals, start=start, end=end,
            ref_path=baseline_path, actual_path=other_path, limit=limit,
        )
        for other_path, other in others
    ]
    return WaveCompareSet(ref_path=baseline_path, reports=reports)


def format_compare_set(report: WaveCompareSet, *, limit: int = 200) -> str:
    """Format one paired report unchanged; label multiple comparison sections."""
    if len(report.reports) == 1:
        return format_compare_report(report.reports[0], limit=limit)
    lines = [
        f"Waveform compare set: {'MATCH' if report.ok else 'DIFFERENT'}",
        f"  baseline: {report.ref_path}",
        f"  databases: {len(report.reports)}",
        f"  total differences: {report.differences}",
    ]
    for item in report.reports:
        lines.append("")
        lines.append(f"[{item.actual_path}]")
        lines.append(format_compare_report(item, limit=limit).rstrip("\n"))
    return "\n".join(lines) + "\n"


def format_compare_report(report: WaveCompareReport, *, limit: int = 200) -> str:
    lines = [
        f"Waveform compare: {'MATCH' if report.ok else 'DIFFERENT'}",
        f"  ref:    {report.ref_path}",
        f"  actual: {report.actual_path}",
        f"  compared signals: {len(report.compared)}",
        f"  differences: {len(report.differences)}",
    ]
    if report.missing_in_ref:
        lines.append(f"  missing in ref ({len(report.missing_in_ref)}): {', '.join(report.missing_in_ref[:10])}")
    if report.missing_in_actual:
        lines.append(f"  missing in actual ({len(report.missing_in_actual)}): {', '.join(report.missing_in_actual[:10])}")
    if report.width_mismatches:
        items = [f"{n}({a}!={b})" for n, (a, b) in list(report.width_mismatches.items())[:10]]
        lines.append(f"  width mismatches ({len(report.width_mismatches)}): {', '.join(items)}")
    for diff in report.differences[:limit]:
        lines.append(f"  @{diff.time} {diff.signal}: ref={diff.ref} actual={diff.actual}")
    if len(report.differences) > limit:
        lines.append(f"  ... {len(report.differences) - limit} more difference(s)")
    return "\n".join(lines) + "\n"
