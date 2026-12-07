"""Runtime class handles for the supported integral-field subset."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from . import ast as A
from .logic import Bits

if TYPE_CHECKING:
    from .context import Scope


@dataclass(eq=False)
class ClassObject:
    class_name: str
    fields: dict[str, Bits] = field(default_factory=dict)
    randc_used: dict[str, set[int]] = field(default_factory=dict)


def lineage(classes: dict[str, A.ClassDef], name: str) -> list[A.ClassDef]:
    result = []
    while name:
        definition = classes[name]
        result.append(definition)
        name = definition.base
    return list(reversed(result))


def is_subclass(classes: dict[str, A.ClassDef], actual: str, expected: str) -> bool:
    return any(cls.name == expected for cls in lineage(classes, actual))


def new_object(name: str, scope: "Scope") -> ClassObject:
    """Allocate an object with independent inherited fields and defaults."""
    from .expressions import Evaluator, declared_signed, declared_width

    classes = scope.instance.design.classes
    obj = ClassObject(name)
    child = scope.child()
    child.object_self = obj
    for cls in lineage(classes, name):
        for decl in cls.fields:
            if decl.type_name or decl.type_spec or decl.array or decl.container:
                raise ValueError(f"{decl.loc}: class fields must be scalar integral types")
            ev = Evaluator(child)
            width = declared_width(decl.kind, decl.range, ev)
            signed = declared_signed(decl.kind, decl.signed)
            value = (ev.eval(decl.init) if decl.init is not None else
                     Bits(("0" if decl.kind == "bit" else "x") * width))
            if not isinstance(value, Bits):
                raise ValueError(f"{decl.loc}: class field initializer must be integral")
            value = value.resize(width, signed)
            for member in decl.names:
                obj.fields[member] = value.as_signed() if signed else value
    return obj


def resolve_method(classes: dict[str, A.ClassDef], actual: str,
                   static: str, name: str) -> A.FunctionDecl | None:
    """Dispatch virtual overrides; nonvirtual calls use the declared handle type."""
    declared = next((method for cls in reversed(lineage(classes, static))
                     for method in cls.methods if method.name == name), None)
    if declared is None:
        return None
    if not declared.virtual:
        return declared
    return next((method for cls in reversed(lineage(classes, actual))
                 for method in cls.methods if method.name == name), declared)
