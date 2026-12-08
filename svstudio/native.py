"""Opt-in C code generation for a narrow, checked two-state SV subset.

This emits standalone machine-code and object artifacts through a system C
toolchain. Unsupported HDL fails compilation; it never falls back to a
Python launcher or silently omits simulation behavior.
"""

from __future__ import annotations

import json
import hashlib
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from . import ast as A
from .compiler import Compilation
from .logic import Bits, FillBits


class NativeError(ValueError):
    pass


class NativeGenerator:
    def __init__(self, compilation: Compilation):
        self.design = compilation.design
        self.top = self.design.top
        if self.top.module.kind != "module":
            raise NativeError("native backend does not support program or interface tops")
        self.signals = {}
        self.processes: list[list[str]] = []
        if len(self.design.instances) != 1 or self.top.module.ports:
            raise NativeError("native backend currently requires one module without ports/instances")
        for item in self.top.module.items:
            if isinstance(item, A.Decl):
                if item.container or item.array or item.type_name or item.type_spec:
                    self.unsupported(item, "arrays and user-defined types")
                if item.kind != "bit" or item.signed:
                    self.unsupported(item, "only unsigned two-state bit variables")
                for name in item.names:
                    signal = self.top.signals.get(name)
                    if signal is None or not 1 <= signal.width <= 64 or name in self.signals:
                        self.unsupported(item, "signal width must be 1..64 with a unique name")
                    if item.init is not None and not isinstance(item.init, A.Literal):
                        self.unsupported(item, "nonconstant declaration initializer")
                    self.signals[name] = signal
            elif not isinstance(item, A.ProceduralBlock) or item.kind != "initial" or item.event:
                self.unsupported(item, "only initial processes and bit declarations")
        if not self.processes and not any(isinstance(x, A.ProceduralBlock) for x in self.top.module.items):
            raise NativeError("native backend requires an initial process")
        for item in self.top.module.items:
            if isinstance(item, A.ProceduralBlock):
                actions = []
                self.flatten(item.body, actions)
                self.processes.append(actions)

    @staticmethod
    def unsupported(node, description: str):
        raise NativeError(f"{node.loc}: native backend does not support {description}")

    def expr(self, node: A.Expr | None) -> str:
        if isinstance(node, A.Literal) and isinstance(node.value, Bits):
            value = node.value
            if isinstance(value, FillBits) or not value.is_fully_known or value.width > 64:
                self.unsupported(node, "unknown or >64-bit literal")
            return f"UINT64_C({value.to_uint()})"
        if isinstance(node, A.Identifier) and node.name in self.signals:
            return f"v_{list(self.signals).index(node.name)}"
        if isinstance(node, A.Unary) and node.op in ("~", "!", "-"):
            result = f"({node.op}{self.expr(node.operand)})"
            return result if node.op == "!" else f"({result} & UINT64_C({(1 << self.width(node)) - 1}))"
        if isinstance(node, A.Binary) and node.op in (
                "+", "-", "*", "&", "|", "^", "<<", ">>",
                "==", "!=", "<", "<=", ">", ">=", "&&", "||"):
            left, right = self.expr(node.left), self.expr(node.right)
            if node.op in ("<<", ">>"):
                return f"(({right}) >= 64 ? UINT64_C(0) : (({left} {node.op} {right}) & UINT64_C({(1 << self.width(node)) - 1})))"
            result = f"({left} {node.op} {right})"
            if node.op in ("+", "-", "*", "&", "|", "^"):
                return f"({result} & UINT64_C({(1 << self.width(node)) - 1}))"
            return result
        self.unsupported(node, f"expression {type(node).__name__ if node else 'None'}")

    def width(self, node: A.Expr) -> int:
        if isinstance(node, A.Literal) and isinstance(node.value, Bits):
            return node.value.width
        if isinstance(node, A.Identifier) and node.name in self.signals:
            return self.signals[node.name].width
        if isinstance(node, A.Unary):
            return self.width(node.operand)
        if isinstance(node, A.Binary):
            if node.op in ("==", "!=", "<", "<=", ">", ">=", "&&", "||"):
                return 1
            return min(64, max(self.width(node.left), self.width(node.right)))
        self.unsupported(node, "width of expression")

    def literal_number(self, node: A.Expr | None, description: str) -> int:
        if not isinstance(node, A.Literal) or not isinstance(node.value, Bits):
            self.unsupported(node, description)
        value = node.value.to_uint()
        if value is None:
            self.unsupported(node, description)
        return value

    def display(self, call: A.Call) -> list[str]:
        if not call.args or not isinstance(call.args[0], A.Literal) or not isinstance(call.args[0].value, str):
            self.unsupported(call, "$display/$write without a literal format string")
        fmt = call.args[0].value
        result: list[str] = []
        argument = 1
        pos = 0
        while pos < len(fmt):
            if fmt[pos] != "%":
                end = fmt.find("%", pos)
                if end == -1:
                    end = len(fmt)
                result.append(f"fputs({json.dumps(fmt[pos:end])}, stdout);")
                pos = end
                continue
            if fmt.startswith("%%", pos):
                result.append("fputc('%', stdout);")
                pos += 2
                continue
            end = pos + 1
            while end < len(fmt) and fmt[end] in "0123456789":
                end += 1
            code = fmt[end:end + 1].lower()
            if code not in ("d", "b", "h") or fmt[pos + 1:end] not in ("", "0"):
                self.unsupported(call, f"format directive {fmt[pos:end+1]!r}")
            if argument >= len(call.args):
                self.unsupported(call, "missing display argument")
            node = call.args[argument]
            value = self.expr(node)
            argument += 1
            if code == "b":
                result.append(f"print_binary({value}, {self.width(node)}, {int(fmt[pos + 1:end] == '0')});")
            elif code == "h":
                result.append(f'printf("%llx", (unsigned long long)({value}));')
            else:
                result.append(f'printf("%llu", (unsigned long long)({value}));')
            pos = end + 1
        if argument != len(call.args):
            self.unsupported(call, "extra display arguments")
        if call.name == "$display":
            result.append("fputc('\\n', stdout);")
        return result

    def flatten(self, stmt: A.Stmt | None, actions: list[str]) -> None:
        if isinstance(stmt, A.Block):
            for child in stmt.statements:
                self.flatten(child, actions)
        elif isinstance(stmt, A.DelayStmt):
            duration = self.literal_number(stmt.amount, "nonconstant delay")
            if duration < 1:
                self.unsupported(stmt, "zero delay")
            actions.append(f"p->pc = {{next}}; p->due = now + UINT64_C({duration}); return;")
            self.flatten(stmt.body, actions)
        elif isinstance(stmt, A.Assign):
            if stmt.delay or not isinstance(stmt.target, A.Identifier) or stmt.target.name not in self.signals:
                self.unsupported(stmt, "delayed or non-scalar assignment")
            index = list(self.signals).index(stmt.target.name)
            value = f"(({self.expr(stmt.value)}) & mask_{index})"
            actions.append((f"v_{index} = {value};" if stmt.blocking
                            else f"nba_{index} = {value}; pending_{index} = 1;"))
        elif isinstance(stmt, A.ExprStmt) and isinstance(stmt.expr, A.Call):
            call = stmt.expr
            if call.name in ("$display", "$write"):
                actions.extend(self.display(call))
            elif call.name == "$finish" and not call.args:
                actions.append("finished = 1; p->done = 1; return;")
            else:
                self.unsupported(stmt, f"task {call.name!r}")
        else:
            self.unsupported(stmt, f"statement {type(stmt).__name__ if stmt else 'None'}")

    def sections(self) -> tuple[str, list[str], str]:
        header = [
            "/* Generated by SV Studio: supported two-state subset only. */",
            "#include <stdint.h>", "#include <stdio.h>", "#include <inttypes.h>",
            "static uint64_t now; static int finished;",
            "typedef struct { unsigned pc; uint64_t due; int done; } Process;",
            "static void print_binary(uint64_t value, unsigned width, int trim) {",
            "  char out[65]; unsigned i; if (width > 64) width = 64;",
            "  for (i = 0; i < width; ++i)",
            "    out[i] = (char)('0' + ((value >> (width - 1 - i)) & 1));",
            "  out[width] = 0; i = 0;",
            "  if (trim) while (i + 1 < width && out[i] == '0') ++i;",
            "  fputs(out + i, stdout);",
            "}",
        ]
        for index, (name, signal) in enumerate(self.signals.items()):
            initial = signal.value.to_uint() or 0
            mask = (1 << signal.width) - 1
            header.extend([f"/* {name}: bit [{signal.width - 1}:0] */",
                           f"static const uint64_t mask_{index} = UINT64_C({mask});",
                           f"static uint64_t v_{index} = UINT64_C({initial});",
                           f"static uint64_t nba_{index}; static int pending_{index};"])
        processes = []
        for index, actions in enumerate(self.processes):
            lines = [f"static void step_{index}(Process *p) {{",
                     "  while (!p->done && !finished && p->due == now) {",
                     "    switch (p->pc) {"]
            for pc, action in enumerate(actions):
                lines.append(f"      case {pc}:")
                lines.append("        " + action.replace("{next}", str(pc + 1)))
                lines.append(f"        p->pc = {pc + 1}; break;")
            lines.extend(["      default: p->done = 1; return;",
                          "    }", "  }", "}"])
            processes.append("\n".join(lines) + "\n")
        lines = [
            f"int main(void) {{ Process procs[{len(self.processes)}] = {{0}};",
            "  for (;;) {",
            "    uint64_t next = UINT64_MAX;",
            f"    for (int i = 0; i < {len(self.processes)}; ++i)",
            "      if (!procs[i].done && procs[i].due < next) next = procs[i].due;",
            "    if (next == UINT64_MAX || finished) break;",
            "    now = next;",
        ]
        for index in range(len(self.processes)):
            lines.append(f"    if (procs[{index}].due == now && !procs[{index}].done) step_{index}(&procs[{index}]);")
            lines.append("    if (finished) break;")
        for index in range(len(self.signals)):
            lines.append(f"    if (pending_{index}) {{ v_{index} = nba_{index}; pending_{index} = 0; }}")
        lines.extend(["  }", "  return 0;", "}"])
        return "\n".join(header) + "\n", processes, "\n".join(lines) + "\n"

    def generate(self) -> str:
        header, processes, main = self.sections()
        return header + "".join(processes) + main

    def partitions(self) -> tuple[str, list[str]]:
        """Return one runtime translation unit and one per initial process."""
        header, processes, main = self.sections()
        definitions = header.replace("static uint64_t now; static int finished;",
                                     "uint64_t now; int finished;")
        for index in range(len(self.signals)):
            definitions = definitions.replace(f"static const uint64_t mask_{index}",
                                              f"const uint64_t mask_{index}")
            definitions = definitions.replace(f"static uint64_t v_{index}", f"uint64_t v_{index}")
            definitions = definitions.replace(f"static uint64_t nba_{index}", f"uint64_t nba_{index}")
            definitions = definitions.replace(f"static int pending_{index}", f"int pending_{index}")
        declarations = "".join(f"void step_{index}(Process *p);\n"
                               for index in range(len(processes)))
        runtime = definitions + declarations + main
        print_function = header[header.index("static void print_binary"):
                                header.index("}\n", header.index("static void print_binary")) + 2]
        shared = ("#include <stdint.h>\n#include <stdio.h>\n#include <inttypes.h>\n"
                  "typedef struct { unsigned pc; uint64_t due; int done; } Process;\n"
                  "extern uint64_t now; extern int finished;\n")
        for index in range(len(self.signals)):
            shared += (f"extern const uint64_t mask_{index}; extern uint64_t v_{index};\n"
                       f"extern uint64_t nba_{index}; extern int pending_{index};\n")
        shared += print_function + "\n"
        return runtime, [shared + process.replace("static void step_", "void step_", 1)
                         for process in processes]


@dataclass(frozen=True)
class NativeBuild:
    executable: Path
    object_reused: bool = False
    link_reused: bool = False
    objects: tuple[Path, ...] = ()
    compiled_count: int = 0


def _digest(path: Path) -> str | None:
    try:
        with path.open("rb") as data:
            digest = hashlib.sha256()
            for block in iter(lambda: data.read(1024 * 1024), b""):
                digest.update(block)
            return digest.hexdigest()
    except OSError:
        return None


def build_native(compilation: Compilation, output: Path, cc: str | None = None,
                 incremental: bool = False, partition: bool = False) -> NativeBuild:
    """Compile checked C translation units, reusing verified objects on demand."""
    generator = NativeGenerator(compilation)
    compiler = cc or os.environ.get("SVSTUDIO_CC")
    if compiler is None:
        compiler = next((path for name in ("zig", "clang", "gcc", "cc")
                         if (path := shutil.which(name))), None)
    if compiler is None:
        raise NativeError("native compilation requires a C toolchain (zig, clang, gcc or --cc PATH)")
    compiler_path = shutil.which(compiler) or compiler
    command = [compiler_path, "cc"] if Path(compiler_path).stem.lower() == "zig" else [compiler_path]
    executable = output.with_suffix(".exe") if sys.platform == "win32" else output
    suffix = ".obj" if sys.platform == "win32" else ".o"
    sources: dict[Path, str] = {}
    if partition:
        runtime, processes = generator.partitions()
        sources[output.with_suffix(".c")] = runtime
        for index, text in enumerate(processes):
            sources[output.with_name(output.stem + f".part{index}.c")] = text
    else:
        sources[output.with_suffix(".c")] = generator.generate()
    manifest_path = output.with_suffix(".native-build.json")
    previous = {}
    if incremental and manifest_path.is_file():
        try:
            previous = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(previous, dict):
                previous = {}
        except (OSError, ValueError, TypeError):
            previous = {}
    identity = None
    if incremental:
        try:
            version = subprocess.run([*command, "--version"], capture_output=True, text=True,
                                     timeout=15)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise NativeError(f"cannot identify C compiler: {exc}") from exc
        if version.returncode:
            raise NativeError(f"cannot identify C compiler: {version.stderr or version.stdout}")
        try:
            binary = Path(compiler_path).stat()
            binary_stamp = (binary.st_size, binary.st_mtime_ns)
        except OSError:
            binary_stamp = None
        identity = hashlib.sha256(json.dumps({
            "backend": 2, "command": [str(Path(compiler_path).resolve()), *command[1:]],
            "version": version.stdout + version.stderr,
            "binary": binary_stamp,
            "compile": ["-std=c11", "-O2"], "partition": partition, "link": [],
        }, sort_keys=True).encode("utf-8")).hexdigest()
    reusable = (incremental and previous.get("compiler") == identity
                and isinstance(previous.get("sources"), dict)
                and isinstance(previous.get("objects"), dict))
    output.parent.mkdir(parents=True, exist_ok=True)
    source_hashes = {}
    object_hashes = {}
    objects = []
    compiled_count = 0
    for source_path, source in sources.items():
        object_path = source_path.with_suffix(suffix)
        objects.append(object_path)
        source_hash = hashlib.sha256(source.encode("utf-8")).hexdigest()
        source_hashes[source_path.name] = source_hash
        old_hash = _digest(object_path)
        reuse_object = bool(reusable
                            and previous.get("sources", {}).get(source_path.name) == source_hash
                            and old_hash
                            and previous.get("objects", {}).get(object_path.name) == old_hash)
        if _digest(source_path) != source_hash:
            source_path.write_text(source, encoding="utf-8")
        if not reuse_object:
            compiled_count += 1
            args = ["-std=c11", "-O2", "-c", str(source_path), "-o", str(object_path)]
            try:
                run = subprocess.run([*command, *args], capture_output=True, text=True, timeout=120)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise NativeError(f"C compiler failed: {exc}") from exc
            if run.returncode:
                raise NativeError(f"C compiler failed ({run.returncode}): {run.stderr or run.stdout}")
        object_hashes[object_path.name] = _digest(object_path)
    link_reused = bool(reusable and compiled_count == 0
                       and set(previous.get("objects", {})) == set(object_hashes)
                       and _digest(executable)
                       and previous.get("executable") == _digest(executable))
    if not link_reused:
        args = [*map(str, objects), "-o", str(executable)]
        try:
            run = subprocess.run([*command, *args], capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise NativeError(f"C compiler failed: {exc}") from exc
        if run.returncode:
            raise NativeError(f"C compiler failed ({run.returncode}): {run.stderr or run.stdout}")
    if incremental:
        manifest = {"sources": source_hashes, "compiler": identity,
                    "objects": object_hashes, "executable": _digest(executable)}
        temporary = manifest_path.with_name(manifest_path.name + ".tmp")
        temporary.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        temporary.replace(manifest_path)
    return NativeBuild(executable, compiled_count == 0, link_reused,
                       tuple(objects), compiled_count)
