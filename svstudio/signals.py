"""Four-state signals with delta-cycle change notification."""

from __future__ import annotations

from typing import Callable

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
        self.listeners: list[Callable[[], None]] = []
        self.kernel = None
        self.vcd_enabled = True
        start = initial if initial is not None else (Bits("z") if kind not in REG_KINDS else Bits("0" * self.width))
        self.value = start.resize(self.width, signed)
        self.previous_value = self.value

    @property
    def is_variable(self) -> bool:
        return self.kind in REG_KINDS

    def add_listener(self, callback: Callable[[], None]) -> None:
        if callback not in self.listeners:
            self.listeners.append(callback)

    def remove_listener(self, callback: Callable[[], None]) -> None:
        if callback in self.listeners:
            self.listeners.remove(callback)

    def resolve_value(self) -> Bits:
        if not self.drivers:
            return self.value
        if self.is_variable or len(self.drivers) == 1:
            return next(reversed(self.drivers.values()))
        return resolve(list(self.drivers.values()))

    def drive(self, driver: object, value: Bits) -> None:
        """Update one driver and notify listeners when the resolved value changes."""
        normalized = value.resize(self.width, self.signed)
        if driver in self.drivers:
            del self.drivers[driver]
        self.drivers[driver] = normalized
        new_value = self.resolve_value()
        if new_value == self.value:
            return
        self.previous_value = self.value
        self.value = new_value
        self.notify()

    def force(self, value: Bits) -> None:
        """Set the resolved value directly (used during initialisation)."""
        normalized = value.resize(self.width, self.signed)
        if normalized == self.value:
            return
        self.previous_value = self.value
        self.value = normalized
        self.notify()

    def notify(self) -> None:
        for callback in list(self.listeners):
            if self.kernel is not None:
                self.kernel.schedule_active(callback)
            else:
                callback()

    def __repr__(self) -> str:
        return f"Signal({self.path}, {self.width}b, {self.value}, {self.kind})"
