"""Event-driven simulation kernel: delta cycles, NBA region and time wheel."""

from __future__ import annotations

import heapq
import itertools
import random
import sys
from collections import deque
from typing import Callable, Iterable

from .context import Scope
from .diagnostics import DiagnosticBag
from .expressions import Evaluator
from .logic import Bits
from .signals import Signal

TIME_UNIT_FS = {
    "s": 10**15,
    "ms": 10**12,
    "us": 10**9,
    "ns": 10**6,
    "ps": 10**3,
    "fs": 1,
}


class Wait:
    """Base class for process suspension conditions."""

    def install(self, kernel: "Kernel", process: "Process") -> None:
        kernel.schedule_active(process.step)

    def uninstall(self, kernel: "Kernel", process: "Process") -> None:
        pass


class DelayWait(Wait):
    def __init__(self, delay_fs: int):
        self.delay_fs = delay_fs
        self.callback: Callable[[], None] | None = None

    def install(self, kernel: "Kernel", process: "Process") -> None:
        self.callback = lambda: process.trigger()
        kernel.schedule_at(kernel.now + self.delay_fs, self.callback)

    def uninstall(self, kernel: "Kernel", process: "Process") -> None:
        if self.callback:
            kernel.cancel_at(self.callback)


class EventWait(Wait):
    """Wait for edge/change events on a set of signals, or a condition."""

    def __init__(
        self,
        triggers: Iterable[tuple[str, Signal]] = (),
        condition: Callable[[], bool] | None = None,
    ):
        self.triggers = list(triggers)
        self.condition = condition
        self.callbacks: list[tuple[Signal, Callable[[], None]]] = []

    def install(self, kernel: "Kernel", process: "Process") -> None:
        if self.condition is not None and self.condition():
            kernel.schedule_active(lambda: process.trigger())
            return
        for kind, signal in self.triggers:
            callback = self.make_callback(kernel, process, kind, signal)
            signal.add_listener(callback)
            self.callbacks.append((signal, callback))

    def make_callback(self, kernel: "Kernel", process: "Process", kind: str, signal: Signal) -> Callable[[], None]:
        def callback() -> None:
            if kind == "change":
                triggered = True
            elif kind == "posedge":
                triggered = signal.previous_value.to_uint() == 0 and signal.value.to_uint() == 1
            elif kind == "negedge":
                triggered = signal.previous_value.to_uint() == 1 and signal.value.to_uint() == 0
            elif kind == "edge":
                triggered = signal.previous_value != signal.value and signal.value.is_fully_known
            else:
                triggered = False
            if triggered and (self.condition is None or self.condition()):
                process.trigger()
        return callback

    def uninstall(self, kernel: "Kernel", process: "Process") -> None:
        for signal, callback in self.callbacks:
            signal.remove_listener(callback)
        self.callbacks.clear()


class Process:
    """A coroutine representing an always/initial/continuous-assign process."""

    def __init__(self, kernel: "Kernel", name: str, generator):
        self.kernel = kernel
        self.name = name
        self.generator = generator
        self.wait: Wait | None = None
        self.finished = False

    def start(self) -> None:
        self.step()

    def step(self, value=None) -> None:
        if self.finished:
            return
        if self.wait is not None:
            self.wait.uninstall(self.kernel, self)
            self.wait = None
        try:
            resumed = self.generator.send(value)
        except StopIteration:
            self.finished = True
            return
        except Exception as exc:  # keep one broken process from killing the run
            self.kernel.report_error(f"process {self.name}: {type(exc).__name__}: {exc}")
            self.finished = True
            return
        self.suspend(resumed)

    def trigger(self, value=None) -> None:
        if self.finished:
            return
        if self.wait is not None:
            self.wait.uninstall(self.kernel, self)
            self.wait = None
        self.kernel.schedule_active(lambda: self.step(value))

    def suspend(self, resumed) -> None:
        if isinstance(resumed, Wait):
            self.wait = resumed
            resumed.install(self.kernel, self)
        else:
            self.kernel.schedule_active(self.step)


class Kernel:
    def __init__(self, design, options: dict | None = None, stdout=None, diag: DiagnosticBag | None = None):
        self.design = design
        self.options = dict(options or {})
        self.diag = diag if diag is not None else DiagnosticBag()
        self.stdout = stdout if stdout is not None else sys.stdout
        self.now = 0  # femtoseconds
        self.active: deque[Callable[[], None]] = deque()
        self.nba: deque[Callable[[], None]] = deque()
        self.delayed: list[tuple[int, int, Callable[[], None]]] = []
        self._event_counter = itertools.count()
        self.processes: list[Process] = []
        self.finished = False
        self.finish_requested = False
        self.exit_code = 0
        self.time_unit_fs = TIME_UNIT_FS[design.time_unit]
        self.max_time_fs = int(self.options.get("max_time", 0) * self.time_unit_fs) if self.options.get("max_time") else None
        self.rng = random.Random(self.options.get("seed", 1))
        self.vcd = None
        self.monitors: list[Callable[[], None]] = []
        self.monitor_cache: dict[int, str] = {}
        self.open_files: dict[int, object] = {}
        self.changed_signals: set[Signal] = set()
        self.assertions: list[dict] = []
        self.assertion_stats: dict[str, dict[str, int]] = {}
        self.assertion_failures: list[str] = []
        self.property_state: dict[int, dict] = {}
        self._delta_steps = 0
        self.max_delta_steps = int(self.options.get("max_delta_steps", 200000))

    # ------------------------------------------------------------------ #
    # Scheduling
    # ------------------------------------------------------------------ #
    def schedule_active(self, callback: Callable[[], None]) -> None:
        self.active.append(callback)

    def schedule_nba(self, callback: Callable[[], None]) -> None:
        self.nba.append(callback)

    def schedule_at(self, when: int, callback: Callable[[], None]) -> None:
        heapq.heappush(self.delayed, (when, next(self._event_counter), callback))

    def cancel_at(self, callback: Callable[[], None]) -> None:
        self.delayed = [(t, n, cb) for t, n, cb in self.delayed if cb is not callback]
        heapq.heapify(self.delayed)

    def delay_to_fs(self, value: Bits | int) -> int:
        ticks = value if isinstance(value, int) else value.to_uint()
        if ticks is None:
            ticks = 0
        return int(ticks) * self.time_unit_fs

    def time_value(self) -> Bits:
        return Bits.from_int(self.now // self.time_unit_fs, 64)

    # ------------------------------------------------------------------ #
    def start(self) -> None:
        from .statements import build_processes

        for signal in self.design.all_signals:
            signal.kernel = self
            signal.add_listener(lambda s=signal: self.record_change(s))
        build_processes(self)
        # Set up command-line VCD dumping before starting processes: an
        # `initial $dumpfile` may run during process startup and should not
        # trigger a second writer.
        if self.options.get("vcd"):
            from .vcd import VCDWriter

            self.vcd = VCDWriter(self.options["vcd"], self.design, self.time_unit_fs)
            self.vcd.dump_header()
            self.vcd.dump_values(0, self.design.all_signals)
        for process in list(self.processes):
            process.start()

    def record_change(self, signal: Signal) -> None:
        self.changed_signals.add(signal)

    def report_error(self, message: str) -> None:
        self.diag.error(message)
        self.stdout.write(f"error: {message}\n")

    def run(self) -> int:
        try:
            self.start()
            while not self.finished and not self.finish_requested:
                if self.active:
                    self._delta_steps += 1
                    if self._delta_steps > self.max_delta_steps:
                        self.report_error("delta-cycle limit exceeded; possible zero-delay oscillation")
                        break
                    callback = self.active.popleft()
                    callback()
                    continue
                if self.nba:
                    callbacks = list(self.nba)
                    self.nba.clear()
                    for callback in callbacks:
                        callback()
                    continue
                self.settle()
                if not self.delayed:
                    break
                when, _, callback = heapq.heappop(self.delayed)
                if self.max_time_fs is not None and when > self.max_time_fs:
                    break
                self.now = max(self.now, when)
                self._delta_steps = 0
                self._needs_settle = True
                callback()
        finally:
            if self.vcd is not None:
                self.vcd.close()
        return self.exit_code

    def settle(self) -> None:
        for monitor in list(self.monitors):
            monitor()
        if self.vcd is not None and self.changed_signals:
            self.vcd.dump_values(self.now, list(self.changed_signals))
        self.changed_signals.clear()

    def add_process(self, name: str, generator) -> Process:
        process = Process(self, name, generator)
        self.processes.append(process)
        return process
