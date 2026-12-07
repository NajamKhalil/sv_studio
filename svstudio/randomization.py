"""Bounded, exhaustive constraint solving for small integral class fields."""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

from . import ast as A
from .expressions import Evaluator
from .logic import Bits, SignedBits
from .objects import ClassObject, lineage

if TYPE_CHECKING:
    from .context import Scope
    from .kernel import Kernel


MAX_DOMAIN = 4096
MAX_SEARCH = 100_000
_BINARY = frozenset((
    "==", "!=", "===", "!==", "<", "<=", ">", ">=", "&&", "||",
    "+", "-", "*", "%", "&", "|", "^", "<<", ">>",
))
_UNARY = frozenset(("!", "~", "+", "-"))


def constraint_references(expr: A.Expr, fields: set[str]) -> set[str]:
    """Validate supported pure constraint expressions and return field names."""
    if isinstance(expr, A.Literal) and isinstance(expr.value, Bits):
        return set()
    if isinstance(expr, A.Identifier):
        name = expr.name.removeprefix("this.")
        if name not in fields:
            raise ValueError(f"{expr.loc}: unknown constraint field {expr.name!r}")
        return {name}
    if isinstance(expr, A.Unary) and expr.op in _UNARY and expr.operand:
        return constraint_references(expr.operand, fields)
    if isinstance(expr, A.Binary) and expr.op in _BINARY and expr.left and expr.right:
        return (constraint_references(expr.left, fields) |
                constraint_references(expr.right, fields))
    raise ValueError(f"{expr.loc}: unsupported constraint expression {type(expr).__name__}")


def _equality_anchor(expr: A.Expr, name: str) -> int | None:
    if not isinstance(expr, A.Binary) or expr.op not in ("==", "==="):
        return None
    for identifier, literal in ((expr.left, expr.right), (expr.right, expr.left)):
        if (isinstance(identifier, A.Identifier) and
                identifier.name.removeprefix("this.") == name and
                isinstance(literal, A.Literal) and isinstance(literal.value, Bits)):
            return literal.value.to_uint()
    return None


def randomize_object(obj: ClassObject, scope: "Scope", kernel: "Kernel | None") -> bool:
    """Search finite domains; return False only after proving unsatisfiability."""
    classes = scope.instance.design.classes
    definitions = lineage(classes, obj.class_name)
    fields = [(name, decl.random_mode) for cls in definitions for decl in cls.fields
              if decl.random_mode for name in decl.names]
    constraints = [expr for cls in definitions for constraint in cls.constraints
                   for expr in constraint.expressions]
    references = [(expr, constraint_references(expr, set(obj.fields))) for expr in constraints]
    if any(mode == "randc" for _, mode in fields) and constraints:
        raise ValueError("randc with constraints is not implemented")
    rng = kernel.rng if kernel is not None else random.Random(1)
    domains: list[tuple[str, list[int]]] = []
    for name, mode in fields:
        width = obj.fields[name].width
        if width > 32:
            raise ValueError(f"random field {name!r} exceeds the 32-bit solver limit")
        anchors = [candidate for expr in constraints
                   if (candidate := _equality_anchor(expr, name)) is not None]
        if width > 12 and not anchors:
            raise ValueError(f"random field {name!r} exceeds the 12-bit search domain; "
                             "an equality constant is required")
        domain = (list({anchor % (1 << width) for anchor in anchors})
                  if anchors else list(range(1 << width)))
        if len(domain) > MAX_DOMAIN:
            raise ValueError(f"random field {name!r} exceeds the solver domain limit")
        if mode == "randc":
            if width > 8:
                raise ValueError("randc supports fields up to 8 bits")
            used = obj.randc_used.setdefault(name, set())
            if len(used) == len(domain):
                used.clear()
            domain = [candidate for candidate in domain if candidate not in used]
        rng.shuffle(domain)
        domains.append((name, domain))
    domains.sort(key=lambda item: len(item[1]))
    previous = {name: obj.fields[name] for name, _ in fields}
    child = scope.child()
    child.object_self = obj
    evaluator = Evaluator(child, kernel)
    assigned: set[str] = set()
    visits = 0
    success = False

    def consistent() -> bool:
        for expr, required in references:
            if not required.issubset(assigned | (set(obj.fields) - set(previous))):
                continue
            value = evaluator.eval(expr)
            if not isinstance(value, Bits):
                raise ValueError(f"{expr.loc}: constraint must be integral")
            if value.to_uint() in (None, 0):
                return False
        return True

    def search(index: int) -> bool:
        nonlocal visits
        if index == len(domains):
            return consistent()
        name, candidates = domains[index]
        old = obj.fields[name]
        for candidate in candidates:
            visits += 1
            if visits > MAX_SEARCH:
                raise ValueError("constraint solver search limit exceeded; result is not proven")
            value = Bits.from_int(candidate, old.width)
            obj.fields[name] = value.as_signed() if isinstance(old, SignedBits) else value
            assigned.add(name)
            if consistent() and search(index + 1):
                return True
            assigned.remove(name)
        obj.fields[name] = old
        return False

    try:
        success = consistent() and search(0)
        if success:
            for name, mode in fields:
                if mode == "randc":
                    obj.randc_used[name].add(obj.fields[name].to_uint())
        return success
    finally:
        if not success:
            obj.fields.update(previous)
