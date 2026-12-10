"""System tasks and system functions ($display, $finish, $time, ...)."""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING

from .context import Scope
from .diagnostics import SourceLocation
from . import ast as A
from .logic import Bits, SignedBits

if TYPE_CHECKING:
    from .kernel import Kernel

NO_VALUE_TASKS = frozenset(
    """display displayb displayo displayh write writeb writeo writeh strobe
    monitor error warning info fatal finish stop exit dumpfile dumpvars dumpall
    dumpoff dumpon fclose fcloseall sformatf""".split()
)


def decode_string(value: Bits) -> str:
    chars: list[str] = []
    for offset in range(0, value.width - 7, 8):
        chunk = value.text[offset : offset + 8]
        if "x" in chunk or "z" in chunk:
            chars.append("?")
        else:
            chars.append(chr(int(chunk, 2)))
    return "".join(chars)


def encode_string(text: str) -> Bits:
    bits = "".join(format(ord(c) & 0xFF, "08b") for c in text)
    return Bits(bits or "0")


def format_arg(spec: str, value: Bits) -> str:
    char = spec[-1]
    if char == "s":
        return decode_string(value)
    if char == "c":
        code = value.to_uint()
        return chr(code & 0xFF) if code is not None else "?"
    if char == "m":
        return ""
    if char in "bBoOdDhHxXtT":
        number = value.to_uint()
        if number is None:
            return "x" if value.has_x else "z"
        lower = char.lower()
        width = spec[1:-1]
        if lower in ("d", "t"):
            text = str(value.to_int(signed=isinstance(value, SignedBits))) if lower == "d" else str(number)
        elif lower == "b":
            text = value.text
        elif lower in ("o", "h", "x"):
            group = 3 if lower == "o" else 4
            padded = value.text.rjust(((value.width + group - 1) // group) * group, "0")
            text = format(int(padded, 2), "o" if lower == "o" else "x")
        else:
            text = str(number)
        if width == "0":
            text = text.lstrip("0") or "0"
        elif width.isdigit() and int(width) > len(text):
            text = text.rjust(int(width), "0" if lower != "d" else " ")
        return text
    if char == "f":
        return str(value.to_int() or 0)
    if char == "%":
        return "%"
    return str(value)


def format_message(fmt: Bits | str, args: list[Bits], scope: Scope) -> str:
    pattern = fmt if isinstance(fmt, str) else decode_string(fmt)
    out: list[str] = []
    arg_index = 0
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if char != "%":
            out.append(char)
            i += 1
            continue
        if i + 1 < len(pattern) and pattern[i + 1] == "%":
            out.append("%")
            i += 2
            continue
        j = i + 1
        if j < len(pattern) and pattern[j] == "0":
            j += 1
        while j < len(pattern) and pattern[j].isdigit():
            j += 1
        if j >= len(pattern):
            out.append("%")
            break
        spec = pattern[i : j + 1]
        code = pattern[j]
        if code == "m":
            out.append(scope.format_scope())
        elif code in "sdboxXhHtTfc":
            if arg_index < len(args):
                out.append(format_arg(spec, args[arg_index]))
                arg_index += 1
            else:
                out.append("x")
        else:
            out.append(spec)
        i = j + 1
    for value in args[arg_index:]:
        out.append(str(value))
    return "".join(out)


def _value_plusargs(args: list[Bits], scope: Scope, kernel: "Kernel | None", call_expr=None) -> Bits:
    """Implement ``$value$plusargs`` by writing the parsed value to an lvalue."""
    if not args or call_expr is None or len(call_expr.args) < 2:
        return Bits("0")
    pattern = decode_string(args[0])
    match = re.match(r"^(.*?)%(\d*)([dbohxXsft])$", pattern)
    plusargs = (kernel.options.get("plusargs") or set()) if kernel else set()
    if match is None:
        return Bits("1" if pattern in plusargs else "0")
    prefix, width_text, code = match.groups()
    for plusarg in sorted(plusargs):
        if not plusarg.startswith(prefix):
            continue
        text = plusarg[len(prefix) :]
        try:
            if code in "d":
                value = Bits.from_int(int(text, 10), 32)
            elif code in "hxX":
                value = Bits.from_int(int(text, 16), 32)
            elif code == "b":
                value = Bits.from_int(int(text, 2), 32)
            elif code == "o":
                value = Bits.from_int(int(text, 8), 32)
            elif code == "s":
                value = encode_string(text)
            else:  # %f / %t are stored as integer vectors for now.
                value = Bits.from_int(int(float(text)), 32)
        except ValueError:
            continue
        if width_text and width_text != "0":
            value = value.resize(max(1, int(width_text)), False)
        from .expressions import write_lvalue

        write_lvalue(call_expr.args[1], value, scope, kernel, driver=call_expr, blocking=True)
        return Bits("1")
    return Bits("0")


def _writer(kernel: "Kernel | None", fd: int | None = None):
    if kernel is None:
        import sys
        return sys.stdout
    if fd is None:
        return kernel.stdout
    handle = kernel.open_files.get(fd)
    return handle if handle is not None else kernel.stdout


def call_system_task(
    name: str,
    args: list[Bits],
    scope: Scope,
    kernel: "Kernel | None",
    loc: SourceLocation | None = None,
    call_expr=None,
) -> Bits:
    """Execute a system task/function; return its value (or 1'b0)."""
    # ---------------------------------------------------------------- value functions
    if name == "$time":
        return kernel.time_value() if kernel else Bits.from_int(0, 64)
    if name in ("$stime", "$realtime"):
        return kernel.time_value() if kernel else Bits.from_int(0, 32)
    if name == "$random":
        value = (kernel.rng.getrandbits(31) if kernel else 0)
        return SignedBits.from_int(value, 32)
    if name == "$urandom":
        return Bits.from_int(kernel.rng.getrandbits(32) if kernel else 0, 32)
    if name == "$urandom_range":
        high = args[0].to_uint() or 0 if args else 0
        low = args[1].to_uint() if len(args) > 1 and args[1].to_uint() is not None else 0
        if high < low:
            high, low = low, high
        span = high - low + 1
        return Bits.from_int(low + (kernel.rng.randrange(span) if kernel and span else 0), 32)
    if name == "$srandom":
        if kernel is not None:
            seed = args[0].to_int() if args and args[0].to_int() is not None else 0
            kernel.rng.seed(seed)
            kernel.options["seed"] = seed
        return Bits("0")
    if name in ("$save", "$restart", "$restore", "$checkpoint", "$incsave", "$reseed"):
        raise ValueError(f"unsupported system task/function {name} at {loc} (save/restore/checkpoint/reseed state is not implemented)")
    if name == "$clog2":
        number = args[0].to_uint() if args else None
        return Bits.from_int(max(0, math.ceil(math.log2(number))) if number else 0, 32)
    if name in ("$bits", "$size"):
        if call_expr is not None and call_expr.args:
            arg_expr = call_expr.args[0]
            if isinstance(arg_expr, A.Identifier) and scope.instance is not None:
                array = scope.resolve_collection(arg_expr.name)
                if array is not None:
                    return Bits.from_int(array.size if name == "$size" else array.width * array.size, 32)
                mem = scope.resolve_memory(arg_expr.name)
                if mem is not None:
                    return Bits.from_int(mem.width * mem.size, 32)
                sig = scope.resolve_signal(arg_expr.name)
                if sig is not None:
                    return Bits.from_int(sig.width, 32)
                val = scope.resolve_value(arg_expr.name)
                if val is not None:
                    return Bits.from_int(val.width, 32)
        return Bits.from_int(args[0].width if args else 0, 32)
    if name == "$typename":
        return Bits.from_int(0, 32)
    if name in ("$signed", "$unsigned"):
        value = args[0] if args else Bits("0")
        return SignedBits(value.text) if name == "$signed" else Bits(value.text)
    if name == "$itor":
        return Bits.from_int(int(args[0].to_int() or 0), 32) if args else Bits.from_int(0, 32)
    if name == "$rtoi":
        return args[0] if args else Bits("0")
    if name == "$fopen":
        if kernel is not None and args:
            from pathlib import Path

            mode = decode_string(args[1]).lower() if len(args) > 1 else "w"
            path = Path(decode_string(args[0]))
            fd = max(kernel.open_files, default=31) + 1
            if mode not in ("r", "w", "a", "r+", "w+", "a+", "rb", "wb", "ab", "rb+", "wb+", "ab+"):
                return Bits.from_int(0, 32)
            try:
                handle = path.open(mode.replace("b", ""), encoding="utf-8")
            except OSError:
                return Bits.from_int(0, 32)
            kernel.open_files[fd] = handle
            return Bits.from_int(fd, 32)
        return Bits.from_int(0, 32)
    if name == "$test$plusargs":
        wanted = decode_string(args[0]) if args else ""
        plusargs = (kernel.options.get("plusargs") or set()) if kernel else set()
        matched = any(arg.startswith(wanted) for arg in plusargs)
        return Bits("1" if matched else "0")
    if name == "$value$plusargs":
        return _value_plusargs(args, scope, kernel, call_expr)

    # ---------------------------------------------------------------- output tasks
    stream_kind = {
        "$display": ("display", None, "\n"),
        "$displayb": ("display", None, "\n"),
        "$displayo": ("display", None, "\n"),
        "$displayh": ("display", None, "\n"),
        "$write": ("write", None, ""),
        "$writeb": ("write", None, ""),
        "$writeo": ("write", None, ""),
        "$writeh": ("write", None, ""),
        "$strobe": ("strobe", None, "\n"),
        "$error": ("error", None, "\n"),
        "$warning": ("warning", None, "\n"),
        "$info": ("info", None, "\n"),
        "$fatal": ("fatal", None, "\n"),
        "$fdisplay": ("display", args[0].to_uint() if args else None, "\n"),
        "$fwrite": ("write", args[0].to_uint() if args else None, ""),
    }.get(name)
    if stream_kind is not None:
        kind, fd, newline = stream_kind
        values = args[1:] if name.startswith("$f") and name in ("$fdisplay", "$fwrite") else args
        fmt = values[0] if values else Bits.from_int(0, 8)
        message = format_message(fmt, values[1:], scope)
        prefix = {"error": "Error: ", "warning": "Warning: ", "info": "Info: ", "fatal": "Fatal: "}.get(kind, "")
        text = prefix + message + newline
        output = _writer(kernel, fd)
        output.write(text)
        output.flush()
        if kind == "fatal" and kernel is not None:
            kernel.finish_requested = True
            kernel.exit_code = 1
        return Bits("0")

    if name == "$monitor":
        if kernel is not None and call_expr is not None:
            from .expressions import Evaluator

            def monitor() -> None:
                values = [Evaluator(scope, kernel).eval(arg) for arg in call_expr.args]
                message = format_message(values[0], values[1:], scope)
                key = id(call_expr)
                previous = kernel.monitor_cache.get(key)
                if previous != message:
                    kernel.monitor_cache[key] = message
                    kernel.stdout.write(message + "\n")

            kernel.monitors.append(monitor)
        return Bits("0")

    if name in ("$finish", "$stop", "$exit"):
        if kernel is not None:
            kernel.finish_requested = True
            if name == "$finish" and args:
                code = args[0].to_uint()
                kernel.exit_code = code if code is not None else 0
        return Bits("0")

    if name == "$dumpfile":
        if kernel is not None and args:
            path = decode_string(args[0])
            kernel.options["vcd"] = path
            if kernel.vcd is None:
                from .vcd import VCDWriter

                kernel.vcd = VCDWriter(path, kernel.design, kernel.time_unit_fs)
                kernel.vcd.dump_header()
                kernel.vcd.dump_values(kernel.now, kernel.design.all_signals)
        return Bits("0")

    if name in ("$dumpvars", "$dumpall"):
        if kernel is not None and kernel.vcd is not None:
            kernel.vcd.dump_values(kernel.now, kernel.design.all_signals)
        return Bits("0")

    if name == "$dumpoff":
        if kernel is not None and kernel.vcd is not None:
            kernel.vcd.dump_values(kernel.now, kernel.design.all_signals, force="x")
        return Bits("0")

    if name == "$dumpon":
        if kernel is not None and kernel.vcd is not None:
            kernel.vcd.dump_values(kernel.now, kernel.design.all_signals)
        return Bits("0")

    if name == "$fclose":
        if kernel is not None and args:
            fd = args[0].to_uint()
            handle = kernel.open_files.pop(fd, None)
            if handle is not None:
                handle.close()
        return Bits("0")

    if name in ("$readmemh", "$readmemb"):
        if kernel is None or call_expr is None or len(call_expr.args) < 2:
            return Bits("0")
        from .expressions import Evaluator
        from pathlib import Path
        ev = Evaluator(scope, kernel)
        filename = decode_string(ev.eval(call_expr.args[0]))
        target_expr = call_expr.args[1]
        mem = None
        if isinstance(target_expr, A.Identifier):
            mem = scope.resolve_memory(target_expr.name)
        if mem is None:
            raise ValueError(f"{name} target must be a memory at {loc}")
        start = None
        finish = None
        if len(call_expr.args) > 2:
            start = ev.eval(call_expr.args[2]).to_int()
        if len(call_expr.args) > 3:
            finish = ev.eval(call_expr.args[3]).to_int()
        if start is None:
            start = mem.left
        if finish is None:
            finish = mem.right
        file_path = Path(filename)
        try:
            content = file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(f"{name} cannot read {filename!r}: {exc.strerror or exc}") from exc
        # Strip // and /* */ comments.
        content = re.sub(r"/\*.*?\*/", " ", content, flags=re.S)
        content = re.sub(r"//.*", " ", content)
        tokens = content.replace("\n", " ").replace("\t", " ").split()
        addr = start
        step = 1 if start <= finish else -1
        for token in tokens:
            if token.startswith("@"):
                try:
                    addr = int(token[1:], 16)
                except ValueError as exc:
                    raise ValueError(f"{name} invalid address {token!r} at {loc}") from exc
                continue
            if name == "$readmemb":
                if not re.fullmatch(r"[01xXzZ_]+", token):
                    raise ValueError(f"{name} invalid binary token {token!r} at {loc}")
                bits = token.replace("_", "")
            else:
                if not re.fullmatch(r"[0-9a-fA-FxXzZ_]+", token):
                    raise ValueError(f"{name} invalid hex token {token!r} at {loc}")
                bits = "".join("xxxx" if c.lower() == "x" else "zzzz" if c.lower() == "z" else format(int(c, 16), "04b")
                               for c in token.replace("_", ""))
            if (step > 0 and addr > finish) or (step < 0 and addr < finish):
                break
            mem.write(addr, Bits(bits).resize(mem.width))
            addr += step
        return Bits("0")

    if name == "$sformatf":
        return encode_string(format_message(args[0] if args else Bits("0"), args[1:], scope))

    raise ValueError(f"unsupported system task/function {name} at {loc}")
