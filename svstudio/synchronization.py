"""Runtime storage for the supported event, mailbox and semaphore subset."""

from __future__ import annotations

from collections import deque
from typing import Callable

from .kernel import Wait
from .logic import Bits
from .signals import Signal


class NamedEvent:
    def __init__(self, path: str):
        self.signal = Signal(path, kind="bit", initial=Bits("0"), path=path)

    def trigger(self) -> None:
        self.signal.drive(self, Bits("1" if self.signal.value.text == "0" else "0"))


class Resource:
    def __init__(self, kind: str, count: int):
        if count < 0:
            raise ValueError(f"{kind} count must be nonnegative")
        self.kind = kind
        self.count = count
        self.items: deque[Bits] = deque()
        self.listeners: list[Callable[[], None]] = []

    def changed(self) -> None:
        for callback in list(self.listeners):
            callback()

    def ready(self, method: str, amount: int = 1) -> bool:
        if self.kind == "semaphore":
            return self.count >= amount
        if method in ("get", "peek"):
            return bool(self.items)
        return self.count == 0 or len(self.items) < self.count


class ResourceWait(Wait):
    def __init__(self, resource: Resource, method: str, amount: int):
        self.resource = resource
        self.method = method
        self.amount = amount
        self.callback = None

    def install(self, kernel, process):
        def callback():
            if self.resource.ready(self.method, self.amount):
                self.resource.listeners.remove(callback)
                kernel.schedule_active(process.trigger)
        self.callback = callback
        self.resource.listeners.append(callback)
        callback()

    def uninstall(self, kernel, process):
        if self.callback in self.resource.listeners:
            self.resource.listeners.remove(self.callback)
