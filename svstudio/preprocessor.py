"""A small SystemVerilog preprocessor (`define, `include, `ifdef, ...).

The preprocessor operates line by line, producing processed text plus a
line map so that later diagnostics point at the original files.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .diagnostics import DiagnosticBag, SourceLocation

DIRECTIVES_WITH_NO_OUTPUT = {
    "define", "undef", "ifdef", "ifndef", "elsif", "else", "endif",
    "timescale", "resetall", "line", "pragma", "celldefine", "endcelldefine",
    "default_nettype", "unconnected_drive", "nounconnected_drive",
}


@dataclass
class Macro:
    name: str
    params: list[str] | None
    body: str


@dataclass
class PreprocessedSource:
    text: str
    line_map: list[tuple[str, int]]
    defines: dict[str, Macro]
    timescales: list[tuple[int, str, int, str]] = field(default_factory=list)
    nettypes: list[str] = field(default_factory=list)
    timescale_map: list[tuple[int, str, int, str] | None] = field(default_factory=list)


@dataclass
class _Conditional:
    active: bool
    seen_true: bool
    parent_active: bool
    location: SourceLocation


class Preprocessor:
    def __init__(
        self,
        defines: dict[str, str] | None = None,
        include_dirs: list[str] | None = None,
        diag: DiagnosticBag | None = None,
        protected_keys: dict[str, str] | None = None,
    ) -> None:
        self.diag = diag if diag is not None else DiagnosticBag()
        self.include_dirs = [Path(d) for d in (include_dirs or [])]
        self.protected_keys = dict(protected_keys or {})
        self.defines: dict[str, Macro] = {}
        self.timescales: list[tuple[int, str, int, str]] = []
        for name, value in (defines or {}).items():
            self.defines[name] = Macro(name, None, value)
        self.output: list[str] = []
        self.line_map: list[tuple[str, int]] = []
        self.nettypes: list[str] = []
        self.default_nettype = "wire"
        self.current_timescale: tuple[int, str, int, str] | None = None
        self.timescale_map: list[tuple[int, str, int, str] | None] = []
        self._in_comment = False
        self._depth = 0

    # ------------------------------------------------------------------ #
    def process(self, path: str | Path) -> PreprocessedSource:
        file = Path(path)
        text = file.read_text(encoding="utf-8", errors="replace")
        self._process_text(text, str(file))
        return PreprocessedSource("\n".join(self.output) + "\n", self.line_map, self.defines,
                                  self.timescales, self.nettypes, self.timescale_map)

    def process_text(self, text: str, filename: str) -> PreprocessedSource:
        self._process_text(text, filename)
        return PreprocessedSource("\n".join(self.output) + "\n", self.line_map, self.defines,
                                  self.timescales, self.nettypes, self.timescale_map)

    def _emit(self, line: str, filename: str, line_number: int) -> None:
        self.output.append(line)
        self.line_map.append((filename, line_number))
        self.nettypes.append(self.default_nettype)
        self.timescale_map.append(self.current_timescale)

    def _strip_comments(self, line: str) -> str:
        """Blank comments without moving diagnostic columns or touching strings."""
        result = list(line)
        index = 0
        while index < len(line):
            if self._in_comment:
                end = line.find("*/", index)
                stop = len(line) if end < 0 else end + 2
                result[index:stop] = " " * (stop - index)
                self._in_comment = end < 0
                index = stop
            elif line.startswith("/*", index):
                self._in_comment = True
            elif line.startswith("//", index):
                result[index:] = " " * (len(line) - index)
                break
            elif line[index] == '"':
                index += 1
                while index < len(line):
                    if line[index] == "\\":
                        index += 2
                    elif line[index] == '"':
                        index += 1
                        break
                    else:
                        index += 1
            else:
                index += 1
        return "".join(result)

    def _process_text(self, text: str, filename: str, line_base: int = 1) -> None:
        self._depth += 1
        if self._depth > 32:
            self.diag.error("include nesting too deep", SourceLocation(filename, 1, 1))
            self._depth -= 1
            return
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        conditionals: list[_Conditional] = []
        index = 0
        while index < len(lines):
            raw = lines[index]
            line_number = line_base + index
            # Join Verilog line continuations.
            while raw.rstrip().endswith("\\") and index + 1 < len(lines):
                raw = raw.rstrip()[:-1] + " " + lines[index + 1].lstrip()
                index += 1
            loc = SourceLocation(filename, line_number, 1)
            raw = self._strip_comments(raw)
            stripped = raw.strip()
            current_active = all(c.active for c in conditionals)

            if stripped.startswith("`"):
                match = re.match(r"`([a-zA-Z_][a-zA-Z0-9_$]*)\b(.*)", stripped, re.DOTALL)
                if match:
                    directive, rest = match.group(1), match.group(2).strip()
                    if directive in ("ifdef", "ifndef"):
                        name_match = re.match(r"([a-zA-Z_][a-zA-Z0-9_$]*)", rest)
                        name = name_match.group(1) if name_match else ""
                        value = name in self.defines
                        if directive == "ifndef":
                            value = not value
                        parent = current_active
                        conditionals.append(_Conditional(parent and value, parent and value, parent, loc))
                        if not value:
                            self.diag.note(f"skipping branch for `{directive} {name}", loc)
                    elif directive in ("elsif", "else"):
                        if not conditionals:
                            self.diag.error(f"`{directive} without matching `ifdef", loc)
                        else:
                            cond = conditionals[-1]
                            if directive == "else":
                                cond.active = cond.parent_active and not cond.seen_true
                            else:
                                name_match = re.match(r"([a-zA-Z_][a-zA-Z0-9_$]*)", rest)
                                name = name_match.group(1) if name_match else ""
                                cond.active = cond.parent_active and not cond.seen_true and name in self.defines
                            cond.seen_true = cond.seen_true or cond.active
                    elif directive == "endif":
                        if conditionals:
                            conditionals.pop()
                        else:
                            self.diag.error("`endif without matching `ifdef", loc)
                    elif current_active and directive == "define":
                        self.define_macro(rest, loc)
                    elif current_active and directive == "undef":
                        name = rest.split()[0] if rest else ""
                        self.defines.pop(name, None)
                    elif current_active and directive == "include":
                        self.handle_include(rest, filename, loc)
                    elif current_active and directive == "timescale":
                        parsed = self.parse_timescale(rest)
                        if parsed:
                            self.timescales.append(parsed)
                            self.current_timescale = parsed
                        else:
                            self.diag.warning(f"unrecognised `timescale {rest!r}", loc)
                    elif current_active and directive == "default_nettype":
                        if rest in ("wire", "tri", "none"):
                            self.default_nettype = rest
                        elif rest in ("wand", "wor", "triand", "trior", "trireg", "tri0", "tri1", "uwire"):
                            self.diag.error(f"unsupported `default_nettype {rest}: net resolution is not implemented", loc)
                        else:
                            self.diag.error(f"invalid `default_nettype {rest!r}", loc)
                    elif current_active and directive == "resetall":
                        if rest:
                            self.diag.error("`resetall takes no arguments", loc)
                        else:
                            self.default_nettype = "wire"
                            self.current_timescale = None
                    elif current_active and directive == "pragma" and re.match(
                            r"protect(?:\s|$)", rest, re.IGNORECASE):
                        if re.fullmatch(r"protect\s+begin_protected", rest, re.I):
                            from .protected_ip import decrypt_envelopes
                            end = index + 1
                            while end < len(lines) and not re.fullmatch(
                                    r"\s*`pragma\s+protect\s+end_protected\s*",
                                    lines[end], re.I):
                                end += 1
                            block = "\n".join(lines[index:min(end + 1, len(lines))])
                            from .diagnostics import DiagnosticError
                            previous = len(self.diag.items)
                            try:
                                plaintext = decrypt_envelopes(block, filename,
                                                              self.protected_keys, self.diag)
                            except DiagnosticError:
                                for item in self.diag.items[previous:]:
                                    if item.location and item.location.file == filename:
                                        item.location = SourceLocation(filename,
                                                                       item.location.line + line_number - 1,
                                                                       item.location.column)
                                raise
                            self._process_text(plaintext, filename, line_base=line_number)
                            index = end + 1
                            continue
                        self.diag.error("IEEE 1735: unsupported protected-source directive",
                                        loc)
                    elif directive == "line":
                        pass  # keep physical line information; good enough for diagnostics
                    elif directive not in DIRECTIVES_WITH_NO_OUTPUT:
                        # Unknown directives are expanded like ordinary macros.
                        if current_active:
                            self._emit(self.expand(stripped, loc), filename, line_number)
                    index += 1
                    continue

            if current_active:
                self._emit(self.expand(raw, loc), filename, line_number)
            index += 1

        if conditionals:
            self.diag.error("unterminated `ifdef/`ifndef conditional", conditionals[-1].location)
        self._depth -= 1

    # ------------------------------------------------------------------ #
    def define_macro(self, rest: str, loc: SourceLocation) -> None:
        match = re.match(r"([a-zA-Z_][a-zA-Z0-9_$]*)(\(([^)]*)\))?\s*(.*)", rest, re.DOTALL)
        if not match:
            self.diag.error("malformed `define directive", loc)
            return
        name = match.group(1)
        params = None
        if match.group(3) is not None:
            params = [p.strip() for p in match.group(3).split(",") if p.strip()]
        body = match.group(4).strip()
        self.defines[name] = Macro(name, params, body)

    def handle_include(self, rest: str, including_file: str, loc: SourceLocation) -> None:
        match = re.match(r'"([^"]+)"', rest)
        if not match:
            self.diag.error("malformed `include directive", loc)
            return
        name = match.group(1)
        candidates = [Path(including_file).parent / name, *[d / name for d in self.include_dirs]]
        for candidate in candidates:
            if candidate.is_file():
                self._process_text(candidate.read_text(encoding="utf-8", errors="replace"), str(candidate))
                return
        self.diag.error(f"could not find included file {name!r}", loc)

    @staticmethod
    def parse_timescale(rest: str) -> tuple[int, str, int, str] | None:
        match = re.match(r"(\d+)\s*(s|ms|us|ns|ps|fs)\s*/\s*(\d+)\s*(s|ms|us|ns|ps|fs)", rest.strip())
        if not match:
            return None
        return int(match.group(1)), match.group(2), int(match.group(3)), match.group(4)

    # ------------------------------------------------------------------ #
    def expand(self, line: str, loc: SourceLocation, depth: int = 0) -> str:
        if depth > 16:
            self.diag.error("macro expansion nesting too deep", loc)
            return line
        out: list[str] = []
        i = 0
        while i < len(line):
            char = line[i]
            if char == "/" and line.startswith("//", i):
                out.append(line[i:])
                break
            if char == "/" and line.startswith("/*", i):
                out.append(line[i:])
                break
            if char == '"':
                end = i + 1
                while end < len(line):
                    if line[end] == "\\":
                        end += 2
                        continue
                    if line[end] == '"':
                        end += 1
                        break
                    end += 1
                out.append(line[i:end])
                i = end
                continue
            if char == "`":
                match = re.match(r"`([a-zA-Z_][a-zA-Z0-9_$]*)", line[i:])
                if match:
                    name = match.group(1)
                    macro = self.defines.get(name)
                    if macro is not None:
                        consumed = len(name) + 1
                        args: list[str] | None = None
                        if macro.params is not None:
                            try:
                                args, end = self.read_macro_args(line, i + consumed)
                            except ValueError as exc:
                                self.diag.error(f"macro {name}: {exc}", loc)
                                out.append(line[i:])
                                break
                            consumed = end - i
                            if not args and len(macro.params) == 1:
                                args = [""]
                            if len(args) != len(macro.params):
                                self.diag.error(
                                    f"macro {name} expects {len(macro.params)} arguments, got {len(args)}", loc)
                        replacement = self.substitute(macro, args, loc)
                        out.append(self.expand(replacement, loc, depth + 1))
                        i += consumed
                        continue
            out.append(char)
            i += 1
        return "".join(out)

    @staticmethod
    def read_macro_args(line: str, pos: int) -> tuple[list[str], int]:
        while pos < len(line) and line[pos].isspace():
            pos += 1
        if pos >= len(line) or line[pos] != "(":
            raise ValueError("expected argument list")
        stack = [")"]
        start = pos + 1
        args: list[str] = []
        i = start
        while i < len(line):
            char = line[i]
            if char == '"':
                i += 1
                while i < len(line):
                    if line[i] == "\\":
                        i += 2
                        continue
                    if line[i] == '"':
                        break
                    i += 1
            elif line.startswith("/*", i):
                end = line.find("*/", i + 2)
                if end < 0:
                    raise ValueError("unterminated comment in argument list")
                i = end + 1
            elif char in "([{":
                stack.append({"(": ")", "[": "]", "{": "}"}[char])
            elif char in ")]}":
                if char != stack.pop():
                    raise ValueError("mismatched delimiter in argument list")
                if not stack:
                    if args or line[start:i].strip():
                        args.append(line[start:i].strip())
                    return args, i + 1
            elif char == "," and len(stack) == 1:
                args.append(line[start:i].strip())
                start = i + 1
            i += 1
        raise ValueError("unterminated argument list")

    @staticmethod
    def substitute(macro: Macro, args: list[str] | None, loc: SourceLocation) -> str:
        body = macro.body
        if macro.params is None:
            return body
        values = args or []
        replacements = dict(zip(macro.params, values))
        # Replace once, token by token: an actual argument containing another
        # formal's name must not be substituted a second time.
        pattern = r'"(?:\\.|[^"\\])*"|[a-zA-Z_][a-zA-Z0-9_$]*'
        return re.sub(pattern, lambda match: replacements.get(match.group(), match.group()), body)
