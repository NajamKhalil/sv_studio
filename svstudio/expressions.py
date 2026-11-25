"""Expression evaluation and lvalue writes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import ast as A
from .context import ReturnSignal, Scope
from .diagnostics import DiagnosticBag
from .logic import (
    Bits,
    arithmetic,
    bitnot,
    bitwise,
    case_compare,
    compare,
    concat,
    logical_not,
    logical_op,
    reduce,
    replicate,
    select,
    shift,
    unary_arithmetic,
)
from .signals import Signal

if TYPE_CHECKING:
    from .kernel import Kernel


def slice_positions(left: int, right: int, mode: str, base_width: int) -> tuple[int, int, bool]:
    """Return (start_lsb, width, ascending) for a select expression."""
    if mode == ":":
        width = abs(left - right) + 1
        return min(left, right), width, right > left
    if mode == "+:":
        return left, max(1, right), True
    if mode == "-:":
        return left - max(1, right) + 1, max(1, right), True
    raise ValueError(f"unknown slice mode {mode!r}")


class Evaluator:
    """Evaluate AST expressions in a scope."""

    def __init__(self, scope: Scope, kernel: "Kernel | None" = None, diag: DiagnosticBag | None = None):
        self.scope = scope
        self.kernel = kernel
        self.diag = diag if diag is not None else DiagnosticBag()

    def eval(self, expr: A.Expr | None) -> Bits:
        if expr is None:
            return Bits("x")
        if isinstance(expr, A.Literal):
            if isinstance(expr.value, Bits):
                return expr.value
            if isinstance(expr.value, str):
                return concat([Bits.from_int(ord(c), 8) for c in expr.value])
            return Bits.from_int(int(expr.value), 32)
        if isinstance(expr, A.Identifier):
            if expr.name == "*":
                return Bits("1")
            value = self.scope.resolve_value(expr.name)
            if value is None:
                self.warn(f"unresolved identifier {expr.name!r} evaluated as 'x", expr.loc)
                return Bits("x")
            return value
        if isinstance(expr, A.Select):
            base = self.eval(expr.base)
            index = self.eval(expr.index).to_uint()
            if index is None:
                return Bits("x")
            return select(base, Bits.from_int(index, 32))
        if isinstance(expr, A.Slice):
            base = self.eval(expr.base)
            left = self.eval(expr.left).to_uint()
            right = self.eval(expr.right).to_uint()
            if left is None or right is None:
                return Bits("x")
            start, width, ascending = slice_positions(left, right, expr.mode, base.width)
            return select(base, Bits.from_int(start, 32), width, ascending)
        if isinstance(expr, A.Concat):
            return concat([self.eval(item) for item in expr.items])
        if isinstance(expr, A.Replicate):
            count = self.eval(expr.count).to_uint()
            if count is None:
                return Bits("x")
            return replicate(Bits.from_int(count, 32), self.eval(expr.item))
        if isinstance(expr, A.Unary):
            value = self.eval(expr.operand)
            op = expr.op
            if op == "!":
                return logical_not(value)
            if op == "~":
                return bitnot(value)
            if op in ("&", "~&"):
                result = reduce("&", value)
                return bitnot(result) if op == "~&" else result
            if op in ("|", "~|"):
                result = reduce("|", value)
                return bitnot(result) if op == "~|" else result
            if op in ("^", "^~", "~^"):
                result = reduce("^", value)
                return bitnot(result) if op in ("^~", "~^") else result
            if op in ("+", "-"):
                return unary_arithmetic(op, value, signed=False)
            return Bits("x")
        if isinstance(expr, A.Binary):
            return self.eval_binary(expr)
        if isinstance(expr, A.Ternary):
            cond = self.eval(expr.cond).to_uint()
            if cond is None:
                # Both branches are evaluated conservatively; when they agree,
                # the result is known despite the unknown condition.
                a, b = self.eval(expr.true_expr), self.eval(expr.false_expr)
                return a if a == b else Bits("x" * max(a.width, b.width))
            return self.eval(expr.true_expr) if cond else self.eval(expr.false_expr)
        if isinstance(expr, A.Call):
            return self.eval_call(expr)
        self.warn(f"unsupported expression {type(expr).__name__}", expr.loc)
        return Bits("x")

    def eval_binary(self, expr: A.Binary) -> Bits:
        op = expr.op
        if op in ("&&", "||"):
            left = self.eval(expr.left)
            left_bool = left.to_uint()
            if op == "&&" and left_bool == 0:
                return Bits("0")
            if op == "||" and left_bool:
                return Bits("1")
            return logical_op(op, left, self.eval(expr.right))
        left = self.eval(expr.left)
        right = self.eval(expr.right)
        if op in ("&", "|", "^"):
            return bitwise(op, left, right)
        if op in ("^~", "~^"):
            return bitnot(bitwise("^", left, right))
        if op in ("===", "!=="):
            return case_compare(op, left, right)
        if op in ("==", "!=", "<", "<=", ">", ">="):
            return compare(op, left, right)
        if op in ("<<", ">>", "<<<", ">>>"):
            return shift(op, left, right, signed=False)
        if op in ("+", "-", "*", "/", "%", "**"):
            return arithmetic(op, left, right)
        if op in ("|->", "|=>", "##"):
            # Property operators are handled by the assertion engine. In a
            # plain expression they vacuously succeed when the antecedent is
            # false and otherwise check the consequent immediately.
            ant = left.to_uint()
            if ant == 0:
                return Bits("1")
            return right
        self.warn(f"unsupported binary operator {op!r}", expr.loc)
        return Bits("x")

    def eval_call(self, expr: A.Call) -> Bits:
        name = expr.name
        if name.startswith("$"):
            from .system_tasks import call_system_task

            args = [self.eval(arg) for arg in expr.args]
            return call_system_task(name, args, self.scope, self.kernel, expr.loc, call_expr=expr)
        instance = self.scope.instance
        function = None
        if instance is not None:
            function = instance.functions.get(name)
        if function is None:
            self.warn(f"unknown function {name!r} evaluated as 'x", expr.loc)
            return Bits("x")
        from .statements import execute_stmt

        locals_: dict[str, Bits] = {}
        for decl, arg in zip(function.args, expr.args):
            value = self.eval(arg)
            for arg_name in decl.names:
                locals_[arg_name] = value.resize(max(1, self.eval_range(decl.range)), decl.signed)
        child = self.scope.child(locals_)
        try:
            generator = execute_stmt(function.body, child, self.kernel, self.diag)
            for _ in generator:
                pass
        except ReturnSignal as ret:
            return ret.value
        return Bits("x")

    def eval_range(self, range_: A.Range | None) -> int:
        if range_ is None:
            return 1
        left = self.eval(range_.left).to_uint()
        right = self.eval(range_.right).to_uint()
        if left is None or right is None:
            return 1
        return abs(left - right) + 1

    def warn(self, message: str, loc=None) -> None:
        self.diag.warning(message, loc)


def write_lvalue(
    target: A.Expr | None,
    value: Bits,
    scope: Scope,
    kernel: "Kernel | None",
    driver: object,
    blocking: bool = True,
) -> None:
    """Assign *value* to an lvalue expression."""
    if isinstance(target, A.Identifier):
        local = scope.find_local(target.name)
        if local is not None:
            scope.set_local(target.name, value.resize(local.width, False))
            return
        signal = scope.resolve_signal(target.name)
        if signal is None:
            raise ValueError(f"cannot assign to unresolved signal {target.name!r}")
        apply_drive(signal, value, kernel, driver, blocking)
        return
    if isinstance(target, (A.Select, A.Slice)):
        signal = resolve_base_signal(target.base, scope)
        if signal is None:
            raise ValueError("cannot assign to unresolved hierarchical signal")
        new_value = signal.value
        evaluator = Evaluator(scope, kernel)
        if isinstance(target, A.Select):
            index = evaluator.eval(target.index).to_uint()
            if index is None or index < 0 or index >= signal.width:
                return
            text = list(new_value.text)
            text[-1 - index] = value.text[-1]
            new_value = Bits("".join(text))
        else:
            left = evaluator.eval(target.left).to_uint()
            right = evaluator.eval(target.right).to_uint()
            if left is None or right is None:
                return
            start, width, _ = slice_positions(left, right, target.mode, signal.width)
            text = list(new_value.text)
            for offset in range(width):
                pos = start + offset
                if 0 <= pos < signal.width:
                    source_bit = (-1 - pos) % len(value.text) if value.width == 1 else -1 - offset
                    text[-1 - pos] = value.text[source_bit]
            new_value = Bits("".join(text))
        apply_drive(signal, new_value, kernel, driver, blocking)
        return
    if isinstance(target, A.Concat):
        # Assign right-to-left, matching Verilog's concatenation lvalue rules.
        position = 0
        for item in reversed(target.items):
            width = lvalue_width(item, scope, kernel)
            chunk = value.text[len(value.text) - position - width : len(value.text) - position]
            write_lvalue(item, Bits(chunk), scope, kernel, driver, blocking)
            position += width
        return
    raise ValueError(f"unsupported lvalue {type(target).__name__}")


def lvalue_width(target: A.Expr, scope: Scope, kernel: "Kernel | None") -> int:
    if isinstance(target, A.Identifier):
        local = scope.find_local(target.name)
        if local is not None:
            return local.width
        signal = scope.resolve_signal(target.name)
        return signal.width if signal else 1
    if isinstance(target, (A.Select, A.Slice)):
        signal = resolve_base_signal(target.base, scope)
        if signal is None:
            return 1
        evaluator = Evaluator(scope, kernel)
        if isinstance(target, A.Select):
            return 1
        left = evaluator.eval(target.left).to_uint()
        right = evaluator.eval(target.right).to_uint()
        if left is None or right is None:
            return 1
        return slice_positions(left, right, target.mode, signal.width)[1]
    return 1


def resolve_base_signal(expr: A.Expr | None, scope: Scope) -> Signal | None:
    while isinstance(expr, (A.Select, A.Slice)):
        expr = expr.base
    if isinstance(expr, A.Identifier):
        return scope.resolve_signal(expr.name)
    return None


def apply_drive(signal: Signal, value: Bits, kernel: "Kernel | None", driver: object, blocking: bool) -> None:
    # AST nodes are mutable dataclasses; use their identity as the driver key.
    key = driver if isinstance(driver, (str, int, tuple)) else id(driver)
    if blocking or kernel is None:
        signal.drive(key, value)
    else:
        kernel.schedule_nba(lambda: signal.drive(key, value))
