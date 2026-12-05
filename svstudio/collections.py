"""One-dimensional variable-size unpacked storage (IEEE 1800 array subset)."""

from __future__ import annotations

from dataclasses import dataclass

from .logic import Bits
from .signals import Signal


@dataclass
class ArrayValue:
    """Assignment snapshot; never aliases another array's mutable storage."""

    values: list[Bits]
    entries: dict[int | str, Bits] | None = None
    index_kind: str = ""


@dataclass
class ArrayAllocation:
    size: int
    initial: ArrayValue | None = None


class Collection:
    def __init__(self, kind: str, width: int, signed: bool = False,
                 two_state: bool = False, index_kind: str = "", bound: int | None = None):
        self.kind = kind
        self.width = width
        self.signed = signed
        self.two_state = two_state
        self.index_kind = index_kind
        self.bound = bound
        self.values: list[Bits] = []
        self.entries: dict[int | str, Bits] = {}
        self.event = Signal(f"$array_change_{id(self)}", kind="bit", initial=Bits("0"))

    def changed(self, before: ArrayValue) -> None:
        if before != self.snapshot():
            self.event.drive("array", Bits("0" if self.event.value.text == "1" else "1"))

    @property
    def size(self) -> int:
        return len(self.entries) if self.kind == "associative" else len(self.values)

    def normalize(self, value: Bits) -> Bits:
        if not isinstance(value, Bits):
            raise ValueError("nested/container-valued array elements are not supported")
        result = value.resize(self.width, self.signed)
        if self.two_state:
            result = Bits(result.text.replace("x", "0").replace("z", "0"))
        return result.as_signed() if self.signed else result

    def default(self) -> Bits:
        return self.normalize(Bits(("0" if self.two_state else "x") * self.width))

    def snapshot(self) -> ArrayValue:
        return ArrayValue(list(self.values),
                          dict(self.entries) if self.kind == "associative" else None,
                          self.index_kind)

    def assign(self, value: ArrayValue | ArrayAllocation) -> None:
        before = self.snapshot()
        if isinstance(value, ArrayAllocation):
            if self.kind != "dynamic":
                raise ValueError("new[size] requires a dynamic array destination")
            initial = value.initial
            if initial is not None and initial.entries is not None:
                raise ValueError("new[size] initializer must be a sequential array")
            old = initial.values if initial else []
            self.values = [self.normalize(old[i]) if i < len(old) else self.default()
                           for i in range(value.size)]
            self.changed(before)
            return
        if not isinstance(value, ArrayValue):
            raise ValueError("whole-array assignment requires an array or assignment pattern")
        if self.kind == "associative":
            if value.entries is None or value.index_kind != self.index_kind:
                raise ValueError("associative array assignment requires matching key types")
            self.entries = {key: self.normalize(item) for key, item in value.entries.items()}
        else:
            if value.entries is not None:
                raise ValueError("cannot assign an associative array to a dynamic array or queue")
            self.values = [self.normalize(item) for item in value.values]
            self.trim()
        self.changed(before)

    def trim(self) -> None:
        if self.kind == "queue" and self.bound is not None:
            del self.values[self.bound + 1:]

    def read(self, key: int | str | None) -> Bits:
        if key is None:
            return self.default()
        if self.kind == "associative":
            return self.entries.get(key, self.default())
        if isinstance(key, int) and 0 <= key < len(self.values):
            return self.values[key]
        return self.default()

    def write(self, key: int | str | None, value: Bits) -> None:
        if key is None:
            return
        before = self.snapshot()
        if self.kind == "associative":
            self.entries[key] = self.normalize(value)
        elif isinstance(key, int) and 0 <= key < len(self.values):
            self.values[key] = self.normalize(value)
        elif self.kind == "queue" and key == len(self.values):
            self.values.append(self.normalize(value))
            self.trim()
        self.changed(before)

    def keys(self) -> list[int | str]:
        return sorted(self.entries) if self.kind == "associative" else list(range(self.size))
