"""Evaluation scopes: module instances, local variables and parameters."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .logic import Bits
from .signals import Memory, Signal
from .collections import Collection

if TYPE_CHECKING:
    from .elaboration import Instance


class ReturnSignal(Exception):
    """Internal exception used to return from a function body."""

    def __init__(self, value: Bits):
        self.value = value
        super().__init__("function return")


class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


class Scope:
    """A lexical evaluation environment.

    Local variables (block/function variables) shadow signals. Hierarchical
    names are resolved from the design root, with ``$root`` accepted as an
    explicit prefix.
    """

    def __init__(
        self,
        instance: "Instance | None" = None,
        locals_: dict[str, Bits] | None = None,
        parent: "Scope | None" = None,
        genvars: dict[str, int] | None = None,
    ):
        self.instance = instance
        self.locals: dict[str, Bits] = dict(locals_ or {})
        self.parent = parent
        self.genvars: dict[str, int] = dict(genvars or {})
        self.collections: dict[str, Collection] = {}
        self.string_names: set[str] = set()

    def child(self, locals_: dict[str, Bits] | None = None) -> "Scope":
        return Scope(instance=self.instance, locals_=locals_, parent=self, genvars=self.genvars)

    # ------------------------------------------------------------------ #
    def find_local(self, name: str) -> Bits | None:
        scope: Scope | None = self
        while scope is not None:
            if name in scope.locals:
                return scope.locals[name]
            scope = scope.parent
        return None

    def set_local(self, name: str, value: Bits) -> None:
        scope: Scope | None = self
        while scope is not None:
            if name in scope.locals:
                scope.locals[name] = value
                return
            scope = scope.parent
        self.locals[name] = value

    def find_genvar(self, name: str) -> int | None:
        scope: Scope | None = self
        while scope is not None:
            if name in scope.genvars:
                return scope.genvars[name]
            scope = scope.parent
        return None

    def resolve_signal(self, name: str) -> Signal | None:
        if self.find_local(name) is not None:
            return None
        if self.instance is None:
            return None
        if "." in name or name.startswith("$root"):
            return self._resolve_hierarchical(name)
        signal = self.instance.signals.get(name)
        if signal is not None:
            return signal
        return None

    def resolve_memory(self, name: str) -> Memory | None:
        if self.instance is None or "." in name or name.startswith("$root"):
            return None
        return self.instance.memories.get(name)

    def resolve_collection(self, name: str) -> Collection | None:
        scope = self
        while scope is not None:
            if name in scope.collections:
                return scope.collections[name]
            if name in scope.locals:
                return None
            scope = scope.parent
        if self.instance is None:
            return None
        return self.instance.collections.get(name)

    def is_string(self, name: str) -> bool:
        scope = self
        while scope is not None:
            if name in scope.locals:
                return name in scope.string_names
            scope = scope.parent
        return self.instance is not None and name in self.instance.strings

    def _resolve_hierarchical(self, name: str) -> Signal | None:
        if self.instance is None or self.instance.design is None:
            return None
        text = name.replace("$root.", "").replace("$root", "")
        parts = [p for p in text.split(".") if p]
        if not parts:
            return None
        design = self.instance.design
        inst = design.top
        if parts[0] in (self.instance.name, "$root"):
            parts = parts[1:]
        elif parts[0] in design.top.children:
            inst = design.top.children[parts[0]]
            parts = parts[1:]
        while parts:
            candidate = ".".join(parts)
            signal = inst.signals.get(candidate)
            if signal is not None:
                return signal
            child = inst.children.get(parts[0])
            if child is None:
                return None
            inst = child
            parts = parts[1:]
        return None

    def resolve_instance(self, name: str) -> "Instance | None":
        if self.instance is None or self.instance.design is None:
            return None
        text = name.replace("$root.", "").replace("$root", "")
        parts = [p for p in text.split(".") if p]
        inst = self.instance.design.top
        for part in parts:
            inst = inst.children.get(part)
            if inst is None:
                return None
        return inst

    def resolve_value(self, name: str) -> Bits | None:
        local = self.find_local(name)
        if local is not None:
            return local
        genvar = self.find_genvar(name)
        if genvar is not None:
            return Bits.from_int(genvar, 32)
        signal = self.resolve_signal(name)
        if signal is not None:
            return signal.value
        if self.instance is not None:
            if name in self.instance.strings:
                return self.instance.strings[name]
            if name in self.instance.enum_values:
                return self.instance.enum_values[name]
            return self.instance.params.get(name)
        return None

    def format_scope(self) -> str:
        return self.instance.path if self.instance else "$root"
