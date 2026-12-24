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


class Partition:
    """Per-partition event queues for deterministic partitioned simulation.

    Partitions share the global design, signals and time, but each tracks its
    own active/inactive/reactive/NBA queues and delayed event heap. A master
    scheduler services partitions in a fixed index order at every time step,
    so results are deterministic for any partition count given the same seed
    and inputs. This is single-threaded deterministic scheduling (not true
    parallel execution) and is offered as a bounded multicore-equivalent
    subset; see docs/PARTITIONED_SIMULATION.md.
    """

    def __init__(self, index: int):
        self.index = index
        self.active: deque[Callable[[], None]] = deque()
        self.inactive: deque[Callable[[], None]] = deque()
        self.reactive: deque[Callable[[], None]] = deque()
        self.re_inactive: deque[Callable[[], None]] = deque()
        self.nba: deque[Callable[[], None]] = deque()
        self.re_nba: deque[Callable[[], None]] = deque()
        self.delayed: list[tuple[int, int, Callable[[], None], int]] = []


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
        if self.delay_fs == 0:
            (kernel.re_inactive if process.region == "reactive" else kernel.inactive).append(self.callback)
        else:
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
                old, new = signal.previous_value.text[-1], signal.value.text[-1]
                triggered = (old == "0" and new in "1xz") or (old in "xz" and new == "1")
            elif kind == "negedge":
                old, new = signal.previous_value.text[-1], signal.value.text[-1]
                triggered = (old == "1" and new in "0xz") or (old in "xz" and new == "0")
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


class ProcessGroup:
    """Completion state shared by child processes of one fork statement."""

    def __init__(self, total: int):
        self.total = total
        self.completed = 0
        self.listeners: list[Callable[[], None]] = []

    def child_done(self) -> None:
        self.completed += 1
        for callback in list(self.listeners):
            callback()


class GroupWait(Wait):
    def __init__(self, group: ProcessGroup, any_child: bool):
        self.group = group
        self.any_child = any_child
        self.callback: Callable[[], None] | None = None
        self.notified = False

    def ready(self) -> bool:
        return self.group.completed >= (1 if self.any_child else self.group.total)

    def install(self, kernel: "Kernel", process: "Process") -> None:
        def notify() -> None:
            if self.ready() and not self.notified:
                self.notified = True
                kernel.schedule_active(process.trigger)

        self.callback = notify
        self.group.listeners.append(notify)
        notify()

    def uninstall(self, kernel: "Kernel", process: "Process") -> None:
        if self.callback in self.group.listeners:
            self.group.listeners.remove(self.callback)


class Process:
    """A coroutine representing an always/initial/continuous-assign process."""

    def __init__(self, kernel: "Kernel", name: str, generator,
                 on_done: Callable[[], None] | None = None, region: str = "active"):
        self.kernel = kernel
        self.name = name
        self.generator = generator
        self.wait: Wait | None = None
        self.finished = False
        self.on_done = on_done
        self.region = region
        self.partition = None
        # Native thread/process inspector metadata. These fields are updated
        # while the process runs and are intentionally plain Python data.
        self.started = False
        self.location = None
        self.scope_path = ""
        self.steps = 0

    def complete(self) -> None:
        self.finished = True
        if self.on_done is not None:
            self.on_done()

    def start(self) -> None:
        self.started = True
        self.step()

    def step(self, value=None) -> None:
        if self.finished:
            return
        self.started = True
        self.steps += 1
        if self.wait is not None:
            self.wait.uninstall(self.kernel, self)
            self.wait = None
        previous = self.kernel.current_region
        previous_process = self.kernel.current_process
        previous_partition = self.kernel.current_partition
        self.kernel.current_process = self
        self.kernel.current_region = self.region
        if self.kernel.partition_count > 1:
            self.kernel.current_partition = self.partition
        try:
            resumed = self.generator.send(value)
            # Suspend while this process's partition is current so that any
            # delay/event waits it installs are routed to the correct
            # partition queue rather than the global (single-partition) queue.
            self.suspend(resumed)
        except StopIteration:
            self.complete()
            return
        except Exception as exc:  # keep one broken process from killing the run
            self.kernel.report_error(f"process {self.name}: {type(exc).__name__}: {exc}")
            self.complete()
            return
        finally:
            self.kernel.current_region = previous
            self.kernel.current_process = previous_process
            if self.kernel.partition_count > 1:
                self.kernel.current_partition = previous_partition

    def trigger(self, value=None) -> None:
        if self.finished:
            return
        if self.wait is not None:
            self.wait.uninstall(self.kernel, self)
            self.wait = None
        self.kernel.schedule_process(self.region, lambda: self.step(value))

    def suspend(self, resumed) -> None:
        if isinstance(resumed, Wait):
            self.wait = resumed
            resumed.install(self.kernel, self)
        else:
            self.kernel.schedule_process(self.region, self.step)


class Kernel:
    def __init__(self, design, options: dict | None = None, stdout=None, diag: DiagnosticBag | None = None):
        self.design = design
        self.options = dict(options or {})
        self.xprop = self.options.get("xprop", "vmerge")
        if self.xprop not in ("vmerge", "tmerge", "xmerge"):
            raise ValueError(f"unsupported xprop mode: {self.xprop}")
        if self.xprop != "vmerge" and self.options.get("coverage_modes"):
            raise ValueError("xprop with code coverage instrumentation is unsupported")
        self.debugger = None
        self.current_process = None
        self.coverage = None
        if self.options.get("coverage_modes"):
            from .coverage import Coverage
            self.coverage = Coverage(design, set(self.options["coverage_modes"]))
        from .coverage import FunctionalCoverage
        self.functional_coverage = FunctionalCoverage(design)
        from .dpi import DPIHost
        self.dpi = DPIHost(self.options.get("dpi_libraries", []))
        self.diag = diag if diag is not None else DiagnosticBag()
        self.stdout = stdout if stdout is not None else sys.stdout
        self.now = 0  # femtoseconds
        self.active: deque[Callable[[], None]] = deque()
        self.inactive: deque[Callable[[], None]] = deque()
        self.reactive: deque[Callable[[], None]] = deque()
        self.re_inactive: deque[Callable[[], None]] = deque()
        self.re_nba: deque[Callable[[], None]] = deque()
        self.current_region = "active"
        self.postponed: deque[Callable[[], None]] = deque()
        self.finalizers = []
        self.finalizing = False
        self.finalized = False
        self.statement_steps = 0
        self.max_statement_steps = int(self.options.get("max_statement_steps", 200000))
        self.nba: deque[Callable[[], None]] = deque()
        self.delayed: list[tuple[int, int, Callable[[], None]]] = []
        self._event_counter = itertools.count()
        self.processes: list[Process] = []
        self.finished = False
        self.finish_requested = False
        self.exit_code = 0
        self.sdc_monitor = None
        if self.options.get("sdc_files"):
            from .sdc import ClockMonitor, read_clocks
            self.sdc_monitor = ClockMonitor(read_clocks(self.options["sdc_files"], design))
        self.power_monitor = None
        if self.options.get("upf_files"):
            from .power import PowerMonitor, read_power_intent
            self.power_monitor = PowerMonitor(read_power_intent(self.options["upf_files"], design))
        self.time_unit_fs = getattr(design, "time_unit_multiplier", 1) * TIME_UNIT_FS[design.time_unit]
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
        self.saved_state = None
        self._delta_steps = 0
        self.max_delta_steps = int(self.options.get("max_delta_steps", 200000))
        self.started = False
        self.partition_count = int(self.options.get("partition_count", 1))
        if self.partition_count < 1:
            self.partition_count = 1
        self.partitions: list = []
        self.current_partition: Partition | None = None

    # ------------------------------------------------------------------ #
    # Scheduling
    # ------------------------------------------------------------------ #
    def schedule_active(self, callback: Callable[[], None]) -> None:
        if self.partition_count > 1 and self.current_partition is not None:
            self.current_partition.active.append(callback)
        else:
            self.active.append(callback)

    def schedule_process(self, region: str, callback: Callable[[], None]) -> None:
        if self.partition_count > 1 and self.current_partition is not None:
            target = (
                self.current_partition.reactive
                if region == "reactive"
                else self.current_partition.active
            )
        else:
            target = self.reactive if region == "reactive" else self.active
        target.append(callback)

    def schedule_nba(self, callback: Callable[[], None]) -> None:
        if self.partition_count > 1 and self.current_partition is not None:
            target = (
                self.current_partition.re_nba
                if self.current_region == "reactive"
                else self.current_partition.nba
            )
        else:
            target = self.re_nba if self.current_region == "reactive" else self.nba
        target.append(callback)

    def schedule_at(self, when: int, callback: Callable[[], None]) -> None:
        counter = next(self._event_counter)
        if self.partition_count > 1 and self.current_partition is not None:
            entry = (when, counter, callback, self.current_partition.index)
            self.current_partition.delayed.append(entry)
            heapq.heapify(self.current_partition.delayed)
        else:
            heapq.heappush(self.delayed, (when, counter, callback))

    def cancel_at(self, callback: Callable[[], None]) -> None:
        if self.partition_count > 1:
            for part in self.partitions:
                part.delayed = [
                    (t, n, cb, pi) for t, n, cb, pi in part.delayed if cb is not callback
                ]
                heapq.heapify(part.delayed)
        else:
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
        if self.started:
            return
        self.started = True
        from .statements import build_processes

        for signal in self.design.all_signals:
            signal.kernel = self
            signal.add_listener(lambda s=signal: self.record_change(s))
        from .timing import install_timing_checks
        install_timing_checks(self)
        build_processes(self)
        if self.debugger is not None:
            self.debugger.install()
        # Set up command-line VCD dumping before starting processes: an
        # `initial $dumpfile` may run during process startup and should not
        # trigger a second writer.
        if self.options.get("vcd"):
            from .vcd import VCDWriter

            self.vcd = VCDWriter(self.options["vcd"], self.design, self.time_unit_fs)
            self.vcd.dump_header()
            self.vcd.dump_values(0, self.design.all_signals)
        if self.power_monitor is not None:
            self.power_monitor.initialize(self)
        if self.partition_count > 1:
            self.partitions = [Partition(i) for i in range(self.partition_count)]
            for index, process in enumerate(list(self.processes)):
                process.partition = self.partitions[index % self.partition_count]
                part = process.partition
                (part.reactive if process.region == "reactive" else part.active).append(
                    process.start
                )
        else:
            for process in list(self.processes):
                if process.region == "reactive":
                    self.reactive.append(process.start)
                else:
                    process.start()

    def record_change(self, signal: Signal) -> None:
        self.changed_signals.add(signal)

    def report_error(self, message: str) -> None:
        self.exit_code = 1
        self.diag.error(message)
        self.stdout.write(f"error: {message}\n")

    def run(self) -> int:
        try:
            while self.advance():
                pass
        finally:
            self.close()
        return self.exit_code

    def advance(self, until_fs: int | None = None, budget: int = 1000) -> bool:
        """Execute a bounded batch; preserve queues when paused at a time boundary.

        Return whether execution remains runnable. A time boundary is inclusive:
        active and NBA work at that time is drained before returning.
        """
        if until_fs is not None and until_fs < self.now:
            raise ValueError("cannot run backwards")
        self.start()
        if self.partition_count > 1:
            return self._advance_partitioned(until_fs, budget)
        for _ in range(budget):
            if self.debugger is not None and self.debugger.paused:
                return True
            if self.finished or self.finish_requested:
                self.settle()
                return False
            if self.active:
                self._delta_steps += 1
                if self._delta_steps > self.max_delta_steps:
                    self.report_error("delta-cycle limit exceeded; possible zero-delay oscillation")
                    self.exit_code = 1
                    self.finished = True
                    return False
                self.active.popleft()()
            elif self.inactive:
                self.active.extend(self.inactive)
                self.inactive.clear()
            elif self.nba:
                callbacks = list(self.nba)
                self.nba.clear()
                for callback in callbacks:
                    callback()
            elif self.reactive:
                self._delta_steps += 1
                if self._delta_steps > self.max_delta_steps:
                    self.report_error("delta-cycle limit exceeded; possible reactive oscillation")
                    self.finished = True
                    return False
                self.reactive.popleft()()
            elif self.re_inactive:
                self.reactive.extend(self.re_inactive)
                self.re_inactive.clear()
            elif self.re_nba:
                callbacks = list(self.re_nba)
                self.re_nba.clear()
                for callback in callbacks:
                    callback()
            else:
                self.settle()
                if not self.delayed:
                    self.finished = True
                    return False
                when = self.delayed[0][0]
                if self.max_time_fs is not None and when > self.max_time_fs:
                    self.finished = True
                    return False
                if until_fs is not None and when > until_fs:
                    self.now = until_fs
                    return False
                when, _, callback = heapq.heappop(self.delayed)
                self.now = max(self.now, when)
                self._delta_steps = 0
                self.statement_steps = 0
                callback()
        return True

    # ------------------------------------------------------------------ #
    # Deterministic partitioned simulation (multicore-equivalent subset)
    # ------------------------------------------------------------------ #
    def _advance_partitioned(self, until_fs: int | None = None, budget: int = 10000) -> bool:
        """Service partitions in fixed index order at every time step.

        Each partition's delta-cycle work is drained before moving to the next
        partition; time then advances to the earliest delayed event across all
        partitions. Results are deterministic for any partition count given the
        same seed and inputs. This is single-threaded deterministic scheduling,
        not true parallel execution.
        """
        for _ in range(budget):
            if self.debugger is not None and self.debugger.paused:
                return True
            if self.finished or self.finish_requested:
                self.settle()
                return False
            any_work = False
            for part in self.partitions:
                if self._drain_partition_until_quiescent(part):
                    any_work = True
            self.settle()
            if not any_work:
                next_time = self._min_partition_delayed_time()
                if next_time is None:
                    self.finished = True
                    return False
                if self.max_time_fs is not None and next_time > self.max_time_fs:
                    self.finished = True
                    return False
                if until_fs is not None and next_time > until_fs:
                    self.now = until_fs
                    return False
                self.now = next_time
                self.statement_steps = 0
                self._fire_due_partitions(next_time)
        return True

    def _drain_partition_until_quiescent(self, part: Partition) -> bool:
        """Drain one partition's regions until quiescent at the current time.

        Returns whether any work was performed.
        """
        did_work = False
        local_delta = 0
        while True:
            if part.active:
                local_delta += 1
                if local_delta > self.max_delta_steps:
                    self.report_error("delta-cycle limit exceeded; possible zero-delay oscillation")
                    self.exit_code = 1
                    self.finished = True
                    return False
                part.active.popleft()()
                did_work = True
                continue
            if part.inactive:
                part.active.extend(part.inactive)
                part.inactive.clear()
                did_work = True
                continue
            if part.nba:
                callbacks = list(part.nba)
                part.nba.clear()
                for callback in callbacks:
                    callback()
                did_work = True
                continue
            if part.reactive:
                local_delta += 1
                if local_delta > self.max_delta_steps:
                    self.report_error("delta-cycle limit exceeded; possible reactive oscillation")
                    self.finished = True
                    return False
                part.reactive.popleft()()
                did_work = True
                continue
            if part.re_inactive:
                part.reactive.extend(part.re_inactive)
                part.re_inactive.clear()
                did_work = True
                continue
            if part.re_nba:
                callbacks = list(part.re_nba)
                part.re_nba.clear()
                for callback in callbacks:
                    callback()
                did_work = True
                continue
            break
        return did_work

    def _min_partition_delayed_time(self) -> int | None:
        next_time: int | None = None
        for part in self.partitions:
            if part.delayed:
                when = part.delayed[0][0]
                if next_time is None or when < next_time:
                    next_time = when
        return next_time

    def _fire_due_partitions(self, when: int) -> None:
        for part in self.partitions:
            due = [entry for entry in part.delayed if entry[0] <= when]
            remaining = [entry for entry in part.delayed if entry[0] > when]
            part.delayed = remaining
            heapq.heapify(part.delayed)
            for entry in sorted(due, key=lambda e: e[1]):
                self.current_partition = part
                entry[2]()

    def close(self) -> None:
        """Release waveform resources on completion or debugger shutdown."""
        if not self.finalized:
            if self.options.get("save_state") and self.saved_state is None:
                from .state import capture_state

                self.saved_state = capture_state(self, self.options.get("save_state_snapshot", {}))
            self.finalized = True
            self.finalizing = True
            for process in self.finalizers:
                process.step()
            self.finalizing = False
        for handle in self.open_files.values():
            handle.close()
        self.open_files.clear()
        if self.vcd is not None:
            self.vcd.close()
            self.vcd = None
        if self.sdc_monitor is not None:
            self.sdc_monitor.report(self.stdout)
        if self.power_monitor is not None:
            self.power_monitor.report(self.stdout)

    def settle(self) -> None:
        while self.postponed:
            self.postponed.popleft()()
        for monitor in list(self.monitors):
            monitor()
        if self.vcd is not None and self.changed_signals:
            self.vcd.dump_values(self.now, list(self.changed_signals))
        self.changed_signals.clear()

    def add_process(self, name: str, generator, region: str = "active") -> Process:
        process = Process(self, name, generator, region=region)
        self.processes.append(process)
        return process
