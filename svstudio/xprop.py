"""Side-effect-free conditional X propagation for a checked statement subset."""

from __future__ import annotations

from dataclasses import fields

from . import ast as A
from .expressions import Evaluator
from .logic import Bits


def truth(value: Bits) -> int | None:
    """SV integral truth: a known one makes even a partially unknown vector true."""
    if "1" in value.text:
        return 1
    return None if value.has_x or value.has_z else 0


def _error(node, reason):
    raise ValueError(f"{node.loc}: xprop: {reason}")


def _expression(node, scope):
    if isinstance(node, A.Literal):
        if not isinstance(node.value, Bits):
            _error(node, "only integral expressions are supported")
        return
    if isinstance(node, A.Identifier):
        # Reject aggregate/object/member reads, which could bypass the shadow
        # signal map or have non-integral semantics.
        value = scope.resolve_value(node.name)
        if not isinstance(value, Bits) or scope.is_string(node.name):
            _error(node, "expression must resolve to an integral signal/local/parameter")
        return
    if not isinstance(node, (A.Unary, A.Binary, A.Ternary, A.Select, A.Slice,
                             A.Concat, A.Replicate)):
        _error(node, "calls and non-integral expressions in ambiguous branches are unsupported")
    for field in fields(node):
        value = getattr(node, field.name)
        if isinstance(value, A.Expr):
            _expression(value, scope)
        elif isinstance(value, list):
            for item in value:
                _expression(item, scope)


def _target(node, scope):
    if not isinstance(node, A.Identifier) or scope.find_local(node.name) is not None:
        _error(node, "assignment requires a whole module variable")
    signal = scope.resolve_signal(node.name)
    if signal is None or not signal.is_variable:
        _error(node, "assignment requires a whole module variable")
    if signal.kind in ("real", "realtime", "shortreal"):
        _error(node, "real-valued targets are unsupported")
    if signal.forced is not None:
        _error(node, "forced targets are unsupported")
    return signal


def _validate(stmt, scope, targets):
    if stmt is None:
        return
    if isinstance(stmt, A.Block):
        for child in stmt.statements:
            _validate(child, scope, targets)
    elif isinstance(stmt, A.Assign):
        if not stmt.blocking or stmt.delay is not None:
            _error(stmt, "ambiguous branches require undelayed blocking assignments")
        signal = _target(stmt.target, scope)
        targets.setdefault(signal, None)
        _expression(stmt.value, scope)
    elif isinstance(stmt, A.IfStmt):
        _expression(stmt.cond, scope)
        _validate(stmt.then_body, scope, targets)
        _validate(stmt.else_body, scope, targets)
    else:
        _error(stmt, "ambiguous branches support only blocks, if and blocking assignments")


class _Evaluator(Evaluator):
    def __init__(self, scope, state, kernel, diag):
        super().__init__(scope, kernel, diag)
        self.state = state

    def eval(self, expr):
        if isinstance(expr, A.Identifier) and self.scope.find_local(expr.name) is None:
            signal = self.scope.resolve_signal(expr.name)
            if signal in self.state:
                return self.state[signal]
        if isinstance(expr, A.Ternary):
            cond = truth(self.eval(expr.cond))
            if cond is not None:
                return self.eval(expr.true_expr if cond else expr.false_expr)
        return super().eval(expr)


def _merge(left, right):
    return Bits("".join(a if a == b else "x" for a, b in zip(left.text, right.text)))


def _run(stmt, scope, state, kernel, diag):
    if stmt is None:
        return
    kernel.statement_steps += 1
    if kernel.statement_steps > kernel.max_statement_steps:
        raise RuntimeError("xprop statement limit exceeded")
    ev = _Evaluator(scope, state, kernel, diag)
    if isinstance(stmt, A.Block):
        for child in stmt.statements:
            _run(child, scope, state, kernel, diag)
    elif isinstance(stmt, A.Assign):
        signal = _target(stmt.target, scope)
        state[signal] = signal.normalize(ev.eval(stmt.value))
    elif isinstance(stmt, A.IfStmt):
        cond = truth(ev.eval(stmt.cond))
        if cond is not None:
            _run(stmt.then_body if cond else stmt.else_body, scope, state, kernel, diag)
        else:
            left, right = dict(state), dict(state)
            _run(stmt.then_body, scope, left, kernel, diag)
            _run(stmt.else_body, scope, right, kernel, diag)
            for signal in state:
                state[signal] = signal.normalize(_merge(left[signal], right[signal]))


def execute_ambiguous(stmt, scope, kernel, diag):
    """Validate both branches, evaluate shadow values, then commit once.

    No speculative writes touch real signals, listeners, coverage or I/O.
    An omitted branch retains the entry value, including for nested ifs.
    """
    if kernel.coverage is not None or kernel.debugger is not None:
        _error(stmt, "coverage/debugger instrumentation with ambiguous branches is unsupported")
    targets = {}
    _validate(stmt.then_body, scope, targets)
    _validate(stmt.else_body, scope, targets)
    initial = {signal: signal.value for signal in targets}
    if kernel.xprop == "xmerge":
        merged = {signal: Bits("x" * signal.width) for signal in targets}
    else:
        left, right = dict(initial), dict(initial)
        _run(stmt.then_body, scope, left, kernel, diag)
        _run(stmt.else_body, scope, right, kernel, diag)
        merged = {signal: _merge(left[signal], right[signal]) for signal in targets}
    for signal, value in merged.items():
        signal.drive(("xprop", id(stmt)), value)
