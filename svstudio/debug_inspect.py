"""Native process/thread and class-object inspection helpers.

This module intentionally inspects only the runtime data that the source
kernel actually owns. It does not invent VCS/UVM thread IDs, call stacks or
class handles that are not represented in the implementation.
"""

from __future__ import annotations

from pathlib import Path

from .context import Scope
from .logic import Bits
from .objects import ClassObject


def _location_text(location) -> str:
    if location is None:
        return ""
    filename = getattr(location, "file", "")
    line = getattr(location, "line", 0)
    if not filename:
        return ""
    return f"{filename}:{line}"


def _wait_text(process, kernel) -> str:
    wait = process.wait
    if wait is None:
        return ""
    from .kernel import DelayWait, EventWait, GroupWait
    if isinstance(wait, DelayWait):
        ticks = wait.delay_fs / kernel.time_unit_fs
        unit = kernel.design.time_unit
        return f"delay {ticks:g} {unit}"
    if isinstance(wait, EventWait):
        names = [signal.path for _, signal in wait.triggers]
        if names:
            shown = ", ".join(names[:3])
            return "event " + shown + (" ..." if len(names) > 3 else "")
        return "condition" if wait.condition is not None else "event"
    if isinstance(wait, GroupWait):
        kind = "join_any" if wait.any_child else "join"
        return f"{kind} {wait.group.completed}/{wait.group.total}"
    try:
        from .synchronization import ResourceWait
        if isinstance(wait, ResourceWait):
            kind = getattr(wait.resource, "kind", "resource")
            return f"{kind}.{wait.method}({wait.amount})"
    except Exception:
        pass
    from .debug_control import DebugWait
    if isinstance(wait, DebugWait):
        return "source breakpoint"
    return type(wait).__name__


def inspect_processes(kernel) -> list[dict]:
    """Return process rows with conservative state and source information."""
    debugger = kernel.debugger
    paused = bool(debugger is not None and getattr(debugger, "paused", False))
    paused_process = getattr(debugger, "paused_process", None) if debugger else None
    rows = []
    for index, process in enumerate(kernel.processes):
        if process.finished:
            state = "finished"
        elif paused and process is paused_process:
            state = "paused"
        elif kernel.current_process is process:
            state = "running"
        elif process.wait is not None:
            state = "waiting"
        elif not process.started:
            state = "ready"
        elif kernel.finished or kernel.finish_requested:
            state = "stopped"
        else:
            state = "ready"
        partition = "-"
        if getattr(process, "partition", None) is not None:
            partition = str(process.partition.index + 1)
        elif kernel.partition_count > 1 and kernel.started:
            partition = "1"
        rows.append({
            "id": index,
            "name": process.name,
            "region": process.region,
            "partition": partition,
            "state": state,
            "wait": _wait_text(process, kernel),
            "location": _location_text(getattr(process, "location", None)),
            "scope": getattr(process, "scope_path", ""),
            "steps": getattr(process, "steps", 0),
            "finished": process.finished,
        })
    return rows


def _collect_scope_objects(scope: Scope, path_prefix: str, add, seen_scopes: set[int]) -> None:
    if id(scope) in seen_scopes:
        return
    seen_scopes.add(id(scope))
    base = path_prefix
    if scope.genvars:
        pass
    for name, value in scope.objects.items():
        if value is not None:
            add(f"{base}.{name}" if base else name, value)
    if scope.object_self is not None:
        add(f"{base}.this" if base else "this", scope.object_self)
    # Parent scopes can own module/procedural-level handles too.
    if scope.parent is not None:
        _collect_scope_objects(scope.parent, path_prefix, add, seen_scopes)


def _visit_local_value(value, path_prefix: str, add, seen_scopes: set[int],
                       seen_values: set[int], depth: int = 0) -> None:
    if depth > 5:
        return
    if value is None:
        return
    if isinstance(value, Scope):
        _collect_scope_objects(value, path_prefix, add, seen_scopes)
        return
    if isinstance(value, ClassObject):
        add(path_prefix, value)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str):
                _visit_local_value(item, f"{path_prefix}.{key}" if path_prefix else key,
                                   add, seen_scopes, seen_values, depth + 1)
        return
    if isinstance(value, (list, tuple, set)):
        for index, item in enumerate(value):
            _visit_local_value(item, f"{path_prefix}[{index}]", add, seen_scopes,
                               seen_values, depth + 1)
        return
    # Do not walk arbitrary runtime handles (signals/resources/files) here.
    if isinstance(value, (Bits, int, float, str, bytes, bool)):
        return
    if id(value) in seen_values:
        return
    # Generator frames contain only a few local dictionaries; inspect simple
    # containers without attempting to resurrect arbitrary Python internals.
    if depth < 2 and isinstance(value, (dict, set)):
        seen_values.add(id(value))
        _visit_local_value(value, path_prefix, add, seen_scopes, seen_values, depth + 1)


def inspect_objects(kernel) -> list[dict]:
    """Collect reachable native class objects and their integral fields."""
    records: dict[int, dict] = {}
    order: list[int] = []

    def add(alias: str, obj: ClassObject) -> None:
        key = id(obj)
        if key not in records:
            records[key] = {
                "id": key,
                "class_name": obj.class_name,
                "handles": [],
                "fields": {name: str(value) for name, value in obj.fields.items()},
                "field_widths": {name: value.width for name, value in obj.fields.items()},
                "object": obj,
            }
            order.append(key)
        if alias and alias not in records[key]["handles"]:
            records[key]["handles"].append(alias)

    for instance in kernel.design.instances:
        for name, obj in instance.objects.items():
            if isinstance(obj, ClassObject):
                add(f"{instance.path}.{name}", obj)

    seen_scopes: set[int] = set()
    for process in kernel.processes:
        generator = getattr(process, "generator", None)
        # Follow ``yield from`` delegation so suspended nested statement
        # generators expose their locals (e.g. a class handle declared in a
        # begin block or task body).
        depth = 0
        while generator is not None and depth < 64:
            depth += 1
            frame = getattr(generator, "gi_frame", None)
            if frame is not None:
                try:
                    locals_copy = dict(frame.f_locals)
                except Exception:
                    locals_copy = {}
                seen_values: set[int] = set()
                for name, value in locals_copy.items():
                    if name in ("kernel", "diag", "ev"):
                        continue
                    _visit_local_value(value, f"{process.name}.{name}", add,
                                       seen_scopes, seen_values)
            generator = getattr(generator, "gi_yieldfrom", None)

    result = []
    for key in order:
        record = records[key]
        record["handle"] = ", ".join(record["handles"]) or f"object@{key:x}"
        result.append(record)
    return result


def parse_debug_literal(literal: str, width: int, signed: bool = False) -> Bits:
    """Parse a debugger/console numeric literal for an existing bit width.

    Accepts Verilog bit literals (``8'h5a``, ``8'sd-`` is not a Verilog form)
    plus optional leading ``+``/``-`` decimal integers such as ``-3`` for
    signed fields or ``-1`` for an all-ones unsigned value.
    """
    text = str(literal).strip()
    if not text:
        raise ValueError("empty value")
    if text[0] in "+-":
        body = text[1:].replace("_", "")
        if body.isdigit():
            value = Bits.from_int(int(text.replace("_", "")), width)
            return value.as_signed() if signed else value
        raise ValueError(
            f"signed numeric literal must be decimal, got {literal!r}")
    value = Bits.parse(text.replace("_", ""))
    value = value.resize(width, signed)
    return value.as_signed() if signed else value


def parse_field_value(old: Bits, literal: str) -> Bits:
    """Parse a debugger edit literal and resize it to an existing field width."""
    signed = type(old).__name__ == "SignedBits"
    return parse_debug_literal(literal, old.width, signed)


def set_object_field(record: dict, field: str, literal: str) -> Bits:
    """Update a native class object's integral field in place.

    Only existing scalar integral fields can be edited; no setter methods or
    access checks are modeled. The returned value is stored on the object.
    """
    obj = record.get("object")
    if not isinstance(obj, ClassObject):
        raise ValueError("object is no longer available")
    if field not in obj.fields:
        raise ValueError(f"unknown class field: {field}")
    old = obj.fields[field]
    value = parse_field_value(old, literal)
    obj.fields[field] = value
    record["fields"][field] = str(value)
    return value


def file_line(location_text: str) -> tuple[str, int] | None:
    if not location_text:
        return None
    try:
        filename, _, line = location_text.rpartition(":")
        if not filename:
            return None
        return filename, int(line)
    except ValueError:
        return None
