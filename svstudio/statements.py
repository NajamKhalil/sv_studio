"""Procedural statement execution, implemented with generator coroutines."""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterator

from . import ast as A
from .context import BreakSignal, ContinueSignal, ReturnSignal, Scope
from .diagnostics import DiagnosticBag
from .expressions import Evaluator, declared_signed, declared_width, make_collection, resolve_base_signal, slice_positions, write_lvalue
from .kernel import DelayWait, EventWait, GroupWait, Process, ProcessGroup, Wait, TIME_UNIT_FS
from .logic import Bits, case_compare
from .signals import Signal

if TYPE_CHECKING:
    from .kernel import Kernel


def execute_stmt(
    stmt: A.Stmt | None,
    scope: Scope,
    kernel: "Kernel | None",
    diag: DiagnosticBag | None = None,
) -> Iterator[Wait | None]:
    """Execute a statement, yielding wait conditions when time must pass."""
    if stmt is None:
        return
    if kernel is not None:
        if kernel.finish_requested and not kernel.finalizing:
            return
        process = kernel.current_process
        if process is not None and stmt.loc is not None:
            process.location = stmt.loc
            process.scope_path = scope.instance.path if scope.instance else ""
        if kernel.debugger is not None:
            wait = kernel.debugger.before_statement(stmt, scope)
            if wait is not None:
                yield wait
        if kernel.coverage is not None:
            kernel.coverage.hit(stmt)
        kernel.statement_steps += 1
        if kernel.statement_steps > kernel.max_statement_steps:
            raise RuntimeError("statement limit exceeded; possible non-yielding process")
    diag = diag if diag is not None else DiagnosticBag()
    ev = Evaluator(scope, kernel, diag)

    if isinstance(stmt, A.Block):
        scope = scope.child()
        for child in stmt.statements:
            yield from execute_stmt(child, scope, kernel, diag)
        return

    if isinstance(stmt, A.ForkStmt):
        if kernel is None:
            raise ValueError(f"{stmt.loc}: fork requires a simulation kernel")
        group = ProcessGroup(len(stmt.branches))
        fork_scope = scope.child()
        for index, branch in enumerate(stmt.branches):
            child_scope = fork_scope.child()

            def branch_generator(child=branch, context=child_scope):
                yield from execute_stmt(child, context, kernel, diag)

            process = Process(kernel, f"{scope.format_scope()}.fork.{index}",
                              branch_generator(), on_done=group.child_done,
                              region="reactive" if scope.instance.module.kind == "program" else "active")
            process.location = branch.loc
            process.scope_path = scope.instance.path if scope.instance else ""
            kernel.processes.append(process)
            kernel.schedule_process(process.region, process.start)
        if stmt.branches and stmt.mode != "join_none":
            yield GroupWait(group, any_child=stmt.mode == "join_any")
        return

    if isinstance(stmt, A.TriggerEvent):
        event = scope.event_handle(stmt.name)
        if event is None:
            raise ValueError(f"{stmt.loc}: unknown named event {stmt.name!r}")
        event.trigger()
        return

    if isinstance(stmt, A.DeclStmt):
        for decl in stmt.declarations:
            for name in decl.names:
                if decl.kind == "event":
                    if decl.init is not None or decl.array or decl.range:
                        raise ValueError(f"{decl.loc}: event initializers/arrays are unsupported")
                    from .synchronization import NamedEvent
                    scope.events[name] = NamedEvent(f"{scope.format_scope()}.{name}")
                    continue
                if decl.kind in ("mailbox", "semaphore"):
                    if not isinstance(decl.init, A.NewObject) or len(decl.init.args) > 1:
                        raise ValueError(f"{decl.loc}: {decl.kind} requires new() or new(count)")
                    from .synchronization import Resource
                    count = ev.integer(decl.init.args[0]) if decl.init.args else 0
                    if count is None:
                        raise ValueError(f"{decl.loc}: {decl.kind} count must be known")
                    scope.resources[name] = Resource(decl.kind, count)
                    continue
                if decl.type_name or decl.type_spec:
                    if decl.kind == "class" and decl.type_name in scope.instance.design.classes:
                        scope.object_types[name] = decl.type_name
                        scope.objects[name] = None
                        if decl.init is not None:
                            if isinstance(decl.init, A.NewObject) and decl.init.args:
                                raise ValueError(f"{decl.loc}: class constructor arguments are not implemented")
                            from .objects import new_object
                            value = (new_object(decl.type_name, scope)
                                     if isinstance(decl.init, A.NewObject) else ev.eval(decl.init))
                            write_lvalue(A.Identifier(name=name, loc=decl.loc), value,
                                         scope, kernel, driver=decl)
                        continue
                    raise ValueError(f"{decl.loc}: procedural user-defined type declarations are not yet supported")
                if decl.container:
                    array = make_collection(decl, ev)
                    scope.collections[name] = array
                    if decl.init is not None:
                        array.assign(ev.array_value(decl.init))
                elif decl.array is not None:
                    raise ValueError(f"{decl.loc}: local fixed unpacked memories are not yet supported")
                elif decl.kind == "string":
                    scope.string_names.add(name)
                    scope.locals[name] = ev.eval(decl.init) if decl.init else Bits("0")
                else:
                    width = declared_width(decl.kind, decl.range, ev)
                    signed = declared_signed(decl.kind, decl.signed)
                    value = ev.eval(decl.init) if decl.init is not None else Bits(
                        ("0" if decl.kind == "bit" else "x") * width)
                    value = value.resize(width, signed)
                    scope.locals[name] = value.as_signed() if signed else value
        return

    if isinstance(stmt, A.ForeachStmt):
        array = scope.resolve_collection(stmt.array)
        if array is None:
            raise ValueError(f"{stmt.loc}: foreach requires a supported unpacked container")
        if array.index_kind == "*":
            raise ValueError(f"{stmt.loc}: foreach is not allowed on wildcard associative arrays")
        child = scope.child()
        from .system_tasks import encode_string
        for key in array.keys():
            if isinstance(key, str):
                child.string_names.add(stmt.index)
            child.locals[stmt.index] = (encode_string(key) if isinstance(key, str)
                                       else Bits.from_int(key, 64).as_signed())
            try:
                yield from execute_stmt(stmt.body, child, kernel, diag)
            except ContinueSignal:
                continue
            except BreakSignal:
                break
        return

    if isinstance(stmt, (A.ForceStmt, A.ReleaseStmt)):
        target = stmt.target
        signal = None
        if isinstance(target, A.Identifier):
            if scope.find_local(target.name) is not None:
                diag.error("force/release requires a signal, not a local variable", stmt.loc)
                return
            signal = scope.resolve_signal(target.name)
        else:
            signal = resolve_base_signal(target, scope)
        if signal is None:
            diag.error("force/release target is not a resolvable signal", stmt.loc)
            return
        if isinstance(stmt, A.ReleaseStmt):
            signal.release_value()
            return
        value = ev.eval(stmt.value)
        if isinstance(target, A.Identifier):
            signal.force_value(value)
            return
        current = signal.forced if signal.forced is not None else signal.value
        text = list(current.text)
        if isinstance(target, A.Select):
            index = ev.eval(target.index).to_uint()
            if index is None or index >= signal.width:
                return
            text[-1 - index] = value.text[-1]
        elif isinstance(target, A.Slice):
            left = ev.eval(target.left).to_uint()
            right = ev.eval(target.right).to_uint()
            if left is None or right is None:
                return
            start, width, _ = slice_positions(left, right, target.mode, signal.width)
            for offset in range(width):
                pos = start + offset
                if 0 <= pos < signal.width:
                    source = (-1 - pos) % len(value.text) if value.width == 1 else -1 - offset
                    text[-1 - pos] = value.text[source]
        signal.force_value(Bits("".join(text)))
        return

    if isinstance(stmt, A.Assign):
        array = scope.resolve_collection(stmt.target.name) if isinstance(stmt.target, A.Identifier) else None
        if isinstance(stmt.value, A.NewObject):
            if stmt.value.args:
                raise ValueError(f"{stmt.loc}: class constructor arguments are not implemented")
            slot = (scope.object_slot(stmt.target.name)
                    if isinstance(stmt.target, A.Identifier) else None)
            if slot is None:
                raise ValueError(f"{stmt.loc}: new requires a class handle target")
            from .objects import new_object
            value = new_object(slot[1], scope)
        else:
            value = ev.array_value(stmt.value) if array is not None else ev.eval(stmt.value)
        if stmt.delay is not None and kernel is not None:
            yield DelayWait(kernel.delay_to_fs(ev.eval(stmt.delay)))
        write_lvalue(stmt.target, value, scope, kernel, driver=stmt, blocking=stmt.blocking)
        return

    if isinstance(stmt, A.IfStmt):
        from .xprop import truth, execute_ambiguous
        cond = truth(ev.eval(stmt.cond))
        if cond is None:
            if kernel is not None and kernel.xprop != "vmerge":
                execute_ambiguous(stmt, scope, kernel, diag)
                return
            diag.warning("if condition is x/z; taking false branch", stmt.loc)
            cond = 0
        yield from execute_stmt(stmt.then_body if cond else stmt.else_body, scope, kernel, diag)
        return

    if isinstance(stmt, A.CaseStmt):
        cond = ev.eval(stmt.cond)
        matched = False
        for item in stmt.items:
            for expr in item.exprs:
                if case_compare(stmt.kind, cond, ev.eval(expr)).to_uint() == 1:
                    yield from execute_stmt(item.body, scope, kernel, diag)
                    matched = True
                    break
            if matched:
                break
        if not matched and stmt.default is not None:
            yield from execute_stmt(stmt.default, scope, kernel, diag)
        return

    if isinstance(stmt, A.ForStmt):
        if isinstance(stmt.init, A.DeclStmt):
            scope = scope.child()
            ev = Evaluator(scope, kernel, diag)
        if stmt.init is not None:
            yield from execute_stmt(stmt.init, scope, kernel, diag)
        while stmt.cond is None or ev.eval(stmt.cond).to_uint():
            try:
                yield from execute_stmt(stmt.body, scope, kernel, diag)
            except ContinueSignal:
                pass
            except BreakSignal:
                break
            if stmt.step is not None:
                yield from execute_stmt(stmt.step, scope, kernel, diag)
        return

    if isinstance(stmt, A.WhileStmt):
        while ev.eval(stmt.cond).to_uint():
            try:
                yield from execute_stmt(stmt.body, scope, kernel, diag)
            except ContinueSignal:
                pass
            except BreakSignal:
                break
        return

    if isinstance(stmt, A.RepeatStmt):
        count = ev.eval(stmt.count).to_uint() or 0
        for _ in range(count):
            try:
                yield from execute_stmt(stmt.body, scope, kernel, diag)
            except ContinueSignal:
                pass
            except BreakSignal:
                break
        return

    if isinstance(stmt, A.ForeverStmt):
        while kernel is None or not kernel.finish_requested:
            try:
                yield from execute_stmt(stmt.body, scope, kernel, diag)
            except ContinueSignal:
                continue
            except BreakSignal:
                break
        return

    if isinstance(stmt, A.DelayStmt):
        if kernel is not None:
            yield DelayWait(kernel.delay_to_fs(ev.eval(stmt.amount)))
        if stmt.body is not None:
            yield from execute_stmt(stmt.body, scope, kernel, diag)
        return

    if isinstance(stmt, A.EventControl):
        triggers = build_triggers(stmt.events, scope, stmt.body)
        if kernel is not None:
            if triggers:
                yield EventWait(triggers)
            else:
                yield DelayWait(kernel.time_unit_fs)
        if stmt.body is not None:
            yield from execute_stmt(stmt.body, scope, kernel, diag)
        return

    if isinstance(stmt, A.WaitStmt):
        names = {name for expr in [stmt.cond] for name in _read_names(expr)}
        triggers = [(("change"), sig) for sig in _signals_for(names, scope)]
        condition = None if kernel is None else (lambda: bool(ev.eval(stmt.cond).to_uint()))
        if kernel is not None:
            yield EventWait(triggers, condition=condition)
        if stmt.body is not None:
            yield from execute_stmt(stmt.body, scope, kernel, diag)
        return

    if isinstance(stmt, A.ExprStmt):
        if isinstance(stmt.expr, A.Call) and "." in stmt.expr.name:
            owner, method = stmt.expr.name.rsplit(".", 1)
            resource = scope.resource_handle(owner)
            if resource is not None and method in ("put", "get", "peek"):
                from .synchronization import ResourceWait
                if len(stmt.expr.args) != 1:
                    raise ValueError(f"{stmt.loc}: {method} requires one argument")
                if resource.kind == "mailbox":
                    if method == "put":
                        value = ev.eval(stmt.expr.args[0])
                        if not isinstance(value, Bits):
                            raise ValueError(f"{stmt.loc}: mailbox supports integral values only")
                        while not resource.ready("put"):
                            yield ResourceWait(resource, "put", 1)
                        resource.items.append(value)
                    else:
                        while not resource.ready(method):
                            yield ResourceWait(resource, method, 1)
                        value = resource.items[0] if method == "peek" else resource.items.popleft()
                        write_lvalue(stmt.expr.args[0], value, scope, kernel, driver=stmt, blocking=True)
                    resource.changed()
                    return
                if method == "peek":
                    raise ValueError(f"{stmt.loc}: semaphore has no peek method")
                amount = ev.integer(stmt.expr.args[0])
                if amount is None or amount <= 0:
                    raise ValueError(f"{stmt.loc}: semaphore key count must be positive")
                if method == "get":
                    while not resource.ready("get", amount):
                        yield ResourceWait(resource, "get", amount)
                    resource.count -= amount
                else:
                    resource.count += amount
                resource.changed()
                return
        if isinstance(stmt.expr, A.Call) and scope.instance is not None:
            task = scope.instance.tasks.get(stmt.expr.name)
            if task is not None:
                locals_ = {}
                outputs = []
                for decl, arg in zip(task.args, stmt.expr.args):
                    width = declared_width(decl.kind, decl.range, ev)
                    value = ev.eval(arg) if decl.direction in ("input", "inout") else Bits("x" * width)
                    for name in decl.names:
                        locals_[name] = value.resize(width, declared_signed(decl.kind, decl.signed))
                        if decl.direction in ("output", "inout"):
                            outputs.append((arg, name))
                child = scope.child(locals_)
                try:
                    yield from execute_stmt(task.body, child, kernel, diag)
                except ReturnSignal:
                    pass
                for arg, name in outputs:
                    write_lvalue(arg, child.locals[name], scope, kernel, driver=stmt, blocking=True)
                return
            if stmt.expr.name == "$strobe" and kernel is not None:
                def strobe():
                    from .system_tasks import format_message
                    values = [ev.eval(arg) for arg in stmt.expr.args]
                    kernel.stdout.write(format_message(values[0], values[1:], scope) + "\n")
                kernel.postponed.append(strobe)
                return
        ev.eval(stmt.expr)
        return

    if isinstance(stmt, A.AssertionStmt):
        from .assertions import check_assertion

        passed = check_assertion(stmt, scope, kernel, diag)
        yield from execute_stmt(stmt.pass_action if passed else stmt.action, scope, kernel, diag)
        return

    if isinstance(stmt, A.ReturnStmt):
        raise ReturnSignal(ev.eval(stmt.value) if stmt.value is not None else Bits("x"))

    if isinstance(stmt, A.BreakStmt):
        raise BreakSignal()

    if isinstance(stmt, A.ContinueStmt):
        raise ContinueSignal()

    if isinstance(stmt, A.LabelStmt):
        yield from execute_stmt(stmt.body, scope, kernel, diag)
        return

    diag.warning(f"unsupported statement {type(stmt).__name__}", stmt.loc)


def _read_names(node: A.Node | None) -> set[str]:
    from .ast import read_identifiers

    return read_identifiers(node) if node is not None else set()


def _signals_for(names: set[str], scope: Scope) -> list[Signal]:
    signals: list[Signal] = []
    for name in sorted(names):
        event = scope.event_handle(name)
        if event is not None:
            signals.append(event.signal)
            continue
        signal = scope.resolve_signal(name)
        if signal is None and "." in name and scope.instance is not None:
            root = name.split(".", 1)[0]
            if root in scope.instance.struct_types:
                signal = scope.resolve_signal(root)
        if signal is not None:
            signals.append(signal)
        else:
            array = scope.resolve_collection(name)
            if array is not None:
                signals.append(array.event)
    return signals


def build_triggers(
    events: list[tuple[str, A.Expr]],
    scope: Scope,
    body: A.Stmt | None = None,
) -> list[tuple[str, Signal]]:
    triggers: list[tuple[str, Signal]] = []
    for kind, expr in events:
        if isinstance(expr, A.Identifier) and expr.name == "*":
            names = _read_names(body)
        else:
            names = _read_names(expr)
        signals = _signals_for(names, scope)
        if not signals and kind != "change":
            # A named edge whose expression could not be resolved: fall back
            # to a change event so that the process still makes progress.
            signals = _signals_for(_read_names(expr), scope)
        triggers.extend((kind, signal) for signal in signals)
    # De-duplicate while preserving order.
    seen: set[tuple[str, str]] = set()
    unique: list[tuple[str, Signal]] = []
    for kind, signal in triggers:
        key = (kind, signal.path)
        if key not in seen:
            seen.add(key)
            unique.append((kind, signal))
    return unique


# ---------------------------------------------------------------------- #
# Process construction
# ---------------------------------------------------------------------- #
def build_processes(kernel: "Kernel") -> None:
    for instance in kernel.design.instances:
        scope = Scope(instance=instance)
        region = "reactive" if instance.module.kind == "program" else "active"
        for item in instance.continuous_assigns:
            process = kernel.add_process(f"{instance.path}.assign",
                                         make_continuous_generator(item, scope, kernel),
                                         region=region)
            process.location = item.loc
            process.scope_path = instance.path
        for item in instance.procedural_blocks:
            if item.kind == "final":
                process = Process(kernel, f"{instance.path}.final",
                                  make_block_generator(item, scope, kernel),
                                  region=region)
                process.location = item.loc
                process.scope_path = instance.path
                kernel.finalizers.append(process)
                continue
            process = kernel.add_process(f"{instance.path}.{item.kind}",
                                         make_block_generator(item, scope, kernel),
                                         region=region)
            process.location = item.loc
            process.scope_path = instance.path
        for item in instance.assertions:
            process = kernel.add_process(f"{instance.path}.{item.kind}",
                                         make_assertion_generator(item, scope, kernel))
            process.location = item.loc
            process.scope_path = instance.path
        for handle, group in instance.covergroups.items():
            if group.clock is None:
                continue
            kind, expr = group.clock
            signal = instance.signals[expr.name]

            def sampler(target=instance, name=handle, edge=kind, clock=signal):
                while True:
                    yield EventWait([(edge, clock)])
                    kernel.functional_coverage.sample(target, name)

            kernel.add_process(f"{instance.path}.{handle}.covergroup", sampler())


def make_continuous_generator(item: A.ContinuousAssign, scope: Scope, kernel: "Kernel"):
    def generator():
        ev = Evaluator(scope, kernel)
        first = True
        while True:
            value = ev.eval(item.value)
            try:
                write_lvalue(item.target, value, scope, kernel, driver=item, blocking=False)
            except ValueError as exc:
                kernel.report_error(str(exc))
                return
            # Only the right-hand side makes this process sensitive; including
            # the target would create a zero-delay self-triggering loop.
            names = _read_names(item.value)
            triggers = [("change", sig) for sig in _signals_for(names, scope)]
            if first:
                # Other continuous drivers may have resolved signals before this
                # process installed its listeners; re-evaluate in the inactive
                # region once so initial values are not missed.
                first = False
                yield DelayWait(0)
            elif item.delay is not None:
                yield DelayWait(kernel.delay_to_fs(ev.eval(item.delay)))
            elif triggers:
                yield EventWait(triggers)
            else:
                # A constant RHS has no sensitivity: drive it once and stop.
                return
    return generator()


def make_block_generator(item: A.ProceduralBlock, scope: Scope, kernel: "Kernel"):
    def generator():
        first = True
        while True:
            if item.event is not None:
                triggers = build_triggers(item.event.events, scope, item.body)
                if triggers:
                    yield EventWait(triggers)
                else:
                    yield DelayWait(kernel.time_unit_fs)
            elif item.kind in ("always", "always_comb", "always_latch"):
                from .ast import walk_stmt

                has_delay = any(isinstance(stmt, (A.DelayStmt, A.EventControl)) for stmt in walk_stmt(item.body))
                if not first and not has_delay:
                    names = _read_names(item.body)
                    triggers = [("change", sig) for sig in _signals_for(names, scope)]
                    if triggers:
                        yield EventWait(triggers)
                    else:
                        yield DelayWait(kernel.time_unit_fs)
            yield from execute_stmt(item.body, scope, kernel)
            if item.kind in ("initial", "final"):
                return
            first = False
    return generator()


def make_assertion_generator(item: A.AssertionStmt, scope: Scope, kernel: "Kernel"):
    from .assertions import check_property

    def generator():
        ev = Evaluator(scope, kernel)
        if item.disable_iff is not None:
            def cancel_disabled():
                if ev.eval(item.disable_iff).to_uint():
                    state = kernel.property_state.get((id(item), id(scope.instance)))
                    if state is not None:
                        state["pending"] = 0
                        state["expr"] = None
                        state["samples"].clear()
            for signal in _signals_for(_read_names(item.disable_iff), scope):
                signal.add_listener(cancel_disabled)
        while True:
            if item.is_property and item.clock is not None:
                kind, expr = item.clock
                signals = _signals_for(_read_names(expr), scope)
                if signals:
                    yield EventWait([(kind, sig) for sig in signals])
                else:
                    yield DelayWait(kernel.time_unit_fs)
                check_property(item, scope, kernel)
            else:
                ev.eval(item.expr)
                names = _read_names(item.expr)
                signals = [("change", sig) for sig in _signals_for(names, scope)]
                if signals:
                    yield EventWait(signals)
                else:
                    yield DelayWait(kernel.time_unit_fs)
    return generator()
