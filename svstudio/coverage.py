"""Source-kernel executable line and signal-toggle instrumentation."""

from __future__ import annotations

import json
from pathlib import Path

from . import ast as A


class Coverage:
    def __init__(self, design, modes: set[str]):
        self.modes = modes
        self.lines: dict[tuple[str, int], int] = {}
        self.toggles: dict[str, dict[str, int]] = {}
        if "line" in modes:
            for instance in design.instances:
                for item in instance.procedural_blocks:
                    if item.body is not None:
                        for stmt in A.walk_stmt(item.body):
                            if (isinstance(stmt, A.Stmt) and stmt.loc is not None
                                    and not isinstance(stmt, (A.Block, A.LabelStmt))):
                                self.lines.setdefault((stmt.loc.file, stmt.loc.line), 0)
        if "tgl" in modes:
            for signal in design.all_signals:
                self.toggles[signal.path] = {"0->1": 0, "1->0": 0}

    def hit(self, stmt: A.Stmt) -> None:
        if "line" not in self.modes or stmt.loc is None:
            return
        key = (stmt.loc.file, stmt.loc.line)
        if key in self.lines:
            self.lines[key] += 1

    def change(self, signal, old, new) -> None:
        counts = self.toggles.get(signal.path)
        if counts is None:
            return
        for before, after in zip(old.text, new.text):
            if before in "01" and after in "01" and before != after:
                counts[f"{before}->{after}"] += 1

    def write(self, filename: str) -> None:
        data = {
            "format": "svstudio-coverage-v1",
            "modes": sorted(self.modes),
            "lines": [{"file": file, "line": line, "hits": hits}
                      for (file, line), hits in sorted(self.lines.items())],
            "toggles": self.toggles,
        }
        path = Path(filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def merge_databases(paths: list[str], output: str) -> None:
    """Sum compatible source-kernel coverage runs; reject mismatched inventories."""
    if len(paths) < 2:
        raise ValueError("coverage merge requires at least two input databases")
    combined = None
    for filename in paths:
        data = json.loads(Path(filename).read_text(encoding="utf-8"))
        if data.get("format") != "svstudio-coverage-v1":
            raise ValueError(f"unsupported coverage database: {filename}")
        lines = {(item["file"], item["line"]): item["hits"] for item in data["lines"]}
        toggles = data["toggles"]
        if combined is None:
            combined = data
            line_counts = lines
            continue
        if (data["modes"] != combined["modes"] or lines.keys() != line_counts.keys()
                or toggles.keys() != combined["toggles"].keys()):
            raise ValueError(f"incompatible coverage inventory: {filename}")
        for key, hits in lines.items():
            line_counts[key] += hits
        for signal, counts in toggles.items():
            if counts.keys() != combined["toggles"][signal].keys():
                raise ValueError(f"incompatible toggle inventory: {filename}")
            for direction, hits in counts.items():
                combined["toggles"][signal][direction] += hits
    combined["lines"] = [{"file": file, "line": line, "hits": hits}
                         for (file, line), hits in sorted(line_counts.items())]
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(combined, indent=2) + "\n", encoding="utf-8")


def read_coverage_database(filename: str | Path) -> dict:
    """Read and validate a native ``svstudio-coverage-v1`` JSON database."""
    path = Path(filename)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid coverage JSON in {filename}: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != "svstudio-coverage-v1":
        raise ValueError(f"unsupported coverage database: {filename}")
    if not isinstance(data.get("modes"), list) or not isinstance(data.get("lines"), list):
        raise ValueError(f"incomplete coverage database: {filename}")
    if not isinstance(data.get("toggles"), dict):
        raise ValueError(f"invalid toggle coverage in {filename}")
    return data


def collect_coverage_files(paths: list[str | Path]) -> list[Path]:
    """Resolve explicit coverage files or directories containing native JSON."""
    files: list[Path] = []
    seen: set[Path] = set()

    def add(path: Path) -> None:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            files.append(path)

    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            candidates = sorted(path.glob("*.json"))
            matched = []
            for candidate in candidates:
                try:
                    data = json.loads(candidate.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if isinstance(data, dict) and data.get("format") == "svstudio-coverage-v1":
                    matched.append(candidate)
            if not matched:
                raise ValueError(f"no svstudio-coverage-v1 databases found in directory: {raw}")
            for candidate in matched:
                add(candidate)
        elif path.is_file():
            add(path)
        else:
            raise ValueError(f"coverage input not found: {raw}")
    return files


def build_coverage_report(files: list[Path]) -> dict:
    """Build a deterministic native report from one or more coverage databases."""
    if not files:
        raise ValueError("no coverage databases supplied")
    databases = [read_coverage_database(path) for path in files]
    lines: dict[tuple[str, int], int] = {}
    toggles: dict[str, dict[str, int]] = {}
    modes: set[str] = set()
    for data in databases:
        modes.update(str(mode) for mode in data.get("modes", []))
        for item in data.get("lines", []):
            try:
                key = (str(item["file"]), int(item["line"]))
                hits = int(item["hits"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("invalid line record in coverage database") from exc
            lines[key] = lines.get(key, 0) + hits
        for signal, counts in data.get("toggles", {}).items():
            if not isinstance(counts, dict):
                raise ValueError("invalid toggle record in coverage database")
            target = toggles.setdefault(str(signal), {})
            for direction, hits in counts.items():
                try:
                    target[str(direction)] = target.get(str(direction), 0) + int(hits)
                except (TypeError, ValueError) as exc:
                    raise ValueError("invalid toggle count in coverage database") from exc
    line_records = [
        {"file": file, "line": line, "hits": hits}
        for (file, line), hits in sorted(lines.items())
    ]
    line_total = len(line_records)
    line_covered = sum(1 for item in line_records if item["hits"] > 0)
    toggle_bins = [
        {"signal": signal, "direction": direction, "hits": hits}
        for signal in sorted(toggles)
        for direction, hits in sorted(toggles[signal].items())
    ]
    toggle_total = len(toggle_bins)
    toggle_covered = sum(1 for item in toggle_bins if item["hits"] > 0)
    files_summary = []
    by_file: dict[str, list[dict]] = {}
    for item in line_records:
        by_file.setdefault(item["file"], []).append(item)
    for file in sorted(by_file):
        records = by_file[file]
        covered = sum(1 for item in records if item["hits"] > 0)
        files_summary.append({
            "file": file,
            "total": len(records),
            "covered": covered,
            "percent": round(100.0 * covered / len(records), 2) if records else 0.0,
        })

    def summary(total: int, covered: int) -> dict:
        return {
            "total": total,
            "covered": covered,
            "percent": round(100.0 * covered / total, 2) if total else 0.0,
        }

    return {
        "format": "svstudio-urg-report-v1",
        "note": "Native coverage report, not Synopsys URG HTML/VDB",
        "databases": [str(path) for path in files],
        "modes": sorted(modes),
        "line": summary(line_total, line_covered),
        "toggle": summary(toggle_total, toggle_covered),
        "files": files_summary,
        "lines": line_records,
        "toggles": toggle_bins,
    }


def format_coverage_report(report: dict, output_format: str = "text") -> str:
    if output_format == "json":
        return json.dumps(report, indent=2) + "\n"
    if output_format != "text":
        raise ValueError(f"unsupported report format: {output_format}")
    lines = [
        "Coverage report (native svstudio-coverage-v1; not Synopsys URG HTML/VDB)",
        f"Databases: {len(report['databases'])}",
    ]
    for database in report["databases"]:
        lines.append(f"  {database}")
    modes = ", ".join(report.get("modes", [])) or "none"
    lines.append(f"Modes: {modes}")
    line = report["line"]
    lines.append(f"Line coverage: {line['covered']}/{line['total']} ({line['percent']:.2f}%)")
    toggle = report["toggle"]
    lines.append(f"Toggle coverage: {toggle['covered']}/{toggle['total']} "
                 f"({toggle['percent']:.2f}%)")
    if report["files"]:
        lines.append("Files:")
        for item in report["files"]:
            lines.append(f"  {item['file']}: {item['covered']}/{item['total']} "
                         f"({item['percent']:.2f}%)")
    if report["lines"]:
        lines.append("Uncovered lines:")
        uncovered = [item for item in report["lines"] if item["hits"] == 0]
        if not uncovered:
            lines.append("  (none)")
        for item in uncovered[:100]:
            lines.append(f"  {item['file']}:{item['line']} hits=0")
        if len(uncovered) > 100:
            lines.append(f"  ... {len(uncovered) - 100} more uncovered line(s)")
    if report["toggles"]:
        lines.append("Toggle bins:")
        for item in report["toggles"]:
            lines.append(f"  {item['signal']} {item['direction']}: {item['hits']}")
    return "\n".join(lines) + "\n"


class FunctionalCoverage:
    """Per-instance coverpoint/bin and two-point cross hit counters."""

    def __init__(self, design):
        self.groups: dict[str, dict] = {}
        for instance in design.instances:
            for handle, group in instance.covergroups.items():
                self.groups[f"{instance.path}.{handle}"] = {
                    "points": {point.name: {bin_.name: 0 for bin_ in point.bins}
                               for point in group.points},
                    "crosses": {cross.name: {
                        f"{left.name},{right.name}": 0
                        for left in next(p for p in group.points if p.name == cross.points[0]).bins
                        for right in next(p for p in group.points if p.name == cross.points[1]).bins}
                        for cross in group.crosses},
                }

    def sample(self, instance, handle: str) -> None:
        group = instance.covergroups[handle]
        counts = self.groups[f"{instance.path}.{handle}"]
        matched = {}
        for point in group.points:
            value = instance.signals[point.signal].value.to_uint()
            selected = []
            if value is not None:
                for bin_ in point.bins:
                    if value in bin_.values:
                        counts["points"][point.name][bin_.name] += 1
                        selected.append(bin_.name)
            matched[point.name] = selected
        for cross in group.crosses:
            for left in matched[cross.points[0]]:
                for right in matched[cross.points[1]]:
                    counts["crosses"][cross.name][f"{left},{right}"] += 1

    def write(self, filename: str) -> None:
        path = Path(filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"format": "svstudio-functional-coverage-v1",
                                    "groups": self.groups}, indent=2) + "\n",
                        encoding="utf-8")
