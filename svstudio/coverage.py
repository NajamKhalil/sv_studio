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
