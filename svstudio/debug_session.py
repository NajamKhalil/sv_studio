"""Restricted Tcl-list command parsing and native debugger session JSON."""

from __future__ import annotations

import json
import re
import tkinter as tk
from pathlib import Path

from .wave_controls import (
    RADICES, _parse_bit_range, compile_wave_expression, wave_expression_refs,
)


def parse_command(text: str, tcl=None) -> list[str]:
    """Parse Tcl list quoting/braces, without evaluating Tcl substitutions."""
    if ";" in text or "\n" in text or "\r" in text:
        raise ValueError("one command per line; Tcl substitutions and command chaining are unsupported")
    try:
        return list((tcl or tk.Tcl()).splitlist(text))
    except tk.TclError as exc:
        raise ValueError(f"invalid Tcl-style command: {exc}") from exc


def validate_session_startup(filename: str) -> dict:
    """Validate a bounded DVE ``-session`` file without a loaded design.

    Returns a summary with ``kind`` (``empty``, ``json`` or ``script``) and
    optional ``data``/``commands``. This intentionally accepts only native
    session JSON or the bounded Tcl-list console scripts used by the native
    debugger; it is not a full DVE Tcl session interpreter.
    """
    path = Path(filename)
    if not path.is_file():
        raise ValueError(f"session file not found: {filename}")
    size = path.stat().st_size
    if size > 1_000_000:
        raise ValueError("session file exceeds 1 MB")
    text = path.read_text(encoding="utf-8")
    stripped = text.strip()
    if not stripped:
        return {"kind": "empty", "data": None, "commands": []}
    if stripped.startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid session JSON: {exc}") from exc
        if not isinstance(data, dict) or data.get("format") != "svstudio-native-session-v1":
            raise ValueError("unsupported session format")
        required = ("waves", "watches", "groups", "breakpoints", "zoom", "scope",
                    "window_geometry", "active_view")
        missing = [key for key in required if key not in data]
        if missing:
            raise ValueError(f"incomplete session data: missing {', '.join(missing)}")
        if not isinstance(data["waves"], list) or not isinstance(data["watches"], list):
            raise ValueError("invalid session signal lists")
        if not isinstance(data["groups"], dict):
            raise ValueError("invalid signal groups")
        if not isinstance(data["breakpoints"], dict):
            raise ValueError("invalid session breakpoints")
        if type(data["active_view"]) is not int or data["active_view"] < 0:
            raise ValueError("invalid session window layout")
        return {"kind": "json", "data": data, "commands": []}
    if size > 65536:
        raise ValueError("session script exceeds 64 KB")
    lines = text.splitlines()
    if len(lines) > 1000:
        raise ValueError("session script exceeds 1000 lines")
    commands = []
    for line in lines:
        if not line.strip() or line.lstrip().startswith(("#", "//")):
            continue
        words = parse_command(line)
        if not words:
            continue
        if words[0] in ("run", "step", "source-step", "restart", "source"):
            raise ValueError(
                "simulation-control or nested source commands in session scripts are not supported")
        commands.append(words)
    return {"kind": "script", "data": None, "commands": commands}


def save_session(app, filename: str) -> None:
    data = {
        "format": "svstudio-native-session-v1",
        "scope": app.hierarchy.selection()[0] if app.hierarchy.selection() else "",
        "waves": list(app.selected),
        "watches": list(app.watched),
        "zoom": app.zoom,
        "window_geometry": app.root.geometry(),
        "active_view": app.views.index(app.views.select()),
        "groups": app.signal_groups,
        "radices": app.radices,
        "virtual_waves": dict(getattr(app, "virtual_waves", {})),
        "breakpoints": {
            "lines": [list(item) for item in sorted(app.debug_control.lines)],
            "signals": sorted(app.debug_control.signals),
            "times": sorted(app.debug_control.times),
        },
    }
    Path(filename).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def load_session(app, filename: str) -> None:
    path = Path(filename)
    if path.stat().st_size > 1_000_000:
        raise ValueError("session file exceeds 1 MB")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid session JSON: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != "svstudio-native-session-v1":
        raise ValueError("unsupported session format")
    try:
        waves, watches, groups = data["waves"], data["watches"], data["groups"]
        breaks = data["breakpoints"]
        lines, signals, times = breaks["lines"], breaks["signals"], breaks["times"]
        zoom, scope = data["zoom"], data["scope"]
        geometry, view = data["window_geometry"], data["active_view"]
    except (KeyError, TypeError) as exc:
        raise ValueError("incomplete session data") from exc
    if not isinstance(waves, list) or not isinstance(watches, list):
        raise ValueError("invalid session signal lists")
    if not isinstance(groups, dict) or any(not isinstance(name, str) or
                                            not isinstance(items, list)
                                            for name, items in groups.items()):
        raise ValueError("invalid signal groups")
    paths = [*waves, *watches, *(item for values in groups.values() for item in values)]
    radices = data.get("radices", {})
    if not isinstance(radices, dict) or any(
            not isinstance(name, str) or not isinstance(radix, str) or radix not in RADICES
            for name, radix in radices.items()):
        raise ValueError("invalid session radices")
    virtual_waves = data.get("virtual_waves", {})
    if not isinstance(virtual_waves, dict) or any(
            not isinstance(name, str) or not isinstance(expr, str)
            for name, expr in virtual_waves.items()):
        raise ValueError("invalid session virtual waves")
    for name, expr in virtual_waves.items():
        if not name or name[0].isdigit():
            raise ValueError("invalid session virtual wave name")
        try:
            refs = wave_expression_refs(expr)
        except Exception as exc:
            raise ValueError(f"invalid virtual wave expression for {name}: {exc}") from exc
        for ref in refs:
            if app.kernel.design.signal_by_path(ref) is None:
                raise ValueError("session references an unknown signal")
    def _validate_wave_row(row: str) -> None:
        if not isinstance(row, str):
            raise ValueError("session references an unknown signal")
        if row.startswith("expr:"):
            if row[5:] not in virtual_waves:
                raise ValueError("session references an unknown virtual signal")
            return
        if "[" in row and row.endswith("]"):
            path_name, _, suffix = row.rpartition("[")
            if app.kernel.design.signal_by_path(path_name) is not None:
                try:
                    rng = _parse_bit_range("[" + suffix)
                except Exception as exc:
                    raise ValueError("session references an invalid bus slice") from exc
                signal = app.kernel.design.signal_by_path(path_name)
                if min(rng.msb, rng.lsb) < 0 or max(rng.msb, rng.lsb) >= signal.width:
                    raise ValueError("session references an invalid bus slice")
                return
        if app.kernel.design.signal_by_path(row) is None:
            raise ValueError("session references an unknown signal")

    for row in [*paths, *list(radices)]:
        _validate_wave_row(row)
    if not isinstance(signals, list):
        raise ValueError("invalid session signal breakpoints")
    for item in signals:
        if not isinstance(item, str) or app.kernel.design.signal_by_path(item) is None:
            raise ValueError("session references an unknown signal")
    if (not isinstance(lines, list) or not isinstance(times, list) or
            any(not isinstance(item, list) or len(item) != 2 or
                not isinstance(item[0], str) or type(item[1]) is not int or
                item[1] <= 0 for item in lines) or
            any(type(tick) is not int or tick < 0 or
                tick * app.kernel.time_unit_fs < app.kernel.now for tick in times)):
        raise ValueError("invalid or expired session breakpoint")
    if type(zoom) not in (int, float) or not 1 <= zoom <= 64:
        raise ValueError("invalid session zoom")
    if not isinstance(scope, str):
        raise ValueError("invalid session scope")
    if scope and scope not in app.instances:
        raise ValueError("session references an unknown scope")
    if (not isinstance(geometry, str) or
            not re.fullmatch(r"\d+x\d+(?:[+-]\d+[+-]\d+)?", geometry) or
            type(view) is not int or not 0 <= view < len(app.views.tabs())):
        raise ValueError("invalid session window layout")
    app.selected = list(dict.fromkeys(waves))
    app.watched = list(dict.fromkeys(watches))
    app.signal_groups = {name: list(dict.fromkeys(items)) for name, items in groups.items()}
    app.radices = dict(radices)
    app.virtual_waves = dict(virtual_waves)
    app.zoom = zoom
    app.debug_control.lines = set((file, line) for file, line in lines)
    app.debug_control.signals = set(signals)
    app.debug_control.times = set(times)
    app.line_breakpoints = set(app.debug_control.lines)
    app.signal_breakpoints = set(app.debug_control.signals)
    app.time_breakpoints = set(app.debug_control.times)
    if app.kernel.started:
        app.debug_control.install()
    app.watch.delete(*app.watch.get_children())
    for signal in app.watched:
        app.insert_watch(signal)
    if app.watched:
        app.data_tabs.add(app.watch.master, text="Watch")
    else:
        app.data_tabs.hide(app.watch.master)
    if scope:
        if not app.hierarchy.exists(scope):
            app.scope_filter.set("")
            app.filter_hierarchy()
        app.hierarchy.selection_set(scope)
        app.show_scope()
    if app.selected:
        app.focus_wave()
    app.root.geometry(geometry)
    app.views.select(app.views.tabs()[view])
    app.refresh()
