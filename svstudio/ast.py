"""Abstract syntax tree node definitions.

The AST intentionally covers a pragmatic subset of IEEE 1800: enough of the
language to elaborate and simulate real RTL and testbenches, while leaving
room for incremental extension. Every field has a default so that ``loc``
can be inherited from :class:`Node` without dataclass ordering issues.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator

from .diagnostics import SourceLocation
from .logic import Bits


@dataclass
class Node:
    loc: SourceLocation | None = None


# ---------------------------------------------------------------------- #
# Expressions
# ---------------------------------------------------------------------- #
@dataclass
class Expr(Node):
    pass


@dataclass
class Literal(Expr):
    value: Bits | str | float = Bits("0")
    raw: str = ""
    base: str = ""


@dataclass
class Identifier(Expr):
    name: str = ""
    default_nettype: str = "wire"


@dataclass
class Select(Expr):
    base: Expr | None = None
    index: Expr | None = None


@dataclass
class Slice(Expr):
    base: Expr | None = None
    left: Expr | None = None
    right: Expr | None = None
    mode: str = ":"


@dataclass
class Concat(Expr):
    items: list[Expr] = field(default_factory=list)


@dataclass
class Replicate(Expr):
    count: Expr | None = None
    item: Expr | None = None


@dataclass
class Unary(Expr):
    op: str = ""
    operand: Expr | None = None


@dataclass
class Binary(Expr):
    op: str = ""
    left: Expr | None = None
    right: Expr | None = None


@dataclass
class Ternary(Expr):
    cond: Expr | None = None
    true_expr: Expr | None = None
    false_expr: Expr | None = None


@dataclass
class Call(Expr):
    name: str = ""
    args: list[Expr] = field(default_factory=list)


@dataclass
class NewArray(Expr):
    size: Expr | None = None
    initial: Expr | None = None


@dataclass
class NewObject(Expr):
    args: list[Expr] = field(default_factory=list)


@dataclass
class NullObject(Expr):
    pass


@dataclass
class ArrayLiteral(Expr):
    items: list[Expr] = field(default_factory=list)


@dataclass
class Range(Node):
    left: Expr | None = None
    right: Expr | None = None
    mode: str = ":"


# ---------------------------------------------------------------------- #
# Statements
# ---------------------------------------------------------------------- #
@dataclass
class Stmt(Node):
    pass


@dataclass
class Block(Stmt):
    statements: list[Stmt] = field(default_factory=list)
    name: str = ""


@dataclass
class ForkStmt(Stmt):
    branches: list[Stmt] = field(default_factory=list)
    mode: str = "join"  # join | join_any | join_none
    name: str = ""


@dataclass
class DeclStmt(Stmt):
    declarations: list["Decl"] = field(default_factory=list)


@dataclass
class ForeachStmt(Stmt):
    array: str = ""
    index: str = ""
    body: Stmt | None = None


@dataclass
class Assign(Stmt):
    target: Expr | None = None
    value: Expr | None = None
    blocking: bool = True
    delay: Expr | None = None


@dataclass
class ForceStmt(Stmt):
    target: Expr | None = None
    value: Expr | None = None


@dataclass
class ReleaseStmt(Stmt):
    target: Expr | None = None


@dataclass
class IfStmt(Stmt):
    cond: Expr | None = None
    then_body: Stmt | None = None
    else_body: Stmt | None = None


@dataclass
class CaseItem(Node):
    exprs: list[Expr] = field(default_factory=list)
    body: Stmt | None = None


@dataclass
class CaseStmt(Stmt):
    cond: Expr | None = None
    items: list[CaseItem] = field(default_factory=list)
    default: Stmt | None = None
    kind: str = "case"


@dataclass
class ForStmt(Stmt):
    init: Stmt | None = None
    cond: Expr | None = None
    step: Stmt | None = None
    body: Stmt | None = None


@dataclass
class WhileStmt(Stmt):
    cond: Expr | None = None
    body: Stmt | None = None


@dataclass
class RepeatStmt(Stmt):
    count: Expr | None = None
    body: Stmt | None = None


@dataclass
class ForeverStmt(Stmt):
    body: Stmt | None = None


@dataclass
class DelayStmt(Stmt):
    amount: Expr | None = None
    body: Stmt | None = None


@dataclass
class EventControl(Stmt):
    events: list[tuple[str, Expr]] = field(default_factory=list)
    body: Stmt | None = None


@dataclass
class WaitStmt(Stmt):
    cond: Expr | None = None
    body: Stmt | None = None


@dataclass
class ExprStmt(Stmt):
    expr: Expr | None = None


@dataclass
class ReturnStmt(Stmt):
    value: Expr | None = None


@dataclass
class BreakStmt(Stmt):
    pass


@dataclass
class ContinueStmt(Stmt):
    pass


@dataclass
class TriggerEvent(Stmt):
    name: str = ""


@dataclass
class AssertionStmt(Stmt):
    pass_action: Stmt | None = None
    kind: str = "assert"
    expr: Expr | None = None
    action: Stmt | None = None
    clock: tuple[str, Expr] | None = None
    disable_iff: Expr | None = None
    is_property: bool = False


@dataclass
class LabelStmt(Stmt):
    name: str = ""
    body: Stmt | None = None


# ---------------------------------------------------------------------- #
# Module items and declarations
# ---------------------------------------------------------------------- #
@dataclass
class ModuleItem(Node):
    pass


@dataclass
class Port(Node):
    direction: str = ""
    name: str = ""
    kind: str = ""
    range: Range | None = None
    signed: bool = False
    default: Expr | None = None
    default_nettype: str = "wire"


@dataclass
class Decl(ModuleItem):
    kind: str = "wire"
    names: list[str] = field(default_factory=list)
    range: Range | None = None
    signed: bool = False
    init: Expr | None = None
    array: Range | None = None
    direction: str = "input"
    container: str = ""
    index_kind: str = ""
    bound: Expr | None = None
    type_name: str = ""
    type_spec: "TypeSpec | None" = None
    random_mode: str = ""


@dataclass
class ParamDecl(ModuleItem):
    name: str = ""
    expr: Expr | None = None
    range: Range | None = None
    signed: bool = False
    kind: str = "parameter"


@dataclass
class EnumMember(Node):
    name: str = ""
    value: Expr | None = None


@dataclass
class TypeSpec(Node):
    kind: str = ""  # enum | struct | union | alias
    name: str = ""  # referenced typedef name for alias
    range: Range | None = None
    signed: bool = False
    packed: bool = False
    base_kind: str = "int"
    base_range: Range | None = None
    base_signed: bool = False
    members: list["Decl"] = field(default_factory=list)
    enum_members: list[EnumMember] = field(default_factory=list)


@dataclass
class Typedef(ModuleItem):
    type_spec: TypeSpec | None = None
    name: str = ""


@dataclass
class ContinuousAssign(ModuleItem):
    target: Expr | None = None
    value: Expr | None = None
    delay: Expr | None = None
    primitive: bool = False


@dataclass
class ProceduralBlock(ModuleItem):
    kind: str = "always"
    body: Stmt | None = None
    event: EventControl | None = None


@dataclass
class InstanceDecl(ModuleItem):
    module: str = ""
    params: list[tuple[str | None, Expr]] = field(default_factory=list)
    connections: list[tuple[str | None, Expr | None]] = field(default_factory=list)
    instances: list[tuple[str, Range | None]] = field(default_factory=list)


@dataclass
class FunctionDecl(ModuleItem):
    name: str = ""
    args: list[Decl] = field(default_factory=list)
    body: Stmt | None = None
    return_range: Range | None = None
    return_kind: str = "logic"
    signed: bool = False
    automatic: bool = False
    virtual: bool = False


@dataclass
class TaskDecl(ModuleItem):
    name: str = ""
    args: list[Decl] = field(default_factory=list)
    body: Stmt | None = None
    automatic: bool = False
    virtual: bool = False


@dataclass
class DPIImport(ModuleItem):
    name: str = ""
    c_name: str = ""
    return_kind: str = "void"
    args: list[str] = field(default_factory=list)


@dataclass
class CoverBin(Node):
    name: str = ""
    values: list[int] = field(default_factory=list)


@dataclass
class CoverPoint(Node):
    name: str = ""
    signal: str = ""
    bins: list[CoverBin] = field(default_factory=list)


@dataclass
class CoverCross(Node):
    name: str = ""
    points: list[str] = field(default_factory=list)


@dataclass
class CovergroupDecl(ModuleItem):
    name: str = ""
    clock: tuple[str, Expr] | None = None
    points: list[CoverPoint] = field(default_factory=list)
    crosses: list[CoverCross] = field(default_factory=list)


@dataclass
class CovergroupHandle(ModuleItem):
    type_name: str = ""
    name: str = ""


@dataclass
class GenerateDecl(ModuleItem):
    items: list[ModuleItem] = field(default_factory=list)
    else_items: list[ModuleItem] = field(default_factory=list)
    genvar: str | None = None
    init: Expr | Stmt | None = None
    cond: Expr | None = None
    end_expr: Expr | None = None
    step: Expr | Stmt | None = None
    label: str = ""
    kind: str = "generic"


@dataclass
class AssertionDecl(ModuleItem):
    assertion: AssertionStmt | None = None


@dataclass
class EmptyItem(ModuleItem):
    pass


@dataclass
class TimingCheck(ModuleItem):
    kind: str = ""  # setup | hold
    data: str = ""
    reference: str = ""
    edge: str = "posedge"
    limit: Expr | None = None


@dataclass
class ImportDecl(Node):
    package: str = ""
    member: str = "*"


@dataclass
class PackageDef(Node):
    name: str = ""
    params: list[ParamDecl] = field(default_factory=list)


@dataclass
class ClassDef(Node):
    name: str = ""
    base: str = ""
    fields: list[Decl] = field(default_factory=list)
    methods: list[FunctionDecl | TaskDecl] = field(default_factory=list)
    constraints: list["ConstraintDecl"] = field(default_factory=list)


@dataclass
class ConstraintDecl(Node):
    name: str = ""
    expressions: list[Expr] = field(default_factory=list)


@dataclass
class ModuleDef(Node):
    name: str = ""
    kind: str = "module"
    params: list[ParamDecl] = field(default_factory=list)
    ports: list[Port] = field(default_factory=list)
    items: list[ModuleItem] = field(default_factory=list)
    timescale: tuple[int, str, int, str] | None = None
    imports: list[ImportDecl] = field(default_factory=list)


@dataclass
class SourceFile(Node):
    filename: str = ""
    modules: list[ModuleDef] = field(default_factory=list)
    imports: list[ImportDecl] = field(default_factory=list)
    packages: list[PackageDef] = field(default_factory=list)
    classes: list[ClassDef] = field(default_factory=list)
    timescale: tuple[int, str, int, str] | None = None


# ---------------------------------------------------------------------- #
# AST walking helpers (used for sensitivity inference and lint checks)
# ---------------------------------------------------------------------- #
def walk_expr(node: Node) -> Iterator[Expr]:
    if isinstance(node, Expr):
        yield node
    if isinstance(node, (Select, Slice)):
        if node.base:
            yield from walk_expr(node.base)
        if isinstance(node, Select):
            if node.index:
                yield from walk_expr(node.index)
        else:
            if node.left:
                yield from walk_expr(node.left)
            if node.right:
                yield from walk_expr(node.right)
    elif isinstance(node, (Concat, ArrayLiteral)):
        for item in node.items:
            yield from walk_expr(item)
    elif isinstance(node, Replicate):
        if node.count:
            yield from walk_expr(node.count)
        if node.item:
            yield from walk_expr(node.item)
    elif isinstance(node, Unary):
        if node.operand:
            yield from walk_expr(node.operand)
    elif isinstance(node, Binary):
        if node.left:
            yield from walk_expr(node.left)
        if node.right:
            yield from walk_expr(node.right)
    elif isinstance(node, Ternary):
        for child in (node.cond, node.true_expr, node.false_expr):
            if child:
                yield from walk_expr(child)
    elif isinstance(node, Call):
        for arg in node.args:
            yield from walk_expr(arg)
    elif isinstance(node, NewArray):
        if node.size:
            yield from walk_expr(node.size)
        if node.initial:
            yield from walk_expr(node.initial)
    elif isinstance(node, Range):
        if node.left:
            yield from walk_expr(node.left)
        if node.right:
            yield from walk_expr(node.right)


def walk_stmt(node: Node) -> Iterator[Stmt]:
    if isinstance(node, Stmt):
        yield node
    if isinstance(node, Block):
        for stmt in node.statements:
            yield from walk_stmt(stmt)
    elif isinstance(node, ForkStmt):
        for branch in node.branches:
            yield from walk_stmt(branch)
    elif isinstance(node, DeclStmt):
        for decl in node.declarations:
            if decl.init:
                yield from walk_expr(decl.init)
    elif isinstance(node, ForeachStmt):
        yield Identifier(name=node.array, loc=node.loc)
        if node.body:
            yield from walk_stmt(node.body)
    elif isinstance(node, Assign):
        if node.target:
            yield from walk_expr(node.target)
        if node.value:
            yield from walk_expr(node.value)
        if node.delay:
            yield from walk_expr(node.delay)
    elif isinstance(node, ForceStmt):
        if node.target:
            yield from walk_expr(node.target)
        if node.value:
            yield from walk_expr(node.value)
    elif isinstance(node, ReleaseStmt):
        if node.target:
            yield from walk_expr(node.target)
    elif isinstance(node, IfStmt):
        if node.cond:
            yield from walk_expr(node.cond)
        if node.then_body:
            yield from walk_stmt(node.then_body)
        if node.else_body:
            yield from walk_stmt(node.else_body)
    elif isinstance(node, CaseStmt):
        if node.cond:
            yield from walk_expr(node.cond)
        for item in node.items:
            for expr in item.exprs:
                yield from walk_expr(expr)
            if item.body:
                yield from walk_stmt(item.body)
        if node.default:
            yield from walk_stmt(node.default)
    elif isinstance(node, ForStmt):
        if node.init:
            yield from walk_stmt(node.init)
        if node.cond:
            yield from walk_expr(node.cond)
        if node.step:
            yield from walk_stmt(node.step)
        if node.body:
            yield from walk_stmt(node.body)
    elif isinstance(node, (WhileStmt, RepeatStmt)):
        if node.cond:
            yield from walk_expr(node.cond)
        if node.body:
            yield from walk_stmt(node.body)
    elif isinstance(node, ForeverStmt):
        if node.body:
            yield from walk_stmt(node.body)
    elif isinstance(node, DelayStmt):
        if node.amount:
            yield from walk_expr(node.amount)
        if node.body:
            yield from walk_stmt(node.body)
    elif isinstance(node, EventControl):
        for _, expr in node.events:
            yield from walk_expr(expr)
        if node.body:
            yield from walk_stmt(node.body)
    elif isinstance(node, WaitStmt):
        if node.cond:
            yield from walk_expr(node.cond)
        if node.body:
            yield from walk_stmt(node.body)
    elif isinstance(node, ExprStmt):
        if node.expr:
            yield from walk_expr(node.expr)
    elif isinstance(node, ReturnStmt):
        if node.value:
            yield from walk_expr(node.value)
    elif isinstance(node, AssertionStmt):
        if node.expr:
            yield from walk_expr(node.expr)
        if node.disable_iff:
            yield from walk_expr(node.disable_iff)
        if node.clock:
            yield from walk_expr(node.clock[1])
        if node.action:
            yield from walk_stmt(node.action)
    elif isinstance(node, LabelStmt):
        if node.body:
            yield from walk_stmt(node.body)


def read_identifiers(node: Node) -> set[str]:
    """Collect simple identifier names read by an expression or statement."""
    result: set[str] = set()
    for child in list(walk_expr(node)) + list(walk_stmt(node)):
        if isinstance(child, Identifier):
            # Keep hierarchical names intact: port bindings and cross-module
            # references use the full path to find the right signal.
            result.add(child.name)
        elif isinstance(child, Call) and "." in child.name:
            result.add(child.name.rsplit(".", 1)[0])
    return result
