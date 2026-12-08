"""Small built-in UVM test-phase runtime; not the IEEE UVM library."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import ast as A
from .logic import Bits
from .objects import ClassObject, is_subclass, lineage, new_object

if TYPE_CHECKING:
    from .context import Scope
    from .kernel import Kernel


UVM_CLASS_NAMES = frozenset(("uvm_object", "uvm_component", "uvm_test", "uvm_phase"))


def builtin_classes() -> list[A.ClassDef]:
    return [
        A.ClassDef(name="uvm_object"),
        A.ClassDef(name="uvm_component", base="uvm_object"),
        A.ClassDef(name="uvm_test", base="uvm_component"),
        A.ClassDef(name="uvm_phase", base="uvm_object"),
    ]


class UVMRuntime:
    """Run one named test through build/connect and an objection-held run phase."""

    def __init__(self, kernel: "Kernel"):
        self.kernel = kernel
        self.started = False
        self.objections = 0
        self.phase_object = ClassObject("uvm_phase")

    def choose_test(self, name: str) -> str:
        classes = self.kernel.design.classes
        candidates = [key for key in classes if key not in UVM_CLASS_NAMES
                      and is_subclass(classes, key, "uvm_test")]
        if name:
            if name not in candidates:
                raise ValueError(f"UVM test {name!r} is not a registered uvm_test subclass")
            return name
        if len(candidates) != 1:
            raise ValueError("run_test requires a test name when there is not exactly one uvm_test subclass")
        return candidates[0]

    @staticmethod
    def callback(obj: ClassObject, classes: dict[str, A.ClassDef],
                 name: str) -> A.FunctionDecl | A.TaskDecl | None:
        return next((method for cls in reversed(lineage(classes, obj.class_name))
                     for method in cls.methods if method.name == name), None)

    def phase_scope(self, parent: "Scope", obj: ClassObject, method) -> "Scope":
        if (len(method.args) != 1 or method.args[0].kind != "class"
                or method.args[0].type_name != "uvm_phase"
                or len(method.args[0].names) != 1):
            raise ValueError(f"{method.loc}: UVM phase callback requires one uvm_phase argument")
        child = parent.child()
        child.object_self = obj
        name = method.args[0].names[0]
        child.object_types[name] = "uvm_phase"
        child.objects[name] = self.phase_object
        return child

    def start(self, name: str, scope: "Scope") -> None:
        if self.started:
            raise ValueError("run_test may only be called once per simulation")
        self.started = True
        cls = self.choose_test(name)
        obj = new_object(cls, scope)
        from .statements import execute_stmt
        from .kernel import Process

        for phase in ("build_phase", "connect_phase"):
            method = self.callback(obj, scope.instance.design.classes, phase)
            if method is None:
                continue
            if not isinstance(method, A.FunctionDecl) or method.return_kind != "void":
                raise ValueError(f"{method.loc}: {phase} must be a void function")
            context = self.phase_scope(scope, obj, method)
            for wait in execute_stmt(method.body, context, self.kernel):
                if wait is not None:
                    raise ValueError(f"{method.loc}: {phase} cannot consume simulation time")

        run = self.callback(obj, scope.instance.design.classes, "run_phase")
        if run is None:
            return
        if not isinstance(run, A.TaskDecl):
            raise ValueError(f"{run.loc}: run_phase must be a task")
        context = self.phase_scope(scope, obj, run)

        def execute():
            for wait in execute_stmt(run.body, context, self.kernel):
                if wait is not None and self.objections == 0:
                    raise ValueError("run_phase must raise an objection before waiting")
                yield wait
            if self.objections:
                raise ValueError("run_phase ended with undropped objections")

        process = Process(self.kernel, f"uvm.{cls}.run_phase", execute())
        self.kernel.processes.append(process)
        process.start()

    def objection(self, phase: ClassObject, owner: ClassObject | None, raise_it: bool) -> Bits:
        if phase is not self.phase_object or owner is None:
            raise ValueError("UVM objection requires the current phase and a non-null owner")
        if raise_it:
            self.objections += 1
        else:
            if self.objections == 0:
                raise ValueError("UVM objection underflow")
            self.objections -= 1
            if self.objections == 0:
                self.kernel.finish_requested = True
        return Bits("0")
