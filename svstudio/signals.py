"""Four-state signals with delta-cycle change notification."""

from __future__ import annotations

from typing import Callable

from dataclasses import dataclass, field

from .logic import Bits, resolve

REG_KINDS = frozenset(
    "reg logic bit integer time byte shortint int longint real realtime shortreal genvar".split()
)


class Signal:
    """A named storage element with one or more drivers."""

    def __init__(
        self,
        name: str,
        width: int = 1,
        signed: bool = False,
        kind: str = "wire",
        initial: Bits | None = None,
        path: str = "",
    ):
        self.name = name
        self.width = max(1, width)
        self.signed = signed
        self.kind = kind
        self.path = path or name
        self.drivers: dict[object, Bits] = {}
        self.forced: Bits | None = None
        self.listeners: list[Callable[[], None]] = []
        self.kernel = None
        self.last_change_fs: int | None = None
        self.vcd_enabled = True
        default = "z" if kind not in REG_KINDS else ("0" if kind == "bit" else "x")
        start = initial if initial is not None else Bits(default * self.width)
        self.value = self.normalize(start)
        self.previous_value = self.value

    @property
    def is_variable(self) -> bool:
        return self.kind in REG_KINDS

    def normalize(self, value: Bits) -> Bits:
        value = value.resize(self.width, self.signed)
        if self.kind == "bit":
            value = Bits(value.text.replace("x", "0").replace("z", "0"))
        return value.as_signed() if self.signed else value

    def add_listener(self, callback: Callable[[], None]) -> None:
        if callback not in self.listeners:
            self.listeners.append(callback)

    def remove_listener(self, callback: Callable[[], None]) -> None:
        if callback in self.listeners:
            self.listeners.remove(callback)

    def resolve_value(self) -> Bits:
        if self.forced is not None:
            return self.forced
        if not self.drivers:
            return self.value
        if self.is_variable or len(self.drivers) == 1:
            return next(reversed(self.drivers.values()))
        return resolve(list(self.drivers.values()))

    def drive(self, driver: object, value: Bits) -> None:
        """Update one driver and notify listeners when the resolved value changes."""
        normalized = self.normalize(value)
        if driver in self.drivers:
            del self.drivers[driver]
        self.drivers[driver] = normalized
        if self.forced is not None:
            return
        new_value = self.resolve_value()
        if new_value == self.value:
            return
        self.previous_value = self.value
        self.value = new_value
        self.notify()

    def force_value(self, value: Bits) -> None:
        """Apply a persistent force that overrides all drivers until release."""
        normalized = self.normalize(value)
        self.forced = normalized
        if normalized == self.value:
            return
        self.previous_value = self.value
        self.value = normalized
        self.notify()

    def deposit_value(self, value: Bits) -> None:
        """One variable write: the next HDL assignment supersedes the deposit."""
        if not self.is_variable:
            raise ValueError(f"deposit requires a variable signal: {self.path}")
        if self.forced is not None:
            raise ValueError(f"release forced signal before deposit: {self.path}")
        if not hasattr(self, "_deposit_driver"):
            self._deposit_driver = object()
        self.drive(self._deposit_driver, value)

    def release_value(self) -> None:
        """Remove a force and restore the driver-resolved value."""
        if self.forced is None:
            return
        self.forced = None
        new_value = self.resolve_value()
        if new_value == self.value:
            return
        self.previous_value = self.value
        self.value = new_value
        self.notify()

    def force(self, value: Bits) -> None:
        """Set the resolved value directly (used during initialisation)."""
        self.force_value(value)

    def notify(self) -> None:
        if self.kernel is not None:
            self.last_change_fs = self.kernel.now
            if self.kernel.sdc_monitor is not None:
                self.kernel.sdc_monitor.observe(self, self.previous_value, self.value, self.kernel)
            if getattr(self.kernel, "power_monitor", None) is not None:
                self.kernel.power_monitor.observe(self, self.kernel)
            if self.kernel.coverage is not None:
                self.kernel.coverage.change(self, self.previous_value, self.value)
        for callback in list(self.listeners):
            if self.kernel is not None:
                self.kernel.schedule_active(callback)
            else:
                callback()

    def __repr__(self) -> str:
        return f"Signal({self.path}, {self.width}b, {self.value}, {self.kind})"


@dataclass
class Memory:
    name: str
    width: int
    left: int
    right: int
    path: str = ""
    data: dict[int, Bits] = field(default_factory=dict)

    @property
    def size(self) -> int:
        return abs(self.left - self.right) + 1

    def in_range(self, index: int) -> bool:
        lo, hi = (self.left, self.right) if self.left <= self.right else (self.right, self.left)
        return lo <= index <= hi

    def read(self, index: int) -> Bits:
        if not self.in_range(index):
            return Bits("x" * self.width)
        return self.data.get(index, Bits("x" * self.width))

    def write(self, index: int, value: Bits) -> None:
        if not self.in_range(index):
            return
        self.data[index] = value.resize(self.width)
