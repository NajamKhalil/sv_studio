"""Immediate and simple concurrent SystemVerilog assertions."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import ast as A
from .diagnostics import DiagnosticBag
from .expressions import Evaluator
from .logic import Bits

if TYPE_CHECKING:
    from .kernel import Kernel


def record(kernel: "Kernel | None", kind: str, passed: bool, loc=None) -> None:
    if kernel is None:
        return
    stats = kernel.assertion_stats.setdefault(kind, {"pass": 0, "fail": 0})
    stats["pass" if passed else "fail"] += 1
    if not passed:
        detail = f"{kind} failed"
        if loc is not None:
            detail = f"{loc}: {detail}"
        kernel.assertion_failures.append(detail)
        kernel.stdout.write(f"Assertion failure: {detail}\n")


def check_assertion(
    stmt: A.AssertionStmt,
    scope,
    kernel: "Kernel | None",
    diag: DiagnosticBag | None = None,
) -> bool:
    """Evaluate an immediate assertion and return whether it passed."""
    evaluator = Evaluator(scope, kernel, diag)
    result = evaluator.eval(stmt.expr).to_uint()
    passed = result is not None and result != 0
    record(kernel, stmt.kind, passed, stmt.loc)
    return passed


class SampledEvaluator(Evaluator):
    """Single-clock sample history for the supported sampled-value functions."""

    def __init__(self, scope, kernel, history: dict[int, Bits]):
        super().__init__(scope, kernel)
        self.history = history
        self.current: dict[int, Bits] = {}

    def sample(self, expr: A.Expr) -> None:
        for node in A.walk_expr(expr):
            if not isinstance(node, A.Call) or node.name not in (
                    "$past", "$rose", "$fell", "$stable", "$changed", "$sampled"):
                continue
            if len(node.args) != 1:
                raise ValueError(f"{node.loc}: {node.name} supports exactly one sampled argument")
            if any(isinstance(child, A.Call) for child in A.walk_expr(node.args[0])):
                raise ValueError(f"{node.loc}: sampled function arguments cannot contain calls")
            value = self.eval(node.args[0])
            if not isinstance(value, Bits):
                raise ValueError(f"{node.loc}: sampled argument must be integral")
            self.current[id(node)] = value

    def eval_call(self, expr: A.Call) -> Bits:
        if expr.name not in ("$past", "$rose", "$fell", "$stable", "$changed", "$sampled"):
            return super().eval_call(expr)
        value = self.current[id(expr)]
        previous = self.history.get(id(expr))
        if expr.name == "$sampled":
            return value
        if expr.name == "$past":
            return previous if previous is not None else Bits("x" * value.width)
        if previous is None:
            if expr.name in ("$rose", "$fell"):
                previous = Bits("x" * value.width)
            else:
                return Bits("x")
        if expr.name == "$rose":
            return Bits("1" if previous.text[-1] in "0xz" and value.text[-1] == "1" else "0")
        if expr.name == "$fell":
            return Bits("1" if previous.text[-1] in "1xz" and value.text[-1] == "0" else "0")
        equal = previous.resize(value.width).text == value.text
        return Bits("1" if (equal if expr.name == "$stable" else not equal) else "0")


def check_property(stmt: A.AssertionStmt, scope, kernel: "Kernel") -> bool | None:
    """Evaluate a sampled concurrent property on a clock tick.

    Supports ``expr``, ``antecedent |-> consequent``,
    ``antecedent |=> consequent``, ``antecedent ##N consequent`` and simple
    delayed sequences. More complex SVA is parsed but treated conservatively.
    """
    expr = stmt.expr
    state = kernel.property_state.setdefault(
        (id(stmt), id(scope.instance)), {"pending": 0, "expr": None, "samples": {}})
    if stmt.disable_iff is not None:
        disabled = Evaluator(scope, kernel).eval(stmt.disable_iff).to_uint()
        if disabled is None:
            raise ValueError(f"{stmt.disable_iff.loc}: unknown disable iff condition is unsupported")
        if disabled:
            state["pending"] = 0
            state["expr"] = None
            state["samples"].clear()
            return None
    evaluator = SampledEvaluator(scope, kernel, state["samples"])
    evaluator.sample(expr)

    def follow() -> bool:
        """Advance a previously armed consequent by one sample."""
        if state["pending"] > 0:
            state["pending"] -= 1
            return True
        if state["expr"] is not None:
            result = bool(evaluator.eval(state["expr"]).to_uint())
            state["expr"] = None
            return result
        return True

    if isinstance(expr, A.Binary) and expr.op in ("|->", "|=>"):
        antecedent = evaluator.eval(expr.left).to_uint() or 0
        if antecedent:
            state["pending"] = 0 if expr.op == "|->" else 1
            state["expr"] = expr.right
        result = follow()
    elif isinstance(expr, A.Binary) and expr.op == "##":
        if isinstance(expr.right, A.Binary) and expr.right.op == "##":
            # `a ##N b`: `expr.left` is the sampled antecedent and the inner
            # binary holds the delay and consequent.
            antecedent = evaluator.eval(expr.left).to_uint() or 0
            if antecedent:
                delay = evaluator.eval(expr.right.left).to_uint() or 1
                state["pending"] = max(0, delay - 1)
                state["expr"] = expr.right.right
                result = True
            else:
                result = follow()
        else:
            # Standalone `##N b` sequence or a previously armed consequent.
            if state["pending"] == 0 and state["expr"] is None:
                delay = evaluator.eval(expr.left).to_uint() or 1
                state["pending"] = max(0, delay - 1)
                state["expr"] = expr.right
                result = True
            else:
                result = follow()
    else:
        value = evaluator.eval(expr).to_uint()
        result = value is not None and value != 0

    record(kernel, stmt.kind, result, stmt.loc)
    state["samples"].update(evaluator.current)
    return result
