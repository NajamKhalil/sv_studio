"""Expression evaluation and lvalue writes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import ast as A
from .context import ReturnSignal, Scope
from .diagnostics import DiagnosticBag
from .logic import (
    Bits,
    SignedBits,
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


BUILTIN_WIDTHS = {
    "byte": 8,
    "shortint": 16,
    "int": 32,
    "integer": 32,
    "longint": 64,
    "time": 64,
    "realtime": 64,
    "real": 64,
    "shortreal": 32,
}
SIGNED_BUILTINS = frozenset(("byte", "shortint", "int", "integer", "longint"))


def declared_width(kind: str, range_: A.Range | None, evaluator: "Evaluator") -> int:
    if range_ is not None:
        return max(1, evaluator.eval_range(range_))
    return BUILTIN_WIDTHS.get(kind, 1)


def declared_signed(kind: str, signed: bool) -> bool:
    return signed or kind in SIGNED_BUILTINS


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
                mem = self.scope.resolve_memory(expr.name)
                if mem is not None:
                    return Bits("x" * mem.width)
                self.warn(f"unresolved identifier {expr.name!r} evaluated as 'x", expr.loc)
                return Bits("x")
            return value
        if isinstance(expr, A.Select):
            if isinstance(expr.base, A.Identifier):
                mem = self.scope.resolve_memory(expr.base.name)
                if mem is not None:
                    index = self.eval(expr.index).to_uint()
                    if index is None:
                        return Bits("x" * mem.width)
                    return mem.read(index)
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
                width = max(a.width, b.width)
                return Bits("".join(x if x == y else "x" for x, y in
                                    zip(a.resize(width).text, b.resize(width).text)))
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
            return shift(op, left, right, signed=isinstance(left, SignedBits))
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
        if instance is None:
            self.warn(f"unknown function {name!r} evaluated as 'x", expr.loc)
            return Bits("x")
        from .statements import execute_stmt

        function = instance.functions.get(name)
        if function is not None:
            return_width = declared_width(function.return_kind, function.return_range, self)
            return_signed = declared_signed(function.return_kind, function.signed)
            locals_: dict[str, Bits] = {function.name: Bits("x" * return_width)}
            outputs: list[tuple[A.Expr, str]] = []
            for decl, arg in zip(function.args, expr.args):
                width = declared_width(decl.kind, decl.range, self)
                signed = declared_signed(decl.kind, decl.signed)
                value = self.eval(arg) if decl.direction == "input" else Bits("x" * width)
                for arg_name in decl.names:
                    locals_[arg_name] = value.resize(width, signed)
                    if decl.direction in ("output", "inout"):
                        outputs.append((arg, arg_name))
            child = self.scope.child(locals_)
            try:
                for _ in execute_stmt(function.body, child, self.kernel, self.diag):
                    pass
            except ReturnSignal as ret:
                result = ret.value
            else:
                result = child.locals.get(function.name, Bits("x"))
            for arg, arg_name in outputs:
                write_lvalue(arg, child.locals[arg_name], self.scope, self.kernel,
                             driver=expr, blocking=True)
            return result.resize(return_width, return_signed)

        task = instance.tasks.get(name)
        if task is not None:
            locals_ = {}
            outputs = []
            for decl, arg in zip(task.args, expr.args):
                width = declared_width(decl.kind, decl.range, self)
                signed = declared_signed(decl.kind, decl.signed)
                value = self.eval(arg) if decl.direction == "input" else Bits("x" * width)
                for arg_name in decl.names:
                    locals_[arg_name] = value.resize(width, signed)
                    if decl.direction in ("output", "inout"):
                        outputs.append((arg, arg_name))
            child = self.scope.child(locals_)
            try:
                for _ in execute_stmt(task.body, child, self.kernel, self.diag):
                    pass
            except ReturnSignal:
                pass
            for arg, arg_name in outputs:
                write_lvalue(arg, child.locals[arg_name], self.scope, self.kernel,
                             driver=expr, blocking=True)
            return Bits("0")

        self.warn(f"unknown function {name!r} evaluated as 'x", expr.loc)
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
    if isinstance(target, A.Select) and isinstance(target.base, A.Identifier):
        memory = scope.resolve_memory(target.base.name)
        if memory is not None:
            evaluator = Evaluator(scope, kernel)
            index = evaluator.eval(target.index).to_uint()
            if index is None:
                return
            memory.write(index, value)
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
