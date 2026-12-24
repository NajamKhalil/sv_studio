"""Elaboration: build the module instance tree and wire up ports."""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from typing import Any

from . import ast as A
from .context import Scope
from .diagnostics import DiagnosticBag
from .expressions import Evaluator
from .logic import Bits
from .signals import Memory, REG_KINDS, Signal
from .collections import Collection

DEFAULT_TIMESCALE = (1, "ns", 1, "ps")


@dataclass
class Instance:
    module: A.ModuleDef
    name: str
    parent: "Instance | None"
    design: "Design"
    path: str
    signals: dict[str, Signal] = field(default_factory=dict)
    memories: dict[str, Memory] = field(default_factory=dict)
    collections: dict[str, Collection] = field(default_factory=dict)
    strings: dict[str, Bits] = field(default_factory=dict)
    params: dict[str, Bits] = field(default_factory=dict)
    objects: dict[str, "ClassObject | None"] = field(default_factory=dict)
    object_types: dict[str, str] = field(default_factory=dict)
    events: dict[str, object] = field(default_factory=dict)
    resources: dict[str, object] = field(default_factory=dict)
    imported_values: dict[str, Bits] = field(default_factory=dict)
    children: dict[str, "Instance"] = field(default_factory=dict)
    functions: dict[str, A.FunctionDecl] = field(default_factory=dict)
    tasks: dict[str, A.TaskDecl] = field(default_factory=dict)
    dpi_imports: dict[str, A.DPIImport] = field(default_factory=dict)
    procedural_blocks: list[A.ProceduralBlock] = field(default_factory=list)
    continuous_assigns: list[A.ContinuousAssign] = field(default_factory=list)
    assertions: list[A.AssertionStmt] = field(default_factory=list)
    timing_checks: list[A.TimingCheck] = field(default_factory=list)
    covergroups: dict[str, A.CovergroupDecl] = field(default_factory=dict)

    typedefs: dict[str, A.TypeSpec] = field(default_factory=dict)
    enum_values: dict[str, Bits] = field(default_factory=dict)
    struct_types: dict[str, dict] = field(default_factory=dict)
    signal_types: dict[str, str] = field(default_factory=dict)

    @property
    def root(self) -> "Instance":
        return self.design.top

    def __repr__(self) -> str:
        return f"Instance({self.path})"


@dataclass
class Design:
    modules: dict[str, A.ModuleDef]
    top: Instance
    instances: list[Instance]
    all_signals: list[Signal]
    time_unit: str
    time_precision: str
    time_unit_multiplier: int = 1
    package_constants: dict[str, dict[str, Bits]] = field(default_factory=dict)
    classes: dict[str, A.ClassDef] = field(default_factory=dict)

    @property
    def all_memories(self) -> list[Memory]:
        """Return every elaborated static memory in deterministic order."""
        return [memory for instance in self.instances
                for memory in instance.memories.values()]

    def memory_by_path(self, path: str) -> Memory | None:
        """Resolve a hierarchical memory name with optional top/$root prefix."""
        text = path.replace("$root.", "").replace("$root", "").strip(".")
        parts = [part for part in text.split(".") if part]
        if parts and parts[0] == self.top.name:
            parts = parts[1:]
        wanted = ".".join(parts)
        for instance in self.instances:
            if instance.path == self.top.path:
                relative = ""
            elif instance.path.startswith(self.top.path + "."):
                relative = instance.path[len(self.top.path) + 1:]
            else:
                relative = instance.path
            for memory in instance.memories.values():
                full = f"{relative}.{memory.name}" if relative else memory.name
                if wanted in (full, memory.path):
                    return memory
        return None

    def signal_by_path(self, path: str) -> Signal | None:
        parts = [part for part in path.replace("$root.", "").split(".") if part]
        if parts and parts[0] == self.top.name:
            parts = parts[1:]
        inst = self.top
        for count in range(len(parts), 0, -1):
            full = ".".join(parts[:count])
            signal = inst.signals.get(full)
            if signal is not None and count == len(parts):
                return signal
            child = inst.children.get(parts[0])
            if child is None:
                break
            inst = child
            parts = parts[1:]
            if not parts:
                break
        return inst.signals.get(".".join(parts)) if parts else None


def transform_ast(node: Any, transform) -> Any:
    """Copy an AST subtree, applying *transform* to every identifier."""
    if isinstance(node, A.Identifier):
        return transform(node)
    if isinstance(node, A.Node):
        changes: dict[str, Any] = {}
        for field_info in fields(node):
            if field_info.name == "loc":
                continue
            changes[field_info.name] = transform_ast(getattr(node, field_info.name), transform)
        return replace(node, **changes)
    if isinstance(node, list):
        return [transform_ast(value, transform) for value in node]
    if isinstance(node, tuple):
        return tuple(transform_ast(value, transform) for value in node)
    return node


def substitute_bindings(node: Any, bindings: dict[str, int]) -> Any:
    """Replace genvar identifiers with literal values in an AST subtree."""

    def transform(ident: A.Identifier) -> Any:
        if ident.name in bindings:
            return A.Literal(value=Bits.from_int(bindings[ident.name], 32), loc=ident.loc)
        return ident

    return transform_ast(node, transform)


def declared_names(items: list[A.ModuleItem]) -> set[str]:
    """Names introduced directly by a generate branch."""
    names: set[str] = set()
    for item in items:
        if isinstance(item, A.Decl):
            names.update(item.names)
        elif isinstance(item, A.InstanceDecl):
            names.update(name for name, _ in item.instances)
        elif isinstance(item, (A.FunctionDecl, A.TaskDecl)):
            names.add(item.name)
    return names


def qualify_name(name: str, prefix: str, names: set[str]) -> str:
    head, sep, tail = name.partition(".")
    if head not in names:
        return name
    qualified = f"{prefix}.{head}" if prefix else head
    return qualified + (sep + tail if sep else "")


def qualify_item(item: A.ModuleItem, prefix: str, names: set[str]) -> A.ModuleItem:
    """Scope declarations from an unrolled generate branch under *prefix*."""
    if not prefix or not names:
        return item

    def transform(ident: A.Identifier) -> A.Identifier:
        new_name = qualify_name(ident.name, prefix, names)
        return ident if new_name == ident.name else replace(ident, name=new_name)

    qualified = transform_ast(item, transform)
    if isinstance(qualified, A.Decl):
        qualified.names = [qualify_name(name, prefix, names) for name in qualified.names]
    if isinstance(qualified, A.InstanceDecl):
        qualified.instances = [(qualify_name(name, prefix, names), range_) for name, range_ in qualified.instances]
    if isinstance(qualified, A.GenerateDecl):
        # Nested generate bodies are qualified by their own branch prefix.
        qualified.items = item.items
    return qualified


def join_prefix(prefix: str, part: str) -> str:
    return f"{prefix}.{part}" if prefix else part


class Elaborator:
    def __init__(
        self,
        sources: list[A.SourceFile],
        top: str | None = None,
        param_overrides: dict[str, int] | None = None,
        timescale: tuple[int, str, int, str] | None = None,
        diag: DiagnosticBag | None = None,
    ):
        self.sources = sources
        self.requested_top = top
        self.param_overrides = dict(param_overrides or {})
        self.timescale = timescale
        self.design_timescale: tuple[int, str, int, str] | None = None
        self.diag = diag if diag is not None else DiagnosticBag()
        self.modules: dict[str, A.ModuleDef] = {}
        self.instances: list[Instance] = []
        self.signals: list[Signal] = []

    # ------------------------------------------------------------------ #
    def elaborate(self) -> Design:
        package_defs: dict[str, A.PackageDef] = {}
        classes: dict[str, A.ClassDef] = {}
        uses_uvm = any(
            item.package == "uvm_pkg"
            for source in self.sources
            for item in (*source.imports, *(imp for module in source.modules
                                             for imp in (*module.imports, *module.items)
                                             if isinstance(imp, A.ImportDecl)))
        )
        if uses_uvm:
            from .uvm import builtin_classes
            from .uvm import UVM_CLASS_NAMES
            package_defs["uvm_pkg"] = A.PackageDef(name="uvm_pkg")
            classes.update((cls.name, cls) for cls in builtin_classes())
        for source in self.sources:
            for cls in source.classes:
                if (uses_uvm and cls.base in UVM_CLASS_NAMES and
                        not any(item.package == "uvm_pkg" for item in source.imports)):
                    self.diag.error(f"class {cls.name!r} requires a local import uvm_pkg::*",
                                    cls.loc)
                if cls.name in classes:
                    self.diag.error(f"duplicate class {cls.name!r}", cls.loc)
                else:
                    classes[cls.name] = cls
            for package in source.packages:
                if package.name in package_defs:
                    self.diag.error(f"duplicate package {package.name!r}", package.loc)
                else:
                    package_defs[package.name] = package
            for module in source.modules:
                if module.name in self.modules:
                    self.diag.warning(f"duplicate module definition {module.name!r} ignored", module.loc)
                else:
                    self.modules[module.name] = module
        for name, cls in classes.items():
            if cls.base and cls.base not in classes:
                self.diag.error(f"class {name!r} extends unknown class {cls.base!r}", cls.loc)
            seen = {name}
            base = cls.base
            while base in classes and base not in seen:
                seen.add(base)
                base = classes[base].base
            if base in seen:
                self.diag.error(f"inheritance cycle involving class {name!r}", cls.loc)
            for decl in cls.fields:
                if decl.kind not in ("bit", "logic", "reg", "byte", "shortint",
                                     "int", "integer", "longint", "time") or (
                        decl.array is not None or decl.container or decl.type_name or decl.type_spec):
                    self.diag.error("only integral scalar/vector class fields are supported", decl.loc)
        self.diag.raise_if_errors()
        from .objects import lineage
        from .randomization import constraint_references
        for cls in classes.values():
            inherited = lineage(classes, cls.name)
            names: set[str] = set()
            for parent in inherited:
                for decl in parent.fields:
                    for name in decl.names:
                        if name in names:
                            self.diag.error(f"class field shadowing {name!r} is not implemented",
                                            decl.loc)
                        names.add(name)
            if any(decl.random_mode == "randc" for parent in inherited for decl in parent.fields):
                if any(parent.constraints for parent in inherited):
                    self.diag.error("randc with constraints is not implemented", cls.loc)
            for constraint in cls.constraints:
                for expr in constraint.expressions:
                    try:
                        constraint_references(expr, names)
                    except ValueError as exc:
                        self.diag.error(str(exc), expr.loc)
        self.diag.raise_if_errors()
        if not self.modules:
            self.diag.error("no modules found in the source files")
            raise ValueError("no modules found")
        top_name = self.requested_top or self.select_top()
        if top_name not in self.modules:
            self.diag.error(f"top module {top_name!r} was not found")
            raise ValueError(f"top module {top_name!r} was not found")
        if self.modules[top_name].kind == "interface":
            self.diag.error(f"top {top_name!r} is an interface, not a module")
            raise ValueError(f"top {top_name!r} is an interface")
        timescale = self.timescale or self.modules[top_name].timescale or DEFAULT_TIMESCALE
        self.design_timescale = timescale
        design = Design(
            modules=self.modules,
            top=None,  # type: ignore[arg-type]
            instances=self.instances,
            all_signals=self.signals,
            time_unit=timescale[1],
            time_precision=timescale[3],
            time_unit_multiplier=timescale[0],
            classes=classes,
        )
        for name, package in package_defs.items():
            values: dict[str, Bits] = {}
            for param in package.params:
                if param.name in values:
                    self.diag.error(f"duplicate package constant {name}::{param.name}", param.loc)
                    continue
                value = Evaluator(Scope(locals_=values)).eval(param.expr)
                if not value.is_fully_known:
                    self.diag.error(f"package constant {name}::{param.name} must be known", param.loc)
                    continue
                if param.range is not None:
                    width = Evaluator(Scope(locals_=values)).eval_range(param.range)
                    value = value.resize(width, param.signed)
                elif param.signed:
                    value = value.as_signed()
                values[param.name] = value
            design.package_constants[name] = values
        self.diag.raise_if_errors()
        for module in self.modules.values():
            def validate_package_reference(ident: A.Identifier) -> A.Identifier:
                if "::" in ident.name:
                    package, _, member = ident.name.partition("::")
                    if member not in design.package_constants.get(package, {}):
                        self.diag.error(f"unknown package constant {ident.name!r}", ident.loc)
                return ident

            transform_ast([module.params, module.items], validate_package_reference)
        self.diag.raise_if_errors()
        top = self.create_instance(self.modules[top_name], top_name, None, "", design,
                                    self.param_overrides, [])
        design.top = top
        self.diag.raise_if_errors()
        if not self.instances:
            self.diag.error("elaboration produced no instances")
            raise ValueError("elaboration produced no instances")
        return design

    def select_top(self) -> str:
        instantiated: set[str] = set()
        for module in self.modules.values():
            for item in module.items:
                if isinstance(item, A.InstanceDecl):
                    instantiated.add(item.module)
        candidates = [name for name, module in self.modules.items()
                      if module.kind == "module" and name not in instantiated]
        if not candidates:
            candidates = [name for name, module in self.modules.items() if module.kind == "module"]
        if not candidates:
            raise ValueError("no top module found (interfaces cannot be top modules)")
        if len(candidates) > 1:
            self.diag.warning(f"multiple possible top modules ({', '.join(candidates)}); using {candidates[0]}")
        return candidates[0]

    # ------------------------------------------------------------------ #
    def create_instance(
        self,
        module: A.ModuleDef,
        name: str,
        parent: Instance | None,
        path: str,
        design: Design,
        overrides: dict[str | int, int] | None,
        connections: list[tuple[str | None, A.Expr | None]],
    ) -> Instance:
        overrides = dict(overrides or {})
        instance = Instance(module=module, name=name, parent=parent, design=design,
                            path=f"{path}.{name}" if path else name)
        self.instances.append(instance)
        scope = Scope(instance=instance)
        imports = [*module.imports, *(item for item in module.items
                                      if isinstance(item, A.ImportDecl))]
        explicit: dict[str, Bits] = {}
        wildcard: dict[str, Bits] = {}
        origins: dict[str, str] = {}
        for item in imports:
            members = design.package_constants.get(item.package)
            if members is None:
                self.diag.error(f"unknown package {item.package!r}", item.loc)
                continue
            if item.member == "*":
                for key, value in members.items():
                    if key in origins and origins[key] != item.package:
                        self.diag.error(f"ambiguous wildcard import {key!r}", item.loc)
                    wildcard[key] = value
                    origins[key] = item.package
            elif item.member not in members and not (
                    item.package == "uvm_pkg" and item.member in instance.design.classes):
                self.diag.error(f"package {item.package!r} has no constant {item.member!r}", item.loc)
            else:
                if item.member in explicit and explicit[item.member] != members[item.member]:
                    self.diag.error(f"ambiguous explicit import {item.member!r}", item.loc)
                explicit[item.member] = members[item.member]
        instance.imported_values.update(wildcard)
        instance.imported_values.update(explicit)
        self.diag.raise_if_errors()

        # Parameters, in declaration order so later defaults can use earlier ones.
        named_overrides = {key: value for key, value in overrides.items() if isinstance(key, str)}
        positional = [value for key, value in overrides.items() if not isinstance(key, str)]
        for index, param in enumerate(module.params):
            if param.name in self.param_overrides:
                value = Bits.from_int(int(self.param_overrides[param.name]), 32)
            elif param.name in named_overrides:
                value = Bits.from_int(int(named_overrides[param.name]), 32)
            elif index < len(positional):
                value = Bits.from_int(int(positional[index]), 32)
            else:
                value = Evaluator(scope).eval(param.expr)
            if param.range is not None:
                width = Evaluator(scope).eval_range(param.range)
                value = value.resize(width, param.signed)
            elif param.signed:
                value = value.as_signed()
            instance.params[param.name] = value

        flat_items = self.expand_generates(module.items, instance, scope)
        self.register_types(instance, flat_items, scope)
        for item in flat_items:
            if not isinstance(item, A.ParamDecl):
                continue
            if item.name in self.param_overrides:
                value = Bits.from_int(int(self.param_overrides[item.name]), 32)
            else:
                value = Evaluator(scope).eval(item.expr)
            if item.range is not None:
                width = Evaluator(scope).eval_range(item.range)
                value = value.resize(width, item.signed)
            elif item.signed:
                value = value.as_signed()
            instance.params[item.name] = value
        self.create_signals(instance, module, flat_items, scope)
        self.create_implicit_nets(instance, flat_items, scope)
        self.collect_items(instance, flat_items)
        self.connect_ports(instance, module, connections, parent, scope)
        return instance

    def type_layout(self, instance: Instance, spec: A.TypeSpec, scope: Scope) -> dict:
        from .expressions import declared_signed, declared_width
        ev = Evaluator(scope)
        if spec.kind == "user_type":
            if spec.name not in instance.typedefs:
                raise ValueError(f"{spec.loc}: unknown typedef {spec.name!r}")
            return instance.struct_types[spec.name]
        if spec.kind == "enum":
            if spec.base_kind not in ("bit", "logic", "reg", "byte", "shortint", "int", "integer", "longint"):
                raise ValueError(f"{spec.loc}: unsupported enum base {spec.base_kind!r}")
            width = declared_width(spec.base_kind, spec.base_range, ev)
            signed = declared_signed(spec.base_kind, spec.base_signed)
            value = -1
            values: dict[str, Bits] = {}
            for member in spec.enum_members:
                if member.name in instance.enum_values or member.name in values:
                    raise ValueError(f"{member.loc}: duplicate enum member {member.name}")
                if member.value is not None:
                    raw = ev.eval(member.value)
                    if not raw.is_fully_known:
                        raise ValueError(f"{member.loc}: enum value must be known")
                    value = raw.to_int(signed=True)
                else:
                    value += 1
                bits = Bits.from_int(value, width)
                values[member.name] = bits.as_signed() if signed else bits
                instance.enum_values[member.name] = values[member.name]
            return dict(kind="enum", width=width, signed=signed, values=values)
        if spec.kind in ("struct", "union"):
            if not spec.packed:
                raise ValueError(f"{spec.loc}: only packed struct/union is supported")
            parts = []
            for member in spec.members:
                if member.array is not None or member.container:
                    raise ValueError(f"{member.loc}: unpacked members are not supported")
                if member.type_name:
                    nested = self.type_layout(instance, A.TypeSpec(kind="user_type", name=member.type_name), scope)
                    width = nested["width"]
                    signed = nested["signed"]
                elif member.type_spec:
                    nested = self.type_layout(instance, member.type_spec, scope)
                    width = nested["width"]
                    signed = nested["signed"]
                elif member.kind in ("logic", "reg", "bit", "byte", "shortint", "int", "integer", "longint", "time"):
                    nested = None
                    width = declared_width(member.kind, member.range, ev)
                    signed = declared_signed(member.kind, member.signed)
                else:
                    raise ValueError(f"{member.loc}: unsupported packed member type {member.kind!r}")
                parts.append((member.names[0], width, signed, nested))
            total = sum(width for _, width, _, _ in parts) if spec.kind == "struct" else max(
                (width for _, width, _, _ in parts), default=0)
            if total < 1:
                raise ValueError(f"{spec.loc}: empty packed {spec.kind}")
            if spec.kind == "union" and any(width != total for _, width, _, _ in parts):
                raise ValueError(f"{spec.loc}: packed union members must have equal widths")
            offset = total
            fields = {}
            for name, width, signed, nested in parts:
                if name in fields:
                    raise ValueError(f"{spec.loc}: duplicate field {name!r}")
                offset = offset - width if spec.kind == "struct" else total - width
                fields[name] = dict(lsb=offset, width=width, signed=signed, nested=nested)
            return dict(kind=spec.kind, width=total, signed=spec.signed, fields=fields)
        if spec.kind in ("bit", "logic", "reg", "byte", "shortint", "int", "integer", "longint", "time"):
            return dict(kind=spec.kind, width=declared_width(spec.kind, spec.range, ev),
                        signed=declared_signed(spec.kind, spec.signed))
        raise ValueError(f"{spec.loc}: unsupported typedef type {spec.kind!r}")

    def register_types(self, instance: Instance, items: list[A.ModuleItem], scope: Scope) -> None:
        for item in items:
            if isinstance(item, A.Typedef):
                if item.name in instance.typedefs:
                    raise ValueError(f"{item.loc}: duplicate typedef {item.name!r}")
                instance.typedefs[item.name] = item.type_spec
                layout = self.type_layout(instance, item.type_spec, scope)
                instance.struct_types[item.name] = layout
                instance.enum_values.update(layout.get("values", {}))
            elif isinstance(item, A.Decl) and item.type_spec:
                layout = self.type_layout(instance, item.type_spec, scope)
                instance.struct_types.update({name: layout for name in item.names})
                instance.enum_values.update(layout.get("values", {}))

    def create_signals(self, instance: Instance, module: A.ModuleDef, items: list[A.ModuleItem], scope: Scope) -> None:
        declarations: dict[str, A.Decl] = {}
        for item in items:
            if isinstance(item, A.Decl):
                for decl_name in item.names:
                    declarations[decl_name] = item

        for port in module.ports:
            decl = declarations.get(port.name)
            kind = port.kind or (decl.kind if decl else "wire")
            if kind == "class":
                raise ValueError(f"{port.loc}: class-typed ports are not supported")
            if not port.kind and decl is None:
                if port.default_nettype == "none":
                    self.diag.error(f"implicit net {port.name!r} forbidden by `default_nettype none", port.loc)
                else:
                    kind = port.default_nettype
            range_ = port.range or (decl.range if decl else None)
            signed = port.signed or (bool(decl and decl.signed))
            from .expressions import declared_width, declared_signed
            width = declared_width(kind, range_, Evaluator(scope))
            signed = declared_signed(kind, signed)
            initial = decl.init if decl else port.default
            self.add_signal(instance, port.name, width, signed, kind, initial, scope)

        for item in items:
            if not isinstance(item, A.Decl):
                continue
            for name in item.names:
                if name in instance.signals or name in instance.memories:
                    continue
                if item.kind == "genvar":
                    continue
                if item.kind == "event":
                    if item.init is not None or item.array or item.range:
                        raise ValueError(f"{item.loc}: event initializers/arrays are unsupported")
                    from .synchronization import NamedEvent
                    instance.events[name] = NamedEvent(f"{instance.path}.{name}")
                    continue
                if item.kind in ("mailbox", "semaphore"):
                    from .synchronization import Resource
                    if not isinstance(item.init, A.NewObject) or len(item.init.args) > 1:
                        raise ValueError(f"{item.loc}: {item.kind} requires new() or new(count)")
                    count = (Evaluator(scope).integer(item.init.args[0]) if item.init.args else
                             (0 if item.kind == "mailbox" else 0))
                    if count is None:
                        raise ValueError(f"{item.loc}: {item.kind} count must be known")
                    instance.resources[name] = Resource(item.kind, count)
                    continue
                if item.kind == "class":
                    if item.type_name not in instance.design.classes:
                        raise ValueError(f"{item.loc}: unknown class {item.type_name!r}")
                    if item.array or item.container or item.init is not None:
                        raise ValueError(f"{item.loc}: class arrays/initializers are not supported")
                    instance.object_types[name] = item.type_name
                    instance.objects[name] = None
                    continue
                if item.container:
                    if item.type_name or item.type_spec:
                        raise ValueError(f"{item.loc}: arrays of user-defined types are not supported")
                    from .expressions import make_collection
                    instance.collections[name] = make_collection(item, Evaluator(scope))
                    continue
                if item.kind == "string":
                    if item.array is not None or item.range is not None:
                        raise ValueError(f"{item.loc}: string arrays and packed string declarations are unsupported")
                    instance.strings[name] = Evaluator(scope).eval(item.init) if item.init else Bits("0")
                    continue
                from .expressions import declared_width, declared_signed
                layout = (self.type_layout(instance, A.TypeSpec(kind="user_type", name=item.type_name), scope)
                          if item.type_name else instance.struct_types.get(name)
                          if item.type_spec else None)
                width = layout["width"] if layout else declared_width(item.kind, item.range, Evaluator(scope))
                signed = layout["signed"] if layout else declared_signed(item.kind, item.signed)
                if layout:
                    instance.struct_types[name] = layout
                    instance.signal_types[name] = item.type_name or name
                    if item.container or item.array is not None:
                        raise ValueError(f"{item.loc}: arrays of user-defined types are not supported")
                if item.array is not None:
                    left = Evaluator(scope).eval(item.array.left).to_uint()
                    right = Evaluator(scope).eval(item.array.right).to_uint()
                    if left is None or right is None:
                        left, right = 0, 0
                    self.add_memory(instance, name, width, left, right)
                    continue
                self.add_signal(instance, name, width, signed, "logic" if layout else item.kind, item.init, scope)

        for item in items:
            if isinstance(item, A.Decl) and item.container and item.init is not None:
                for name in item.names:
                    instance.collections[name].assign(Evaluator(scope).array_value(item.init))

    def create_implicit_nets(self, instance: Instance, items: list[A.ModuleItem], scope: Scope) -> None:
        """Infer scalar nets only in the language's implicit-net contexts.

        Continuous-assignment RHS expressions and procedural references do not
        declare nets. Explicit declarations have already been collected.
        """
        rejected: set[str] = set()

        def declare(ident: A.Identifier) -> A.Identifier:
            name = ident.name
            if ("." in name or name.startswith("$") or name in instance.signals
                     or name in instance.memories or name in instance.collections
                     or name in instance.strings or name in instance.params
                     or name in instance.objects):
                return ident
            if ident.default_nettype == "none":
                self.diag.error(f"implicit net {name!r} forbidden by `default_nettype none", ident.loc)
                rejected.add(name)
            else:
                self.add_signal(instance, name, 1, False, ident.default_nettype, None, scope)
            return ident

        for item in items:
            if isinstance(item, A.ContinuousAssign):
                # Only a bare identifier (or concatenation of bare identifiers)
                # can introduce a continuous-assignment destination net.
                targets = item.target.items if isinstance(item.target, A.Concat) else [item.target]
                for target in targets:
                    if isinstance(target, A.Identifier):
                        declare(target)
                if item.primitive:
                    transform_ast(item.value, declare)
            elif isinstance(item, A.InstanceDecl):
                for _, expr in item.connections:
                    transform_ast(expr, declare)

        # `none must also prevent unresolved references from silently reaching
        # the evaluator's X fallback. These contexts never create implicit nets.
        known = (set(instance.signals) | set(instance.memories) | set(instance.params)
                  | set(instance.objects)
                  | set(instance.imported_values)
                 | set(instance.collections) | set(instance.strings) | set(instance.enum_values)
                 | declared_names(items) | {instance.name, instance.module.name})

        def validate(node: Any, names: set[str]) -> None:
            if isinstance(node, A.Identifier):
                if (node.default_nettype == "none" and node.name not in names
                        and node.name not in rejected and "." not in node.name
                        and not node.name.startswith("$") and node.name != "*"):
                    self.diag.error(
                        f"undeclared identifier {node.name!r} under `default_nettype none", node.loc)
            elif isinstance(node, (A.FunctionDecl, A.TaskDecl)):
                local = names | {node.name} | {name for arg in node.args for name in arg.names}
                validate(node.body, local)
            elif isinstance(node, A.Block):
                local = names | {name for stmt in node.statements if isinstance(stmt, A.DeclStmt)
                                 for decl in stmt.declarations for name in decl.names}
                validate(node.statements, local)
            elif isinstance(node, A.ForeachStmt):
                validate(node.body, names | {node.index})
            elif isinstance(node, A.ForStmt) and isinstance(node.init, A.DeclStmt):
                local = names | {name for decl in node.init.declarations for name in decl.names}
                for child in (node.init, node.cond, node.step, node.body):
                    validate(child, local)
            elif isinstance(node, A.Node):
                for field_info in fields(node):
                    validate(getattr(node, field_info.name), names)
            elif isinstance(node, (list, tuple)):
                for child in node:
                    validate(child, names)

        validate(items, known)

    def add_signal(
        self,
        instance: Instance,
        name: str,
        width: int,
        signed: bool,
        kind: str,
        initial: A.Expr | None,
        scope: Scope,
    ) -> None:
        value = Evaluator(scope).eval(initial) if initial is not None else None
        signal = Signal(name=name, width=width, signed=signed, kind=kind or "wire",
                        initial=value, path=f"{instance.path}.{name}")
        instance.signals[name] = signal
        self.signals.append(signal)

    def add_memory(self, instance: Instance, name: str, width: int, left: int, right: int) -> None:
        mem = Memory(name=name, width=width, left=left, right=right, path=f"{instance.path}.{name}")
        instance.memories[name] = mem

    def collect_items(self, instance: Instance, items: list[A.ModuleItem]) -> None:
        groups = {item.name: item for item in items if isinstance(item, A.CovergroupDecl)}
        for item in items:
            if isinstance(item, A.ProceduralBlock):
                instance.procedural_blocks.append(item)
            elif isinstance(item, A.ContinuousAssign):
                instance.continuous_assigns.append(item)
            elif isinstance(item, A.AssertionDecl):
                if item.assertion is not None:
                    instance.assertions.append(item.assertion)
            elif isinstance(item, A.AssertionStmt):
                instance.assertions.append(item)
            elif isinstance(item, A.TimingCheck):
                if item.data not in instance.signals or item.reference not in instance.signals:
                    self.diag.error("timing check requires declared data and reference signals",
                                    item.loc)
                    continue
                try:
                    limit = Evaluator(Scope(instance=instance)).integer(item.limit)
                except (ValueError, TypeError) as exc:
                    self.diag.error(f"timing check limit must be constant: {exc}", item.loc)
                    continue
                if limit is None or limit < 0:
                    self.diag.error("timing check limit must be a known nonnegative constant", item.loc)
                    continue
                instance.timing_checks.append(item)
            elif isinstance(item, A.CovergroupHandle):
                group = groups.get(item.type_name)
                if group is None or item.name in instance.covergroups:
                    self.diag.error(f"unknown covergroup type or duplicate handle {item.name!r}", item.loc)
                else:
                    for point in group.points:
                        if point.signal not in instance.signals:
                            self.diag.error(f"unknown coverpoint signal {point.signal!r}", point.loc)
                    if group.clock is not None:
                        clock_expr = group.clock[1]
                        if not isinstance(clock_expr, A.Identifier) or clock_expr.name not in instance.signals:
                            self.diag.error("covergroup clock requires a declared signal", group.loc)
                    instance.covergroups[item.name] = group
            elif isinstance(item, A.FunctionDecl):
                if item.name in instance.dpi_imports:
                    self.diag.error(f"function {item.name!r} conflicts with DPI import", item.loc)
                instance.functions[item.name] = item
            elif isinstance(item, A.TaskDecl):
                if item.name in instance.dpi_imports:
                    self.diag.error(f"task {item.name!r} conflicts with DPI import", item.loc)
                instance.tasks[item.name] = item
            elif isinstance(item, A.DPIImport):
                if item.name in instance.functions or item.name in instance.tasks or item.name in instance.dpi_imports:
                    self.diag.error(f"duplicate DPI import {item.name!r}", item.loc)
                else:
                    instance.dpi_imports[item.name] = item
            elif isinstance(item, A.InstanceDecl):
                self.instantiate_child(instance, item)

    def instantiate_child(self, parent: Instance, item: A.InstanceDecl) -> None:
        if item.module not in self.modules:
            self.diag.error(f"module {item.module!r} instantiated but never defined", item.loc)
            return
        child_module = self.modules[item.module]
        scope = Scope(instance=parent)
        overrides: dict[str | int, int] = {}
        for index, (name, expr) in enumerate(item.params):
            value = Evaluator(scope).eval(expr).to_uint() or 0
            overrides[name if name is not None else index] = value
        for name, range_ in item.instances:
            indices: list[int | None] = [None]
            if range_ is not None:
                left = Evaluator(scope).eval(range_.left).to_uint()
                right = Evaluator(scope).eval(range_.right).to_uint()
                if left is not None and right is not None:
                    step = 1 if left <= right else -1
                    indices = list(range(left, right + step, step))
            for index in indices:
                inst_name = f"{name}[{index}]" if index is not None else name
                child = self.create_instance(child_module, inst_name, parent, parent.path, parent.design,
                                             overrides, item.connections)
                parent.children[inst_name] = child

    def connect_ports(
        self,
        instance: Instance,
        module: A.ModuleDef,
        connections: list[tuple[str | None, A.Expr | None]],
        parent: Instance | None,
        scope: Scope,
    ) -> None:
        if parent is None:
            return
        ports = {port.name: port for port in module.ports}
        positional = [port.name for port in module.ports]
        for conn_name, expr in connections:
            if conn_name is None and expr is None and not positional:
                continue
            if conn_name == "*" or (conn_name is None and expr is None and len(connections) == 1):
                for port_name, port in ports.items():
                    self.bind_port(instance, parent, port, A.Identifier(name=port_name))
                positional.clear()
                continue
            if conn_name is not None:
                port = ports.get(conn_name)
                if port is None:
                    self.diag.error(f"port {conn_name!r} not found in module {module.name}", None)
                    continue
            elif positional:
                port_name = positional.pop(0)
                port = ports[port_name]
            else:
                continue
            if expr is None:
                continue
            self.bind_port(instance, parent, port, expr)

    def bind_port(self, instance: Instance, parent: Instance, port: A.Port, expr: A.Expr) -> None:
        child_path = f"{instance.path}.{port.name}"
        child_ref = A.Identifier(name=child_path)
        if port.direction in ("input", "inout"):
            parent.continuous_assigns.append(A.ContinuousAssign(target=child_ref, value=expr))
        if port.direction in ("output", "inout"):
            parent.continuous_assigns.append(A.ContinuousAssign(target=expr, value=child_ref))

    # ------------------------------------------------------------------ #
    def expand_generates(
        self,
        items: list[A.ModuleItem],
        instance: Instance,
        scope: Scope,
        prefix: str = "",
    ) -> list[A.ModuleItem]:
        """Unroll generate constructs and scope each branch by its label."""
        # Only declarations made inside this generate branch belong to its
        # scope; names from the enclosing module must stay unqualified.
        local_names = declared_names(items)
        result: list[A.ModuleItem] = []
        for item in items:
            if not isinstance(item, A.GenerateDecl):
                result.append(qualify_item(item, prefix, local_names))
                continue
            evaluator = Evaluator(scope)
            label = item.label or "genblk"
            if item.kind == "for" and item.genvar:
                gen_scope = scope.child()
                init_value = (
                    evaluator.eval(item.init.value)
                    if isinstance(item.init, A.Assign) and item.init.value is not None
                    else evaluator.eval(item.init)
                )
                current = init_value.to_uint() or 0
                gen_scope.genvars[item.genvar] = current
                gen_evaluator = Evaluator(gen_scope)
                step_stmt = item.step
                step_value = gen_evaluator.eval(step_stmt.value) if isinstance(step_stmt, A.Assign) else None
                step = (step_value.to_uint() if step_value is not None else None) or 1
                for _ in range(10000):
                    condition = gen_evaluator.eval(item.cond).to_uint()
                    if not condition:
                        break
                    substituted = substitute_bindings(item.items, {item.genvar: current})
                    branch_prefix = join_prefix(prefix, f"{label}[{current}]")
                    result.extend(
                        self.expand_generates(
                            substituted,
                            instance,
                            scope,
                            branch_prefix,
                        )
                    )
                    current += step
                    gen_scope.genvars[item.genvar] = current
            elif item.kind == "if":
                condition = evaluator.eval(item.cond).to_uint()
                if condition:
                    branch_prefix = join_prefix(prefix, label)
                    result.extend(
                        self.expand_generates(
                            item.items,
                            instance,
                            scope,
                            branch_prefix,
                        )
                    )
                else:
                    branch_prefix = join_prefix(prefix, label + "_else")
                    result.extend(
                        self.expand_generates(
                            item.else_items,
                            instance,
                            scope,
                            branch_prefix,
                        )
                    )
            else:
                branch_prefix = join_prefix(prefix, label)
                result.extend(
                    self.expand_generates(
                        item.items,
                        instance,
                        scope,
                        branch_prefix,
                    )
                )
        return result
