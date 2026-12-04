"""Native, live VCS/DVE feature-comparison dashboard.

No browser or HTML runtime: this is a Tk window that reads the curated feature
inventory and the latest audit evidence, recomputes weighted coverage, and can
re-run the bounded audit probes in the background.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import tkinter as tk
from tkinter import ttk, messagebox

from .product import resource_path

DEFAULT_MATRIX = "svstudio/resources/feature_matrix.json"
DEFAULT_PROBES = "svstudio/resources/probe_results.json"

STATUS_LABELS = {
    "implemented": "Implemented",
    "partial": "Partial",
    "broken": "Broken",
    "no_op": "No-op",
    "unverified": "Unverified",
    "missing": "Missing",
}

STATUS_ORDER = ("implemented", "partial", "broken", "no_op", "unverified", "missing")


def load_matrix(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def score_matrix(matrix: dict[str, Any]) -> dict[str, Any]:
    """Return overall and per-area weighted replication percentages.

    Credit comes from ``matrix['meta']['scoring']``; unknown statuses score 0.
    The result is a self-assessment, not certified VCS conformance.
    """
    scoring = matrix.get("meta", {}).get("scoring", {})
    areas: list[dict[str, Any]] = []
    total_weight = 0.0
    total_credit = 0.0
    counts = {status: 0 for status in STATUS_ORDER}
    for area in matrix.get("areas", []):
        features = area.get("features", [])
        weight = sum(float(item.get("weight", 1)) for item in features)
        credit = sum(
            float(item.get("weight", 1)) * float(scoring.get(item.get("status"), 0))
            for item in features
        )
        for item in features:
            status = item.get("status")
            if status in counts:
                counts[status] += 1
        total_weight += weight
        total_credit += credit
        areas.append({
            "name": area.get("name", ""),
            "percent": round(100 * credit / weight, 1) if weight else 0.0,
            "features": len(features),
            "weight": weight,
        })
    return {
        "overall": round(100 * total_credit / total_weight, 1) if total_weight else 0.0,
        "areas": areas,
        "counts": counts,
        "total_features": sum(counts.values()),
        "total_weight": total_weight,
    }


def probe_summary(path: str | Path) -> dict[str, int]:
    """Read a probe report and return status counts (empty if unavailable)."""
    try:
        with Path(path).open(encoding="utf-8") as handle:
            report = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    result: dict[str, int] = {}
    for item in report.get("results", []):
        status = str(item.get("status", "UNKNOWN"))
        result[status] = result.get(status, 0) + 1
    return result


class FeatureDashboard:
    def __init__(self, root: tk.Tk, matrix_path: str | Path, probes_path: str | Path):
        self.root = root
        self.matrix_path = Path(matrix_path)
        self.probes_path = Path(probes_path)
        self.filter = tk.StringVar(value="all")
        self.search = tk.StringVar(value="")
        root.title("sv_studio — VCS / DVE Feature Dashboard")
        root.geometry("1280x820")

        top = ttk.Frame(root, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text="VCS / DVE feature replication", font=("Segoe UI", 14, "bold")).pack(side="left")
        ttk.Button(top, text="Re-run audit", command=self.rerun_audit).pack(side="right", padx=2)
        ttk.Button(top, text="Export CSV", command=self.export_csv).pack(side="right", padx=2)
        ttk.Button(top, text="Refresh", command=self.refresh).pack(side="right", padx=2)

        summary = ttk.Frame(root, padding=6)
        summary.pack(fill="x")
        self.overall = tk.StringVar(value="—")
        ttk.Label(summary, text="Overall:", font=("Segoe UI", 11, "bold")).pack(side="left")
        ttk.Label(summary, textvariable=self.overall, font=("Segoe UI", 16, "bold"),
                  foreground="#0a6").pack(side="left", padx=6)
        self.overall_bar = ttk.Progressbar(summary, length=320, mode="determinate")
        self.overall_bar.pack(side="left", padx=6)
        self.counts = tk.StringVar(value="")
        ttk.Label(summary, textvariable=self.counts).pack(side="left", padx=12)
        self.status = tk.StringVar(value="Ready")
        ttk.Label(summary, textvariable=self.status).pack(side="right")

        body = ttk.Panedwindow(root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=6, pady=4)
        left = ttk.Frame(body)
        right = ttk.Frame(body)
        body.add(left, weight=1)
        body.add(right, weight=4)

        ttk.Label(left, text="Areas").pack(anchor="w")
        self.areas = ttk.Treeview(left, columns=("pct",), show="tree headings", height=14)
        self.areas.heading("#0", text="Area")
        self.areas.heading("pct", text="Replicated")
        self.areas.column("#0", width=210)
        self.areas.column("pct", width=90)
        self.areas.pack(fill="both", expand=True)
        self.areas.bind("<<TreeviewSelect>>", self.on_area)

        ttk.Label(left, text="Audit probes (latest)").pack(anchor="w", pady=(8, 0))
        self.probes = ttk.Treeview(left, columns=("count",), show="tree headings", height=6)
        self.probes.heading("#0", text="Status")
        self.probes.heading("count", text="Count")
        self.probes.column("#0", width=210)
        self.probes.column("count", width=90)
        self.probes.pack(fill="x")

        filters = ttk.Frame(right)
        filters.pack(fill="x")
        ttk.Label(filters, text="Status:").pack(side="left")
        choices = ["all", *STATUS_ORDER]
        ttk.Combobox(filters, textvariable=self.filter, values=choices, state="readonly",
                     width=14).pack(side="left", padx=4)
        ttk.Entry(filters, textvariable=self.search, width=28).pack(side="left", padx=4)
        self.filter.trace_add("write", lambda *_: self.refresh())
        self.search.trace_add("write", lambda *_: self.refresh())

        columns = ("area", "status", "note")
        self.features = ttk.Treeview(right, columns=columns, show="tree headings")
        self.features.heading("#0", text="Feature")
        self.features.heading("area", text="Area")
        self.features.heading("status", text="Status")
        self.features.heading("note", text="Evidence / note")
        self.features.column("#0", width=340)
        self.features.column("area", width=170)
        self.features.column("status", width=100)
        self.features.column("note", width=520)
        scroll = ttk.Scrollbar(right, orient="vertical", command=self.features.yview)
        self.features.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.features.pack(fill="both", expand=True)
        for status, color in (
            ("implemented", "#e6ffe9"), ("partial", "#fff6d8"), ("broken", "#ffe0e0"),
            ("no_op", "#f3e0ff"), ("unverified", "#e8e8e8"), ("missing", "#f5d5d5"),
        ):
            self.features.tag_configure(status, background=color)

        self.area_filter = "all"
        self.matrix: dict[str, Any] = {}
        self.score: dict[str, Any] = {}
        self.refresh()

    def refresh(self) -> None:
        self.matrix = load_matrix(self.matrix_path)
        self.score = score_matrix(self.matrix)
        self.overall.set(f"{self.score['overall']:.1f}%")
        self.overall_bar["value"] = self.score["overall"]
        counts = self.score["counts"]
        self.counts.set(
            "  ".join(f"{STATUS_LABELS[k]}: {v}" for k, v in counts.items())
            + f"  | {self.score['total_features']} features"
        )
        self.areas.delete(*self.areas.get_children())
        self.areas.insert("", "end", iid="all", text="All areas", values=(f"{self.score['overall']:.1f}%",))
        for area in self.score["areas"]:
            self.areas.insert("", "end", iid=area["name"],
                              text=area["name"], values=(f"{area['percent']:.1f}%",))
        self.probes.delete(*self.probes.get_children())
        for status, count in probe_summary(self.probes_path).items():
            self.probes.insert("", "end", text=status, values=(count,))
        self.populate_features()

    def populate_features(self) -> None:
        self.features.delete(*self.features.get_children())
        query = self.search.get().strip().lower()
        wanted = self.filter.get()
        for area in self.matrix.get("areas", []):
            name = area.get("name", "")
            if self.area_filter != "all" and name != self.area_filter:
                continue
            for item in area.get("features", []):
                status = item.get("status", "missing")
                if wanted != "all" and status != wanted:
                    continue
                label = item.get("name", "")
                if query and query not in (label + " " + item.get("note", "")).lower():
                    continue
                self.features.insert(
                    "", "end", text=label,
                    values=(name, STATUS_LABELS.get(status, status), item.get("note", "")),
                    tags=(status,),
                )

    def on_area(self, *_args) -> None:
        selected = self.areas.selection()
        self.area_filter = selected[0] if selected and selected[0] != "all" else "all"
        self.populate_features()

    def export_csv(self) -> None:
        import csv
        from tkinter import filedialog

        path = filedialog.asksaveasfilename(defaultextension=".csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["area", "feature", "status", "weight", "note"])
            for area in self.matrix.get("areas", []):
                for item in area.get("features", []):
                    writer.writerow([area.get("name", ""), item.get("name", ""),
                                     item.get("status", ""), item.get("weight", 1),
                                     item.get("note", "")])
        self.status.set(f"Exported {path}")

    def rerun_audit(self) -> None:
        self.status.set("Re-running bounded audit probes...")
        self.root.update_idletasks()

        def worker() -> None:
            script = Path(__file__).resolve().parent.parent / "scripts" / "audit_compatibility.py"
            try:
                proc = subprocess.run(
                    [sys.executable, str(script), "--output", str(self.probes_path)],
                    capture_output=True, text=True, timeout=300,
                )
                message = "Audit complete" if proc.returncode == 0 else f"Audit exit {proc.returncode}"
            except Exception as exc:  # noqa: BLE001 - surfaced in the UI
                message = f"Audit failed: {exc}"
            self.root.after(0, lambda: (self.status.set(message), self.refresh()))

        threading.Thread(target=worker, daemon=True).start()


def launch_feature_dashboard(matrix_path: str | Path | None = None,
                             probes_path: str | Path | None = None) -> int:
    matrix = Path(matrix_path) if matrix_path else Path(resource_path(DEFAULT_MATRIX))
    probes = Path(probes_path) if probes_path else Path(resource_path(DEFAULT_PROBES))
    if not matrix.is_file():
        raise FileNotFoundError(f"feature matrix not found: {matrix}")
    root = tk.Tk()
    FeatureDashboard(root, matrix, probes)
    root.mainloop()
    return 0
