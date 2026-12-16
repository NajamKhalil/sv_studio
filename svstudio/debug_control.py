"""Opt-in source execution control for the native debugger."""

from __future__ import annotations

from pathlib import Path

from . import ast as A
from .kernel import Wait
from .logic import Bits


class DebugWait(Wait):
    def __init__(self, controller: "DebugController", location, scope):
        self.controller = controller
        self.location = location
        self.scope = scope

    def install(self, kernel, process) -> None:
        self.controller.paused_process = process
        self.controller.paused = True
        self.controller.location = self.location
        self.controller.scope = self.scope.instance.path if self.scope.instance else ""
        self.controller.reason = "source"

    def uninstall(self, kernel, process) -> None:
        pass


class DebugController:
    def __init__(self, kernel):
        self.kernel = kernel
        kernel.debugger = self
        self.lines: set[tuple[str, int]] = set()
        self.signals: set[str] = set()
        self.times: set[int] = set()
        self.paused = False
        self.paused_process = None
        self.location = None
        self.scope = ""
        self.reason = ""
        self.step_pending = False
        self._installed_signals: set[str] = set()
        self._installed_times: set[int] = set()

    def set_signal(self, operation: str, path: str, literal: str | None = None) -> None:
        signal = self.kernel.design.signal_by_path(path)
        if signal is None:
            raise ValueError(f"unknown signal: {path}")
        if operation == "release":
            if literal is not None:
                raise ValueError("release takes a signal path only")
            signal.release_value()
            return
        if literal is None:
            raise ValueError(f"{operation} requires a value")
        try:
            value = Bits.parse(literal)
        except ValueError as exc:
            raise ValueError(f"invalid signal value {literal!r}: {exc}") from exc
        if operation == "deposit":
            signal.deposit_value(value)
        elif operation == "force":
            signal.force_value(value)
        else:
            raise ValueError(f"unsupported signal control: {operation}")

    def add_line(self, file: str, line: int) -> None:
        if line <= 0:
            raise ValueError("line breakpoint requires a positive line number")
        self.lines.add((str(Path(file).resolve()), line))

    def add_signal(self, path: str) -> None:
        signal = self.kernel.design.signal_by_path(path)
        if signal is None:
            raise ValueError(f"unknown signal breakpoint {path!r}")
        self.signals.add(signal.path)
        if self.kernel.started:
            self.install()

    def add_time(self, ticks: int) -> None:
        if ticks < 0 or ticks * self.kernel.time_unit_fs < self.kernel.now:
            raise ValueError("time breakpoint must not be in the past")
        self.times.add(ticks)
        if self.kernel.started:
            self.install()

    def install(self) -> None:
        for path in self.signals - self._installed_signals:
            signal = self.kernel.design.signal_by_path(path)
            signal.add_listener(lambda p=path: self._stop(f"signal {p}") if p in self.signals else None)
            self._installed_signals.add(path)
        for tick in self.times - self._installed_times:
            self.kernel.schedule_at(tick * self.kernel.time_unit_fs,
                                    lambda t=tick: self._stop(f"time {t}") if t in self.times else None)
            self._installed_times.add(tick)

    def _stop(self, reason: str) -> None:
        self.paused = True
        self.reason = reason
        self.paused_process = None
        self.location = None
        self.scope = ""

    def before_statement(self, stmt, scope):
        if stmt.loc is None or isinstance(stmt, (A.Block, A.LabelStmt)):
            return None
        key = (str(Path(stmt.loc.file).resolve()), stmt.loc.line)
        if self.step_pending or key in self.lines:
            self.step_pending = False
            return DebugWait(self, stmt.loc, scope)
        return None

    def resume(self, *, source_step: bool = False) -> None:
        self.step_pending = source_step
        process = self.paused_process
        self.paused_process = None
        self.paused = False
        if process is not None:
            process.trigger()
