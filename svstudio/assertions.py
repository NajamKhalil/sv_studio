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


def check_property(stmt: A.AssertionStmt, scope, kernel: "Kernel") -> bool:
    """Evaluate a sampled concurrent property on a clock tick.

    Supports ``expr``, ``antecedent |-> consequent``,
    ``antecedent |=> consequent`` and simple ``##N`` sequences. More complex
    SVA is parsed but treated conservatively as an immediate check.
    """
    evaluator = Evaluator(scope, kernel)
    expr = stmt.expr
    state = kernel.property_state.setdefault(id(stmt), {"pending": 0, "expr": None})
    result = True

    if isinstance(expr, A.Binary) and expr.op in ("|->", "|=>"):
        antecedent = evaluator.eval(expr.left).to_uint() or 0
        if antecedent:
            state["pending"] = 0 if expr.op == "|->" else 1
            state["expr"] = expr.right
        if state["pending"] > 0:
            state["pending"] -= 1
            result = True
        elif state["expr"] is not None:
            result = bool(evaluator.eval(state["expr"]).to_uint())
            state["expr"] = None
        else:
            # Vacuous pass when the antecedent never matched.
            result = True
    elif isinstance(expr, A.Binary) and expr.op == "##":
        delay = evaluator.eval(expr.left).to_uint()
        if state["pending"] == 0 and state["expr"] is None:
            state["pending"] = max(0, (delay or 1) - 1)
            state["expr"] = expr.right
        elif state["pending"] > 0:
            state["pending"] -= 1
            result = True
        else:
            result = bool(evaluator.eval(state["expr"]).to_uint())
            state["expr"] = None
    else:
        value = evaluator.eval(expr).to_uint()
        result = value is not None and value != 0

    record(kernel, stmt.kind, result, stmt.loc)
    return result
