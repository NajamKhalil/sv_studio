"""Strict SDC create_clock binding and observed-period checks (not static timing)."""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path


@dataclass
class Clock:
    name: str
    path: str
    period_fs: int
    location: str
    last_rise: int | None = None
    periods_checked: int = 0
    violations: int = 0
    unknown_edges: int = 0


def read_clocks(paths, design) -> list[Clock]:
    clocks = []
    names, signals = set(), set()
    for filename in paths:
        try:
            lines = Path(filename).read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise ValueError(f"SDC: cannot read {filename}: {exc}") from exc
        for number, raw in enumerate(lines, 1):
            text = raw.strip()
            if not text or text.startswith("#"):
                continue
            location = f"{filename}:{number}"

            def fail(message):
                raise ValueError(f"{location}: SDC: {message}")

            # Only this fixed collection syntax is interpreted. Never evaluate Tcl.
            match = re.fullmatch(
                r"create_clock\s+(.+?)\s+\[(get_ports|get_nets)\s+"
                r"(?:\{([\w.$/]+)\}|([\w.$/]+))\]\s*", text)
            if not match:
                fail("expected create_clock -period N [-name NAME] [get_ports NAME] "
                     "or [get_nets PATH]; other SDC/Tcl syntax is unsupported")
            options, kind, braced, plain = match.groups()
            target = braced or plain
            try:
                tokens = shlex.split(options)
            except ValueError as exc:
                fail(str(exc))
            values = {}
            if len(tokens) % 2:
                fail("clock options require values")
            for index in range(0, len(tokens), 2):
                key, value = tokens[index:index + 2]
                if key not in ("-period", "-name") or key in values:
                    fail(f"unsupported or repeated clock option {key}")
                values[key] = value
            if "-period" not in values:
                fail("create_clock requires -period (nanoseconds)")
            try:
                period = Decimal(values["-period"]) * 1_000_000
            except InvalidOperation:
                fail("clock period must be a positive finite number in nanoseconds")
            if not period.is_finite() or period <= 0 or period != period.to_integral_value():
                fail("clock period must be positive with integral femtosecond precision")
            if kind == "get_ports":
                if target not in {port.name for port in design.top.module.ports}:
                    fail(f"unknown top-level port {target}")
                path = f"{design.top.path}.{target}"
            else:
                path = target.replace("/", ".")
                if "." not in path:
                    path = f"{design.top.path}.{path}"
            signal = design.signal_by_path(path)
            if signal is None or signal.width != 1:
                fail(f"clock target must be an existing scalar signal: {path}")
            name = values.get("-name", path)
            if name in names or path in signals:
                fail("multiple clocks with the same name or target are unsupported")
            names.add(name)
            signals.add(path)
            clocks.append(Clock(name, path, int(period), location))
    if paths and not clocks:
        raise ValueError("SDC: no supported clocks found")
    return clocks


class ClockMonitor:
    def __init__(self, clocks):
        self.clocks = {clock.path: clock for clock in clocks}
        self.reported = False

    def observe(self, signal, before, after, kernel):
        clock = self.clocks.get(signal.path)
        if clock is None:
            return
        if not before.is_fully_known or not after.is_fully_known:
            # Do not measure across an ambiguous transition or count an X->1
            # initialization as a verified rising edge.
            clock.last_rise = None
            clock.unknown_edges += 1
            return
        if before.text != "0" or after.text != "1":
            return
        if clock.last_rise is not None:
            actual = kernel.now - clock.last_rise
            clock.periods_checked += 1
            if actual != clock.period_fs:
                clock.violations += 1
                kernel.report_error(
                    f"{clock.location}: SDC clock {clock.name}: period {actual} fs, "
                    f"expected {clock.period_fs} fs at {kernel.now} fs")
        clock.last_rise = kernel.now

    def report(self, stream):
        if self.reported:
            return
        self.reported = True
        for clock in self.clocks.values():
            status = ("FAIL" if clock.violations else
                      "CHECKED" if clock.periods_checked else "UNOBSERVED")
            stream.write(f"SDC clock {clock.name}: {status}, "
                         f"{clock.periods_checked} periods, {clock.violations} violations, "
                         f"{clock.unknown_edges} unknown transitions\n")
