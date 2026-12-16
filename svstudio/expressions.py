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
from .collections import ArrayAllocation, ArrayValue, Collection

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


def make_collection(decl: A.Decl, evaluator: "Evaluator") -> Collection:
    if decl.kind not in ("bit", "logic", "reg", "byte", "shortint", "int", "integer", "longint", "time"):
        raise ValueError(f"{decl.loc}: unsupported array element type {decl.kind!r}")
    bound = None
    if decl.bound is not None:
        bound = evaluator.integer(decl.bound)
        if bound is None or bound < 0:
            raise ValueError(f"{decl.loc}: queue bound must be a nonnegative known integer")
    return Collection(decl.container, declared_width(decl.kind, decl.range, evaluator),
                      declared_signed(decl.kind, decl.signed), decl.kind == "bit",
                      decl.index_kind, bound)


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


def packed_field(scope: Scope, name: str):
    """Return storage and bit offset for a packed aggregate member path."""
    root, sep, path = name.partition(".")
    if not sep or scope.instance is None:
        return None
    layout = scope.instance.struct_types.get(root)
    signal = scope.resolve_signal(root)
    if layout is None or signal is None or "fields" not in layout:
        return None
    offset = 0
    field = None
    for part in path.split("."):
        field = layout.get("fields", {}).get(part)
        if field is None:
            raise ValueError(f"unknown packed field {name!r}")
        offset += field["lsb"]
        layout = field.get("nested") or {}
    return signal, offset, field


class Evaluator:
    """Evaluate AST expressions in a scope."""

    def __init__(self, scope: Scope, kernel: "Kernel | None" = None, diag: DiagnosticBag | None = None):
        self.scope = scope
        self.kernel = kernel
        self.diag = diag if diag is not None else DiagnosticBag()

    def integer(self, expr: A.Expr | None) -> int | None:
        value = self.eval(expr)
        if not isinstance(value, Bits):
            raise ValueError(f"{getattr(expr, 'loc', '')}: expected an integral value")
        return value.to_int(signed=isinstance(value, SignedBits))

    def array_value(self, expr: A.Expr | None) -> ArrayValue | ArrayAllocation:
        if isinstance(expr, (A.Concat, A.ArrayLiteral)):
            values = []
            for item in expr.items:
                value = self.eval(item)
                if isinstance(value, ArrayValue) and value.entries is None:
                    values.extend(value.values)
                elif isinstance(value, Bits):
                    values.append(value)
                else:
                    raise ValueError(f"{expr.loc}: unsupported array assignment element")
            return ArrayValue(values)
        value = self.eval(expr)
        if not isinstance(value, (ArrayValue, ArrayAllocation)):
            raise ValueError(f"{getattr(expr, 'loc', '')}: array assignment requires an array value")
        return value

    def collection_key(self, array: Collection, expr: A.Expr | None):
        if array.kind == "associative" and array.index_kind == "string":
            if isinstance(expr, A.Literal) and isinstance(expr.value, str):
                return expr.value
            from .system_tasks import decode_string
            value = self.eval(expr)
            return decode_string(value) if value.is_fully_known else None
        if array.kind != "associative":
            child = self.scope.child({"$": Bits.from_int(array.size - 1, 32).as_signed()})
            return Evaluator(child, self.kernel, self.diag).integer(expr)
        value = self.eval(expr)
        width = BUILTIN_WIDTHS.get(array.index_kind)
        if width:
            return value.resize(width).to_int(signed=True)
        return value.to_uint()

    def eval(self, expr: A.Expr | None) -> Bits | ArrayValue | ArrayAllocation:
        if expr is None:
            return Bits("x")
        if isinstance(expr, A.NullObject):
            return None
        if isinstance(expr, A.NewObject):
            raise ValueError(f"{expr.loc}: new requires a class handle target")
        if isinstance(expr, A.Literal):
            if isinstance(expr.value, Bits):
                return expr.value
            if isinstance(expr.value, str):
                return concat([Bits.from_int(ord(c), 8) for c in expr.value])
            return Bits.from_int(int(expr.value), 32)
        if isinstance(expr, A.Identifier):
            handle = self.scope.object_handle(expr.name)
            if handle is not None:
                return handle[0]
            if expr.name == "*":
                return Bits("1")
            array = self.scope.resolve_collection(expr.name)
            if array is not None:
                return array.snapshot()
            field = packed_field(self.scope, expr.name)
            if field:
                signal, offset, info = field
                value = Bits(signal.value.text[signal.width - offset - info["width"]:
                                               signal.width - offset])
                return value.as_signed() if info["signed"] else value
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
                array = self.scope.resolve_collection(expr.base.name)
                if array is not None:
                    return array.read(self.collection_key(array, expr.index))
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
            if isinstance(expr.base, A.Identifier):
                array = self.scope.resolve_collection(expr.base.name)
                if array is not None:
                    if array.kind != "queue" or expr.mode != ":":
                        raise ValueError(f"{expr.loc}: only queue slices [lo:hi] are supported")
                    left = self.collection_key(array, expr.left)
                    right = self.collection_key(array, expr.right)
                    if left is None or right is None or left < 0 or right < left or right >= array.size:
                        return ArrayValue([])
                    return ArrayValue(list(array.values[left:right + 1]))
            base = self.eval(expr.base)
            left = self.eval(expr.left).to_uint()
            right = self.eval(expr.right).to_uint()
            if left is None or right is None:
                return Bits("x")
            start, width, ascending = slice_positions(left, right, expr.mode, base.width)
            return select(base, Bits.from_int(start, 32), width, ascending)
        if isinstance(expr, A.Concat):
            values = [self.eval(item) for item in expr.items]
            if any(isinstance(value, ArrayValue) for value in values):
                result = []
                for value in values:
                    if isinstance(value, ArrayValue) and value.entries is None:
                        result.extend(value.values)
                    elif isinstance(value, Bits):
                        result.append(value)
                    else:
                        raise ValueError(f"{expr.loc}: invalid array concatenation")
                return ArrayValue(result)
            return concat(values)
        if isinstance(expr, A.ArrayLiteral):
            return self.array_value(expr)
        if isinstance(expr, A.NewArray):
            size = self.integer(expr.size)
            if size is None or size < 0 or size > 1_000_000:
                raise ValueError(f"{expr.loc}: dynamic array size must be known and between 0 and 1000000")
            initial = self.array_value(expr.initial) if expr.initial is not None else None
            if isinstance(initial, ArrayAllocation):
                raise ValueError(f"{expr.loc}: nested allocation initializer is unsupported")
            return ArrayAllocation(size, initial)
        if isinstance(expr, A.Replicate):
            count = self.eval(expr.count).to_uint()
            if count is None:
                return Bits("x")
            return replicate(Bits.from_int(count, 32), self.eval(expr.item))
        if isinstance(expr, A.Unary):
            value = self.eval(expr.operand)
            op = expr.op
            if not isinstance(value, Bits):
                raise ValueError(f"{expr.loc}: integral unary operator requires an integral value")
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
        if not isinstance(left, Bits) or not isinstance(right, Bits):
            if op not in ("==", "!=", "===", "!==") or (
                    isinstance(left, Bits) or isinstance(right, Bits)):
                raise ValueError(f"{expr.loc}: unsupported class handle operator {op!r}")
            equal = left is right
            return Bits("1" if (equal if op in ("==", "===") else not equal) else "0")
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
        if name.endswith(".sample") and self.scope.instance is not None:
            handle = name.rsplit(".", 1)[0]
            if handle in self.scope.instance.covergroups:
                if expr.args:
                    raise ValueError(f"{expr.loc}: covergroup sample() takes no arguments")
                if self.kernel is None:
                    raise ValueError(f"{expr.loc}: covergroup sample() requires a simulation kernel")
                self.kernel.functional_coverage.sample(self.scope.instance, handle)
                return Bits.from_int(0, 32)
        if name in ("$past", "$rose", "$fell", "$stable", "$changed", "$sampled"):
            raise ValueError(f"{expr.loc}: {name} is supported only in a clocked concurrent property")
        if "." in name:
            owner, method = name.rsplit(".", 1)
            resource = self.scope.resource_handle(owner)
            if resource is not None:
                if method == "num" and resource.kind == "mailbox" and not expr.args:
                    return Bits.from_int(len(resource.items), 32)
                if resource.kind == "mailbox" and method in ("try_put", "try_get", "try_peek"):
                    if len(expr.args) != 1:
                        raise ValueError(f"{expr.loc}: {method} requires one argument")
                    operation = "put" if method == "try_put" else "get"
                    if not resource.ready(operation):
                        return Bits.from_int(0, 32)
                    if method == "try_put":
                        value = self.eval(expr.args[0])
                        if not isinstance(value, Bits):
                            raise ValueError(f"{expr.loc}: mailbox supports integral values only")
                        resource.items.append(value)
                    else:
                        from .statements import write_lvalue
                        value = resource.items[0] if method == "try_peek" else resource.items.popleft()
                        write_lvalue(expr.args[0], value, self.scope, self.kernel,
                                     driver=expr, blocking=True)
                    resource.changed()
                    return Bits.from_int(1, 32)
                if method == "try_get" and resource.kind == "semaphore" and len(expr.args) == 1:
                    amount = self.integer(expr.args[0])
                    if amount is None or amount <= 0:
                        raise ValueError(f"{expr.loc}: semaphore key count must be positive")
                    if resource.ready("get", amount):
                        resource.count -= amount
                        return Bits.from_int(1, 32)
                    return Bits.from_int(0, 32)
                raise ValueError(f"{expr.loc}: unsupported or blocking {resource.kind} method {method!r}")
        if name == "std::randomize":
            raise ValueError(f"{expr.loc}: std::randomize is not implemented")
        if name == "run_test":
            if (self.kernel is None or self.scope.instance is None or
                    "uvm_pkg" not in self.scope.instance.design.package_constants):
                raise ValueError(f"{expr.loc}: run_test requires import uvm_pkg::* and a simulation kernel")
            if len(expr.args) > 1:
                raise ValueError(f"{expr.loc}: run_test accepts at most one test name")
            from .system_tasks import decode_string
            from .uvm import UVMRuntime
            test_name = decode_string(self.eval(expr.args[0])) if expr.args else ""
            if not test_name:
                test_name = next((arg.partition("=")[2] for arg in
                                  self.kernel.options.get("plusargs", set())
                                  if arg.startswith("UVM_TESTNAME=")), "")
            runtime = getattr(self.kernel, "uvm", None)
            if runtime is None:
                runtime = self.kernel.uvm = UVMRuntime(self.kernel)
            runtime.start(test_name, self.scope)
            return Bits("0")
        if "." in name:
            owner, method = name.rsplit(".", 1)
            handle = self.scope.object_handle(owner)
            if handle is not None:
                obj, static_type = handle
                if obj is None:
                    raise ValueError(f"{expr.loc}: method call through null class handle {owner!r}")
                if obj.class_name == "uvm_phase" and method in (
                        "raise_objection", "drop_objection"):
                    if len(expr.args) != 1:
                        raise ValueError(f"{expr.loc}: {method} requires one owner handle")
                    runtime = getattr(self.kernel, "uvm", None) if self.kernel else None
                    if runtime is None:
                        raise ValueError(f"{expr.loc}: UVM phase is not running")
                    owner_object = self.eval(expr.args[0])
                    from .objects import ClassObject
                    if not isinstance(owner_object, ClassObject):
                        raise ValueError(f"{expr.loc}: objection owner must be a class handle")
                    return runtime.objection(obj, owner_object, method == "raise_objection")
                if method == "randomize":
                    if expr.args:
                        raise ValueError(f"{expr.loc}: inline randomize arguments are not implemented")
                    from .randomization import randomize_object
                    return Bits("1" if randomize_object(obj, self.scope, self.kernel) else "0")
                from .objects import resolve_method
                definition = resolve_method(self.scope.instance.design.classes,
                                            obj.class_name, static_type, method)
                if definition is None:
                    raise ValueError(f"{expr.loc}: unknown class method {name!r}")
                if not isinstance(definition, A.FunctionDecl):
                    raise ValueError(f"{expr.loc}: timed class tasks outside UVM phases are not implemented")
                if len(definition.args) != len(expr.args) or any(
                        arg.direction != "input" or len(arg.names) != 1 for arg in definition.args):
                    raise ValueError(f"{expr.loc}: unsupported class method arguments")
                if definition.return_kind == "class":
                    raise ValueError(f"{expr.loc}: class-handle return values are not supported")
                from .statements import execute_stmt
                width = declared_width(definition.return_kind, definition.return_range, self)
                signed = declared_signed(definition.return_kind, definition.signed)
                locals_ = {definition.name: Bits("x" * width)}
                for decl, arg in zip(definition.args, expr.args):
                    value = self.eval(arg)
                    if not isinstance(value, Bits):
                        raise ValueError(f"{expr.loc}: method arguments must be integral")
                    size = declared_width(decl.kind, decl.range, self)
                    locals_[decl.names[0]] = value.resize(size, declared_signed(decl.kind, decl.signed))
                child = self.scope.child(locals_)
                child.object_self = obj
                try:
                    for wait in execute_stmt(definition.body, child, self.kernel, self.diag):
                        if wait is not None:
                            raise ValueError(f"{expr.loc}: timed class methods are not supported")
                except ReturnSignal as ret:
                    result = ret.value
                else:
                    result = child.locals[definition.name]
                return result.resize(width, signed)
            array = self.scope.resolve_collection(owner)
            if array is not None:
                try:
                    before = array.snapshot()
                    result = self.collection_method(array, method, expr)
                    array.changed(before)
                    return result
                except ValueError as exc:
                    raise ValueError(f"{expr.loc}: {exc}") from exc
        if name.startswith("$"):
            from .system_tasks import call_system_task

            args = [self.eval(arg) for arg in expr.args]
            return call_system_task(name, args, self.scope, self.kernel, expr.loc, call_expr=expr)
        instance = self.scope.instance
        if instance is None:
            self.warn(f"unknown function {name!r} evaluated as 'x", expr.loc)
            return Bits("x")
        dpi = instance.dpi_imports.get(name)
        if dpi is not None:
            if self.kernel is None:
                raise ValueError(f"{expr.loc}: DPI-C call requires a simulation kernel")
            return self.kernel.dpi.call(dpi, [self.eval(arg) for arg in expr.args])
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

    def collection_method(self, array: Collection, method: str, expr: A.Call) -> Bits:
        args = expr.args
        arities = {"size": (0,), "delete": (0,)}
        if array.kind == "queue":
            arities.update(delete=(0, 1), insert=(2,), push_front=(1,), push_back=(1,),
                           pop_front=(0,), pop_back=(0,))
        elif array.kind == "associative":
            arities.update(num=(0,), exists=(1,), delete=(0, 1),
                           first=(1,), last=(1,), next=(1,), prev=(1,))
        if method not in arities or len(args) not in arities[method]:
            raise ValueError(f"unsupported {array.kind} array method or argument count: {method}")
        if method in ("size", "num"):
            return Bits.from_int(array.size, 32).as_signed()
        if method == "delete":
            if not args:
                array.values.clear()
                array.entries.clear()
            else:
                key = self.collection_key(array, args[0])
                if array.kind == "associative":
                    array.entries.pop(key, None)
                elif isinstance(key, int) and 0 <= key < array.size:
                    del array.values[key]
            return Bits("0")
        if method == "exists":
            return Bits.from_int(int(self.collection_key(array, args[0]) in array.entries), 32)
        if method in ("first", "last", "next", "prev"):
            if array.index_kind == "*":
                raise ValueError("wildcard associative arrays do not support ordered traversal")
            keys = array.keys()
            if method in ("next", "prev"):
                key = self.collection_key(array, args[0])
                keys = [] if key is None else [k for k in keys if (k > key if method == "next" else k < key)]
            if not keys:
                return Bits.from_int(0, 32)
            key = keys[-1] if method in ("last", "prev") else keys[0]
            if isinstance(key, str):
                if not isinstance(args[0], A.Identifier) or not self.scope.is_string(args[0].name):
                    raise ValueError("string-key traversal requires a string variable")
                from .system_tasks import encode_string
                value = encode_string(key)
            else:
                value = Bits.from_int(key, BUILTIN_WIDTHS.get(array.index_kind, 32)).as_signed()
            write_lvalue(args[0], value, self.scope, self.kernel, expr)
            return Bits.from_int(1, 32)
        if method in ("pop_front", "pop_back"):
            return array.values.pop(0 if method == "pop_front" else -1) if array.size else array.default()
        if method in ("push_front", "push_back"):
            value = array.normalize(self.eval(args[0]))
            array.values.insert(0 if method == "push_front" else array.size, value)
            array.trim()
            return Bits("0")
        if method == "insert":
            index = self.collection_key(array, args[0])
            value = array.normalize(self.eval(args[1]))
            if isinstance(index, int) and 0 <= index <= array.size:
                array.values.insert(index, value)
                array.trim()
            return Bits("0")
        raise ValueError(f"unsupported array method {method}")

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
    value: Bits | ArrayValue | ArrayAllocation,
    scope: Scope,
    kernel: "Kernel | None",
    driver: object,
    blocking: bool = True,
) -> None:
    """Assign *value* to an lvalue expression."""
    if isinstance(target, A.Identifier):
        slot = scope.object_slot(target.name)
        if slot is not None:
            from .objects import ClassObject, is_subclass
            owner, static_type = slot
            if value is not None and (not isinstance(value, ClassObject) or not is_subclass(
                    scope.instance.design.classes, value.class_name, static_type)):
                raise ValueError(f"{target.loc}: incompatible class handle assignment to {static_type!r}")
            if blocking or kernel is None:
                owner.objects[target.name] = value
            else:
                kernel.schedule_nba(lambda: owner.objects.__setitem__(target.name, value))
            return
        member = scope.object_field(target.name)
        if member is not None:
            obj, field_name = member
            if not isinstance(value, Bits):
                raise ValueError(f"{target.loc}: class field requires integral assignment")
            previous = obj.fields[field_name]
            normalized = value.resize(previous.width, isinstance(previous, SignedBits))
            if isinstance(previous, SignedBits):
                normalized = normalized.as_signed()
            if blocking or kernel is None:
                obj.fields[field_name] = normalized
            else:
                kernel.schedule_nba(lambda: obj.fields.__setitem__(field_name, normalized))
            return
        field = packed_field(scope, target.name)
        if field:
            signal, offset, info = field
            if not isinstance(value, Bits):
                raise ValueError(f"{target.loc}: packed field requires integral value")
            normalized = value.resize(info["width"], info["signed"])
            def update():
                text = list(signal.value.text)
                text[signal.width - offset - info["width"]:signal.width - offset] = list(normalized.text)
                signal.drive(id(driver), Bits("".join(text)))
            if blocking or kernel is None:
                update()
            else:
                kernel.schedule_nba(update)
            return
        array = scope.resolve_collection(target.name)
        if array is not None:
            if blocking or kernel is None:
                array.assign(value)
            else:
                kernel.schedule_nba(lambda: array.assign(value))
            return
        if scope.is_string(target.name):
            if not isinstance(value, Bits):
                raise ValueError(f"{target.loc}: string assignment requires an integral/string value")
            def assign_string():
                if scope.find_local(target.name) is not None:
                    scope.set_local(target.name, value)
                else:
                    scope.instance.strings[target.name] = value
            if blocking or kernel is None:
                assign_string()
            else:
                kernel.schedule_nba(assign_string)
            return
        local = scope.find_local(target.name)
        if local is not None:
            signed = isinstance(local, SignedBits)
            normalized = value.resize(local.width, signed)
            normalized = normalized.as_signed() if signed else normalized
            if blocking or kernel is None:
                scope.set_local(target.name, normalized)
            else:
                kernel.schedule_nba(lambda: scope.set_local(target.name, normalized))
            return
        signal = scope.resolve_signal(target.name)
        if signal is None:
            raise ValueError(f"cannot assign to unresolved signal {target.name!r}")
        apply_drive(signal, value, kernel, driver, blocking)
        return
    if isinstance(target, A.Select) and isinstance(target.base, A.Identifier):
        array = scope.resolve_collection(target.base.name)
        if array is not None:
            key = Evaluator(scope, kernel).collection_key(array, target.index)
            normalized = array.normalize(value)
            if blocking or kernel is None:
                array.write(key, normalized)
            else:
                kernel.schedule_nba(lambda: array.write(key, normalized))
            return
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
        member = scope.object_field(target.name)
        if member is not None:
            return member[0].fields[member[1]].width
        field = packed_field(scope, target.name)
        if field:
            return field[2]["width"]
        local = scope.find_local(target.name)
        if local is not None:
            return local.width
        signal = scope.resolve_signal(target.name)
        return signal.width if signal else 1
    if isinstance(target, (A.Select, A.Slice)):
        if isinstance(target, A.Select) and isinstance(target.base, A.Identifier):
            array = scope.resolve_collection(target.base.name)
            if array is not None:
                return array.width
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
