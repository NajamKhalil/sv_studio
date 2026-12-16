"""Recursive-descent parser for the supported SystemVerilog subset."""

from __future__ import annotations

from dataclasses import dataclass

from . import ast as A
from .diagnostics import DiagnosticBag, SourceLocation
from .lexer import Token
from .logic import Bits, concat, replicate

NET_TYPES = frozenset(
    "wire wand wor tri triand trior trireg tri0 tri1 supply0 supply1 reg logic bit byte shortint int longint integer time realtime real shortreal string genvar".split()
)
DECL_MODIFIERS = frozenset(("signed", "unsigned", "var", "const", "automatic", "static"))

# Binary operator precedence, lowest first. Higher number binds tighter.
BINARY_PRECEDENCE = {
    "|->": 0, "|=>": 0, "##": 0,
    "||": 1,
    "&&": 2,
    "|": 3,
    "^~": 4, "~^": 4, "^": 4,
    "&": 5,
    "==": 6, "!=": 6, "===": 6, "!==": 6,
    "<": 7, "<=": 7, ">": 7, ">=": 7,
    "<<": 8, ">>": 8, "<<<": 8, ">>>": 8,
    "+": 9, "-": 9,
    "*": 10, "/": 10, "%": 10,
    "**": 11,
}
UNARY_OPS = frozenset(("+", "-", "~", "!", "&", "|", "^", "~&", "~|", "^~", "~^"))
EVENT_WORDS = frozenset(("posedge", "negedge", "edge"))
ASSERTION_WORDS = frozenset(("assert", "assume", "cover", "restrict"))
PROCEDURAL_WORDS = frozenset(("initial", "always", "always_ff", "always_comb", "always_latch", "final"))
GATE_PRIMITIVES = frozenset("and nand or nor xor xnor not buf".split())


class ParseError(Exception):
    """Internal parser exception used for error recovery."""

    def __init__(self, message: str, token: Token):
        self.message = message
        self.token = token
        super().__init__(f"{message} at {token.loc}")


@dataclass
class ParsedPorts:
    ports: list[A.Port]


class Parser:
    def __init__(self, tokens: list[Token], diag: DiagnosticBag | None = None,
                 default_nettype: str = "wire", class_names: set[str] | None = None):
        self.tokens = tokens
        self.diag = diag if diag is not None else DiagnosticBag()
        self.default_nettype = default_nettype
        self.pos = 0
        self.typedef_names: set[str] = set()
        self.class_names: set[str] = set(class_names or ())
        self.class_names.update(tokens[index + 1].text
                                for index, token in enumerate(tokens[:-1])
                                if token.text == "class" and tokens[index + 1].kind == "ident")
        if any(token.text == "import" and tokens[index + 1].text == "uvm_pkg"
               for index, token in enumerate(tokens[:-1])):
            from .uvm import UVM_CLASS_NAMES
            self.class_names.update(UVM_CLASS_NAMES)

    # ------------------------------------------------------------------ #
    # Token helpers
    # ------------------------------------------------------------------ #
    def peek(self, offset: int = 0) -> Token:
        idx = min(self.pos + offset, len(self.tokens) - 1)
        return self.tokens[idx]

    def advance(self) -> Token:
        token = self.peek()
        if token.kind != "eof":
            self.pos += 1
        return token

    def at(self, text: str) -> bool:
        return self.peek().text == text

    def at_any(self, texts: set[str] | frozenset[str]) -> bool:
        return self.peek().text in texts

    def accept(self, text: str) -> Token | None:
        if self.at(text):
            return self.advance()
        return None

    def accept_any(self, texts: set[str] | frozenset[str]) -> Token | None:
        if self.at_any(texts):
            return self.advance()
        return None

    def expect(self, text: str) -> Token:
        if self.at(text):
            return self.advance()
        raise ParseError(f"expected {text!r}, found {self.peek().text!r}", self.peek())

    def expect_ident(self) -> Token:
        if self.peek().kind in ("ident", "keyword"):
            return self.advance()
        raise ParseError(f"expected identifier, found {self.peek().text!r}", self.peek())

    # ------------------------------------------------------------------ #
    # Top level
    # ------------------------------------------------------------------ #
    def parse_source(self, filename: str) -> A.SourceFile:
        source = A.SourceFile(filename=filename, loc=self.peek().loc)
        unit_imports: list[A.ImportDecl] = []
        while self.peek().kind != "eof":
            if self.at("module") or self.at("interface") or self.at("program"):
                module_kind = self.peek().text
                try:
                    module = self.parse_module(module_kind)
                    module.imports = [*unit_imports, *module.imports]
                    source.modules.append(module)
                except ParseError as exc:
                    self.report(exc)
                    self.recover_module({"module": "endmodule", "interface": "endinterface",
                                         "program": "endprogram"}[module_kind])
            elif self.at("package"):
                try:
                    source.packages.append(self.parse_package())
                except ParseError as exc:
                    self.report(exc)
                    self.skip_balanced_remainder("endpackage")
            elif self.at("class"):
                try:
                    source.classes.append(self.parse_class())
                except ParseError as exc:
                    self.report(exc)
                    self.skip_balanced_remainder("endclass")
            elif self.at("import"):
                try:
                    imported = self.parse_imports()
                    unit_imports.extend(imported)
                    source.imports.extend(imported)
                except ParseError as exc:
                    self.report(exc)
                    self.skip_to_semicolon()
            elif self.at("`default_nettype") or self.at(";"):
                self.advance()
            else:
                token = self.advance()
                self.diag.error(f"unexpected top-level token {token.text!r}", token.loc)
        return source

    def report(self, exc: ParseError) -> None:
        self.diag.error(exc.message, exc.token.loc)

    def recover_module(self, end_token: str = "endmodule") -> None:
        depth = 0
        while self.peek().kind != "eof":
            if self.at("module") or self.at("interface"):
                depth += 1
            elif self.at(end_token):
                if depth == 0:
                    self.advance()
                    return
                depth -= 1
            self.advance()

    def skip_balanced(self, start: str, end: str) -> None:
        self.expect(start)
        depth = 1
        while self.peek().kind != "eof" and depth:
            if self.at(start):
                depth += 1
            elif self.at(end):
                depth -= 1
            self.advance()

    def skip_balanced_remainder(self, end: str) -> None:
        while self.peek().kind != "eof" and not self.at(end):
            self.advance()
        self.accept(end)

    def parse_imports(self) -> list[A.ImportDecl]:
        start = self.expect("import")
        imports = []
        while True:
            package = self.expect_ident().text
            self.expect("::")
            member = self.advance().text if self.at("*") else self.expect_ident().text
            imports.append(A.ImportDecl(package=package, member=member, loc=start.loc))
            if not self.accept(","):
                break
        self.expect(";")
        return imports

    def parse_package(self) -> A.PackageDef:
        start = self.expect("package")
        name = self.expect_ident().text
        self.expect(";")
        params = []
        while self.peek().kind != "eof" and not self.at("endpackage"):
            if not self.at("parameter") and not self.at("localparam"):
                raise ParseError("only parameter/localparam package items are supported", self.peek())
            params.extend(self.parse_parameter_declaration())
        self.expect("endpackage")
        self.accept(":")
        if self.peek().text == name:
            self.advance()
        return A.PackageDef(name=name, params=params, loc=start.loc)

    def parse_class(self) -> A.ClassDef:
        start = self.expect("class")
        name = self.expect_ident().text
        base = ""
        if self.accept("extends"):
            base = self.expect_ident().text
        self.expect(";")
        fields: list[A.Decl] = []
        methods: list[A.FunctionDecl | A.TaskDecl] = []
        constraints: list[A.ConstraintDecl] = []
        while self.peek().kind != "eof" and not self.at("endclass"):
            virtual = self.accept("virtual") is not None
            if self.at("function") or self.at("task"):
                method = self.parse_function_or_task()
                method.virtual = virtual
                methods.append(method)
            elif not virtual and self.at("constraint"):
                start = self.advance()
                constraint_name = self.expect_ident().text
                self.expect("{")
                expressions = []
                while not self.at("}") and self.peek().kind != "eof":
                    expressions.append(self.parse_expression())
                    self.expect(";")
                self.expect("}")
                constraints.append(A.ConstraintDecl(name=constraint_name,
                                                    expressions=expressions, loc=start.loc))
            elif not virtual and (self.at("rand") or self.at("randc")):
                mode = self.advance().text
                declarations = self.parse_net_declaration()
                for decl in declarations:
                    decl.random_mode = mode
                fields.extend(declarations)
            elif not virtual and self.starts_type():
                fields.extend(self.parse_net_declaration())
            else:
                raise ParseError("unsupported class member (methods and integral fields only)", self.peek())
        self.expect("endclass")
        self.accept(":")
        if self.peek().text == name:
            self.advance()
        return A.ClassDef(name=name, base=base, fields=fields, methods=methods,
                          constraints=constraints, loc=start.loc)

    # ------------------------------------------------------------------ #
    # Modules
    # ------------------------------------------------------------------ #
    def parse_module(self, kind: str = "module") -> A.ModuleDef:
        start = self.expect(kind)
        self.typedef_names = set()
        self.covergroup_names: set[str] = set()
        name = self.expect_ident().text
        params: list[A.ParamDecl] = []
        ports: list[A.Port] = []
        if self.accept("#"):
            params = self.parse_parameter_port_list()
        if self.accept("("):
            ports = self.parse_port_list()
        self.expect(";")
        items: list[A.ModuleItem] = []
        end_token = {"module": "endmodule", "interface": "endinterface",
                     "program": "endprogram"}[kind]
        while self.peek().kind != "eof" and not self.at(end_token):
            before = self.pos
            try:
                parsed = self.parse_module_item()
                if kind == "program" and any(
                        isinstance(item, A.ProceduralBlock) and item.kind not in ("initial", "final")
                        for item in parsed):
                    raise ParseError("program processes other than initial/final are not implemented",
                                     self.peek())
                items.extend(parsed)
            except ParseError as exc:
                self.report(exc)
                self.skip_to_semicolon()
            if self.pos == before:
                self.advance()
        self.expect(end_token)
        return A.ModuleDef(name=name, kind=kind, params=params, ports=ports, items=items, loc=start.loc,
                           timescale=start.timescale)

    def parse_parameter_port_list(self) -> list[A.ParamDecl]:
        self.expect("(")
        params: list[A.ParamDecl] = []
        while not self.at(")") and self.peek().kind != "eof":
            if self.at("parameter") or self.at("localparam"):
                kind = self.advance().text
                _, range_, signed = self.parse_type_qualifiers()
                while True:
                    name = self.expect_ident().text
                    value = self.expect("=") and self.parse_expression()
                    params.append(A.ParamDecl(name=name, expr=value, range=range_, signed=signed, kind=kind))
                    if not self.accept(","):
                        break
                    if self.at("parameter") or self.at("localparam"):
                        kind = self.advance().text
                        _, range_, signed = self.parse_type_qualifiers()
            else:
                token = self.peek()
                self.advance()
                self.diag.warning(f"unsupported parameter port syntax near {token.text!r}", token.loc)
                self.skip_to_comma_or_paren()
            if not self.accept(","):
                break
        self.expect(")")
        return params

    def parse_port_list(self) -> list[A.Port]:
        ports: list[A.Port] = []
        direction = ""
        if self.at(")"):
            self.advance()
            return ports
        while self.peek().kind != "eof" and not self.at(")"):
            if self.at_any(("input", "output", "inout", "ref")):
                direction = self.advance().text
            if self.at("."):
                self.advance()
                name = self.expect_ident().text
                self.expect("(")
                value = self.parse_expression() if not self.at(")") else None
                self.expect(")")
                ports.append(A.Port(direction=direction, name=name, default=value))
            elif direction and (self.at_any(NET_TYPES) or self.at_any(DECL_MODIFIERS) or self.at("[")):
                kind, range_, signed = self.parse_type_qualifiers()
                while True:
                    token = self.expect_ident()
                    ports.append(A.Port(direction=direction, name=token.text, kind=kind, range=range_,
                                        signed=signed, loc=token.loc,
                                        default_nettype=token.default_nettype or self.default_nettype))
                    if not self.accept(","):
                        break
                    if self.at_any(("input", "output", "inout", "ref")):
                        direction = self.advance().text
                        kind, range_, signed = self.parse_type_qualifiers()
                    elif self.at_any(NET_TYPES) or self.at_any(DECL_MODIFIERS):
                        kind, range_, signed = self.parse_type_qualifiers()
            else:
                token = self.expect_ident()
                ports.append(A.Port(direction=direction, name=token.text, loc=token.loc,
                                    default_nettype=token.default_nettype or self.default_nettype))
            if not self.accept(","):
                break
        self.expect(")")
        return ports

    # ------------------------------------------------------------------ #
    # Module items
    # ------------------------------------------------------------------ #
    def parse_typedef(self) -> A.Typedef:
        start = self.expect("typedef")
        if self.at("struct") or self.at("union"):
            spec = self.parse_struct_union_spec()
        elif self.at("enum"):
            spec = self.parse_enum_spec()
        else:
            kind, range_, signed, type_name, _ = self.parse_data_type()
            spec = A.TypeSpec(kind=kind or "logic", range=range_, signed=signed, name=type_name)
        name = self.expect_ident().text
        self.expect(";")
        self.typedef_names.add(name)
        return A.Typedef(type_spec=spec, name=name, loc=start.loc)

    def parse_module_item(self) -> list[A.ModuleItem]:
        token = self.peek()
        if token.text == "import":
            if self.peek(1).kind == "string":
                return [self.parse_dpi_import()]
            return self.parse_imports()
        if token.text == "covergroup":
            group = self.parse_covergroup()
            self.covergroup_names.add(group.name)
            return [group]
        if token.text in self.covergroup_names:
            return [self.parse_covergroup_handle()]
        if token.text in ("export",):
            raise ParseError("DPI export declarations are unsupported", token)
        if token.text == "context":
            raise ParseError("DPI/context import/export declarations are unsupported", token)
        if token.text == "modport":
            raise ParseError("modport declarations are not implemented", token)
        if token.text == "clocking":
            raise ParseError("clocking blocks and clocking skews are not implemented", token)
        if token.text == "specify":
            return self.parse_specify()
        if token.text == "endspecify":
            raise ParseError("endspecify without specify", token)
        if token.text == "virtual":
            raise ParseError("virtual interfaces are not implemented", token)
        if token.text == "typedef":
            return [self.parse_typedef()]
        if token.text in ("parameter", "localparam"):
            return self.parse_parameter_declaration()
        if self.starts_type():
            return self.parse_net_declaration()
        if token.text == "assign":
            return [self.parse_continuous_assign()]
        if token.text in GATE_PRIMITIVES:
            return self.parse_gate_primitive()
        if token.text in PROCEDURAL_WORDS:
            return [self.parse_procedural_block()]
        if token.text in ASSERTION_WORDS:
            return [A.AssertionDecl(assertion=self.parse_assertion(), loc=token.loc)]
        if token.text == "generate":
            return [self.parse_generate()]
        if token.text in ("function", "task"):
            return [self.parse_function_or_task()]
        if token.text == ";":
            self.advance()
            return [A.EmptyItem(loc=token.loc)]
        if token.text == "default_nettype":
            self.advance()
            return [A.EmptyItem(loc=token.loc)]
        if token.text in ("initial", "always"):
            return [self.parse_procedural_block()]
        if token.kind in ("ident", "keyword") and not token.text.startswith("$"):
            return [self.parse_instance()]
        raise ParseError(f"unsupported module item {token.text!r}", token)

    def parse_covergroup(self) -> A.CovergroupDecl:
        start = self.expect("covergroup")
        name = self.expect_ident().text
        clock = None
        if self.at("@"):
            events = self.parse_event_control().events
            if len(events) != 1 or events[0][0] not in ("posedge", "negedge"):
                raise ParseError("covergroup supports one posedge/negedge clock", start)
            clock = events[0]
        self.expect(";")
        points: list[A.CoverPoint] = []
        crosses: list[A.CoverCross] = []
        while not self.at("endgroup") and self.peek().kind != "eof":
            label = None
            if self.peek(1).text == ":":
                label = self.expect_ident().text
                self.expect(":")
            if self.at("coverpoint"):
                token = self.advance()
                signal = self.expect_ident().text
                point = A.CoverPoint(name=label or signal, signal=signal, loc=token.loc)
                if self.accept("{"):
                    while not self.at("}") and self.peek().kind != "eof":
                        bin_start = self.expect("bins")
                        bin_name = self.expect_ident().text
                        self.expect("=")
                        self.expect("{")
                        values = []
                        while not self.at("}") and self.peek().kind != "eof":
                            number = self.advance()
                            if number.kind != "number" or number.value.to_uint() is None:
                                raise ParseError("covergroup bins require known integral constants", number)
                            values.append(number.value.to_uint())
                            if not self.accept(","):
                                break
                        self.expect("}")
                        self.expect(";")
                        if not values or bin_name in {item.name for item in point.bins}:
                            raise ParseError("empty or duplicate covergroup bin", bin_start)
                        point.bins.append(A.CoverBin(name=bin_name, values=values, loc=bin_start.loc))
                    self.expect("}")
                else:
                    raise ParseError("coverpoint requires explicit bins", token)
                self.accept(";")
                if point.name in {item.name for item in points}:
                    raise ParseError("duplicate coverpoint name", token)
                points.append(point)
            elif self.at("cross"):
                token = self.advance()
                members = [self.expect_ident().text]
                self.expect(",")
                members.append(self.expect_ident().text)
                if self.at(",") or self.at("{"):
                    raise ParseError("only a two-coverpoint cross without options is supported", self.peek())
                self.expect(";")
                crosses.append(A.CoverCross(name=label or "_X_".join(members),
                                            points=members, loc=token.loc))
            else:
                raise ParseError("unsupported covergroup item", self.peek())
        self.expect("endgroup")
        if self.accept(":"):
            self.expect(name)
        self.accept(";")
        known = {point.name for point in points}
        for cross in crosses:
            if any(member not in known for member in cross.points):
                raise ParseError("cross references an unknown coverpoint", start)
        if not points:
            raise ParseError("covergroup requires explicit coverpoints", start)
        return A.CovergroupDecl(name=name, clock=clock, points=points,
                                crosses=crosses, loc=start.loc)

    def parse_covergroup_handle(self) -> A.CovergroupHandle:
        start = self.advance()
        name = self.expect_ident().text
        self.expect("=")
        self.expect("new")
        if self.accept("("):
            self.expect(")")
        self.expect(";")
        return A.CovergroupHandle(type_name=start.text, name=name, loc=start.loc)

    def parse_dpi_import(self) -> A.DPIImport:
        start = self.expect("import")
        language = self.advance()
        if language.kind != "string" or language.text != "DPI-C":
            raise ParseError("only DPI-C imports are supported", language)
        if self.at_any({"pure", "context"}):
            raise ParseError("pure/context DPI imports are not implemented", self.peek())
        declaration = self.advance()
        if declaration.text not in ("function", "task"):
            raise ParseError("expected DPI function or task", declaration)
        return_kind = "void" if declaration.text == "task" else self.expect_ident().text
        if return_kind not in ("void", "int", "integer"):
            raise ParseError("unsupported DPI return type (only int/void)", declaration)
        if self.at_any({"signed", "unsigned"}):
            raise ParseError("DPI signed/unsigned qualifiers are not implemented", self.peek())
        name = self.expect_ident().text
        c_name = name
        # Explicit C aliases use import "DPI-C" function int c_name = sv_name(...).
        # Reject rather than guessing unsupported alias syntax for now.
        if self.at("="):
            raise ParseError("DPI C symbol aliases are not implemented", self.peek())
        self.expect("(")
        args: list[str] = []
        while not self.at(")") and self.peek().kind != "eof":
            if self.at("input"):
                self.advance()
            elif self.at_any({"output", "inout", "ref", "const"}):
                raise ParseError("only input DPI arguments are supported", self.peek())
            kind = self.expect_ident()
            if kind.text not in ("int", "integer"):
                raise ParseError("unsupported DPI argument type (only int)", kind)
            if self.at_any({"signed", "unsigned"}):
                raise ParseError("DPI signed/unsigned qualifiers are not implemented", self.peek())
            self.expect_ident()
            if self.at("["):
                raise ParseError("DPI array arguments are not implemented", self.peek())
            args.append(kind.text)
            if not self.accept(","):
                break
        self.expect(")")
        self.expect(";")
        return A.DPIImport(name=name, c_name=c_name, return_kind=return_kind,
                           args=args, loc=start.loc)

    def parse_specify(self) -> list[A.TimingCheck]:
        start = self.expect("specify")
        checks: list[A.TimingCheck] = []
        while not self.at("endspecify") and self.peek().kind != "eof":
            task = self.peek()
            if task.text not in ("$setup", "$hold"):
                raise ParseError(f"unsupported specify item {task.text!r}", task)
            self.advance()
            self.expect("(")
            if task.text == "$setup":
                data = self.expect_ident().text
                self.expect(",")
                edge = self.accept_any({"posedge", "negedge"})
                if edge is None:
                    raise ParseError("timing check reference requires posedge or negedge", self.peek())
                reference = self.expect_ident().text
            else:
                edge = self.accept_any({"posedge", "negedge"})
                if edge is None:
                    raise ParseError("timing check reference requires posedge or negedge", self.peek())
                reference = self.expect_ident().text
                self.expect(",")
                data = self.expect_ident().text
            self.expect(",")
            limit = self.parse_expression()
            self.expect(")")
            self.expect(";")
            checks.append(A.TimingCheck(kind=task.text[1:], data=data,
                                        reference=reference, edge=edge.text,
                                        limit=limit, loc=task.loc))
        if self.peek().kind == "eof":
            raise ParseError("unterminated specify block", start)
        self.expect("endspecify")
        return checks

    def parse_gate_primitive(self) -> list[A.ModuleItem]:
        """Lower simple gate primitives into continuous assignments.

        Supports and/nand/or/nor/xor/xnor (first terminal is the output) and
        not/buf (last terminal is the output). Delays are accepted but ignored.
        """
        start = self.advance()
        kind = start.text
        if self.at("#"):
            self.parse_delay()
        if self.peek().kind == "ident" and not self.at("("):
            self.advance()  # optional instance name: not n(out, in)
        self.expect("(")
        terms: list[A.Expr] = []
        while not self.at(")") and self.peek().kind != "eof":
            terms.append(self.parse_expression(stop_assignment=True))
            if not self.accept(","):
                break
        self.expect(")")
        if self.peek().kind == "ident" and not self.at(";"):
            self.advance()  # optional instance name
        self.expect(";")
        if len(terms) < 2:
            self.diag.error(f"gate primitive {kind!r} needs at least two terminals", start.loc)
            return []
        if kind in ("not", "buf"):
            output = terms[0]
            sources = terms[1:]
        else:
            output = terms[0]
            sources = terms[1:]
        op = {"and": "&", "nand": "&", "or": "|", "nor": "|", "xor": "^", "xnor": "^"}.get(kind)
        if op:
            value = sources[0]
            for source in sources[1:]:
                value = A.Binary(op=op, left=value, right=source, loc=start.loc)
            if kind in ("nand", "nor", "xnor"):
                value = A.Unary(op="~", operand=value, loc=start.loc)
        else:
            value = sources[0]
            if kind == "not":
                value = A.Unary(op="~", operand=value, loc=start.loc)
        return [A.ContinuousAssign(target=output, value=value, loc=start.loc, primitive=True)]

    def parse_parameter_declaration(self) -> list[A.ModuleItem]:
        start = self.advance()
        kind = start.text
        _, range_, signed = self.parse_type_qualifiers()
        result: list[A.ParamDecl] = []
        while True:
            name = self.expect_ident().text
            value = self.parse_expression() if self.accept("=") else A.Literal(Bits("x"))
            result.append(A.ParamDecl(name=name, expr=value, range=range_, signed=signed, kind=kind, loc=start.loc))
            if not self.accept(","):
                break
        self.expect(";")
        return result

    def starts_type(self, offset: int = 0) -> bool:
        token = self.peek(offset)
        if token.text in ("event", "mailbox", "semaphore"):
            return self.peek(offset + 1).kind in ("ident", "keyword")
        if token.text in self.class_names:
            return self.peek(offset + 1).kind in ("ident", "keyword")
        if token.text in NET_TYPES or token.text in DECL_MODIFIERS or token.text in ("struct", "union", "enum"):
            return True
        if token.text not in self.typedef_names:
            return False
        look = offset + 1
        while self.peek(look).text in ("signed", "unsigned"):
            look += 1
        if self.peek(look).text == "[":
            depth = 0
            while self.peek(look).kind != "eof":
                if self.peek(look).text == "[":
                    depth += 1
                elif self.peek(look).text == "]":
                    depth -= 1
                    look += 1
                    if depth == 0:
                        break
                look += 1
        return self.peek(look).kind in ("ident", "keyword")

    def parse_enum_spec(self) -> A.TypeSpec:
        start = self.expect("enum")
        base_kind, base_range, base_signed = "int", None, False
        if not self.at("{"):
            base_kind, base_range, base_signed, _, _ = self.parse_data_type()
            if not base_kind:
                base_kind = "int"
        self.expect("{")
        members: list[A.EnumMember] = []
        while not self.at("}") and self.peek().kind != "eof":
            name = self.expect_ident().text
            value = self.parse_expression() if self.accept("=") else None
            members.append(A.EnumMember(name=name, value=value, loc=start.loc))
            if not self.accept(","):
                break
        self.expect("}")
        return A.TypeSpec(kind="enum", base_kind=base_kind, base_range=base_range,
                          base_signed=base_signed, enum_members=members, packed=True)

    def parse_struct_union_spec(self) -> A.TypeSpec:
        start = self.advance()
        kind = start.text
        packed = self.accept("packed") is not None
        if not packed:
            raise ParseError("unpacked struct/union is not supported", start)
        self.accept("signed")
        self.accept("unsigned")
        self.expect("{")
        members: list[A.Decl] = []
        while not self.at("}") and self.peek().kind != "eof":
            member_kind, member_range, member_signed, type_name, type_spec = self.parse_data_type()
            while True:
                mname = self.expect_ident().text
                array = self.parse_range_opt()
                if array is not None:
                    raise ParseError("unpacked struct/union members are not supported", start)
                members.append(A.Decl(kind=member_kind or "logic", names=[mname], range=member_range,
                                      signed=member_signed, array=array, loc=start.loc,
                                      type_name=type_name, type_spec=type_spec))
                if not self.accept(","):
                    break
            self.expect(";")
        self.expect("}")
        return A.TypeSpec(kind=kind, members=members, packed=packed)

    def parse_data_type(self):
        signed = False
        type_spec = None
        type_name = ""
        if self.at_any({"event", "mailbox", "semaphore"}):
            kind = self.advance().text
        elif self.at("struct") or self.at("union"):
            type_spec = self.parse_struct_union_spec()
            kind = type_spec.kind
        elif self.at("enum"):
            type_spec = self.parse_enum_spec()
            kind = "enum"
        elif self.peek().text in self.typedef_names and not self.at_any(NET_TYPES):
            type_name = self.advance().text
            kind = "user_type"
            while self.at("signed") or self.at("unsigned"):
                signed = self.advance().text == "signed"
        elif self.peek().text in self.class_names:
            type_name = self.advance().text
            kind = "class"
        else:
            kind = ""
            while self.at_any(NET_TYPES) or self.at_any(DECL_MODIFIERS):
                token = self.advance()
                if token.text in NET_TYPES:
                    kind = token.text
                elif token.text == "signed":
                    signed = True
                elif token.text == "unsigned":
                    signed = False
        range_ = self.parse_range_opt()
        if type_spec is not None and range_ is not None:
            raise ParseError("packed dimensions after a composite type are not supported", self.peek())
        return kind, range_, signed, type_name, type_spec

    def parse_type_qualifiers(self) -> tuple[str, A.Range | None, bool]:
        kind, range_, signed, _, _ = self.parse_data_type()
        return kind, range_, signed

    def parse_range_opt(self) -> A.Range | None:
        if not self.accept("["):
            return None
        left = self.parse_expression()
        mode = ":"
        if self.accept("+:"):
            mode = "+:"
        elif self.accept("-:"):
            mode = "-:"
        else:
            self.expect(":")
        right = self.parse_expression()
        self.expect("]")
        return A.Range(left=left, right=right, mode=mode)

    def parse_net_declaration(self) -> list[A.ModuleItem]:
        start = self.peek()
        kind, range_, signed, type_name, type_spec = self.parse_data_type()
        declarations = []
        while True:
            name = self.expect_ident().text
            array = None
            container, index_kind, bound = "", "", None
            if self.at("[") and self.peek(1).text == "]":
                self.advance(); self.advance()
                container = "dynamic"
            elif self.at("[") and self.peek(1).text == "$":
                self.advance(); self.advance()
                container = "queue"
                if self.accept(":"):
                    bound = self.parse_expression()
                self.expect("]")
            elif self.at("[") and self.peek(1).text in (
                    "int", "integer", "byte", "shortint", "longint", "string", "*"):
                self.advance()
                index_kind = self.advance().text
                self.expect("]")
                container = "associative"
            else:
                array = self.parse_range_opt()
            if self.at("["):
                raise ParseError("multidimensional unpacked arrays are not supported", self.peek())
            init = self.parse_expression() if self.accept("=") else None
            if kind == "class" and isinstance(init, A.NewObject) and init.args:
                raise ParseError("class constructor arguments are not implemented", start)
            declarations.append(A.Decl(kind=kind or "wire", names=[name], range=range_,
                                       signed=signed, init=init, array=array, loc=start.loc,
                                       container=container, index_kind=index_kind, bound=bound,
                                       type_name=type_name, type_spec=type_spec))
            if not self.accept(","):
                break
        self.expect(";")
        return declarations

    def parse_continuous_assign(self) -> A.ContinuousAssign:
        start = self.expect("assign")
        delay = self.parse_delay() if self.peek().text == "#" else None
        target = self.parse_expression(stop_assignment=True)
        self.expect("=")
        value = self.parse_expression()
        self.expect(";")
        return A.ContinuousAssign(target=target, value=value, delay=delay, loc=start.loc)

    def parse_procedural_block(self) -> A.ProceduralBlock:
        start = self.advance()
        kind = start.text
        event: A.EventControl | None = None
        if self.at("@"):
            event = self.parse_event_control()
        body = self.parse_statement()
        return A.ProceduralBlock(kind=kind, body=body, event=event, loc=start.loc)

    def parse_instance(self) -> A.InstanceDecl:
        start = self.expect_ident()
        module_name = start.text
        params: list[tuple[str | None, A.Expr]] = []
        connections: list[tuple[str | None, A.Expr | None]] = []
        if self.accept("#"):
            params = self.parse_override_list()
        instances: list[tuple[str, A.Range | None]] = []
        while True:
            name = self.expect_ident().text
            range_ = self.parse_range_opt()
            if self.accept("("):
                connections = self.parse_connection_list()
            instances.append((name, range_))
            if not self.accept(","):
                break
        self.expect(";")
        return A.InstanceDecl(module=module_name, params=params, connections=connections,
                              instances=instances, loc=start.loc)

    def parse_override_list(self) -> list[tuple[str | None, A.Expr]]:
        self.expect("(")
        result: list[tuple[str | None, A.Expr]] = []
        while not self.at(")") and self.peek().kind != "eof":
            if self.accept("."):
                name = self.expect_ident().text
                self.expect("(")
                value = self.parse_expression()
                self.expect(")")
                result.append((name, value))
            else:
                result.append((None, self.parse_expression()))
            if not self.accept(","):
                break
        self.expect(")")
        return result

    def parse_connection_list(self) -> list[tuple[str | None, A.Expr | None]]:
        result: list[tuple[str | None, A.Expr | None]] = []
        if self.accept(".*"):
            result.append((None, None))
        while not self.at(")") and self.peek().kind != "eof":
            if self.accept("."):
                name = self.expect_ident().text
                self.expect("(")
                value = self.parse_expression() if not self.at(")") else None
                self.expect(")")
                result.append((name, value))
            elif self.at(","):
                result.append((None, None))
            else:
                result.append((None, self.parse_expression()))
            if not self.accept(","):
                break
        self.expect(")")
        return result

    # ------------------------------------------------------------------ #
    # Generate / functions
    # ------------------------------------------------------------------ #
    def parse_generate(self) -> A.GenerateDecl:
        start = self.expect("generate")
        items: list[A.ModuleItem] = []
        genvar: str | None = None
        init = cond = end_expr = step = None
        kind = "generic"
        label = ""
        if self.at("for"):
            kind = "for"
            self.advance()
            wrapped = self.accept("(")
            if self.at("genvar"):
                self.advance()
            genvar = self.expect_ident().text
            self.expect("=")
            init = A.Assign(target=A.Identifier(name=genvar), value=self.parse_expression())
            self.expect(";")
            cond = self.parse_expression()
            self.expect(";")
            step_name = self.expect_ident().text
            self.expect("=")
            step = A.Assign(target=A.Identifier(name=step_name), value=self.parse_expression())
            if wrapped:
                self.expect(")")
        elif self.at("if"):
            kind = "if"
            self.advance()
            wrapped = self.accept("(")
            cond = self.parse_expression()
            if wrapped:
                self.expect(")")
        elif self.at("case"):
            kind = "case"
            self.advance()
            wrapped = self.accept("(")
            cond = self.parse_expression()
            if wrapped:
                self.expect(")")
        else_items: list[A.ModuleItem] = []
        in_else = False
        while self.peek().kind != "eof" and not self.at("endgenerate"):
            if self.at("else"):
                self.advance()
                in_else = True
                continue
            if self.at("begin"):
                self.advance()
                branch_label = ""
                if self.accept(":"):
                    branch_label = self.expect_ident().text
                branch: list[A.ModuleItem] = []
                while self.peek().kind != "eof" and not self.at("end"):
                    try:
                        branch.extend(self.parse_module_item())
                    except ParseError as exc:
                        self.report(exc)
                        self.advance()
                self.expect("end")
                if in_else:
                    else_items.extend(branch)
                else:
                    label = branch_label or label
                    items.extend(branch)
            elif self.at("end"):
                self.advance()
            else:
                try:
                    parsed = self.parse_module_item()
                    (else_items if in_else else items).extend(parsed)
                except ParseError as exc:
                    self.report(exc)
                    self.advance()
        self.expect("endgenerate")
        return A.GenerateDecl(items=items, else_items=else_items, genvar=genvar, init=init,
                              cond=cond, end_expr=end_expr, step=step, label=label,
                              kind=kind, loc=start.loc)

    def parse_function_or_task(self) -> A.FunctionDecl | A.TaskDecl:
        start = self.advance()
        is_function = start.text == "function"
        automatic = False
        if self.at("automatic") or self.at("static"):
            automatic = self.advance().text == "automatic"
        return_range: A.Range | None = None
        return_kind = "logic"
        signed = False
        if is_function:
            if self.at("void"):
                return_kind = self.advance().text
            while self.at_any(NET_TYPES) or self.at_any(DECL_MODIFIERS):
                token = self.advance()
                if token.text in NET_TYPES:
                    return_kind = token.text
                elif token.text == "signed":
                    signed = True
            return_range = self.parse_range_opt()
        name = self.expect_ident().text
        args: list[A.Decl] = []
        if self.accept("("):
            while not self.at(")") and self.peek().kind != "eof":
                direction = "input"
                if self.at_any(("input", "output", "inout", "ref")):
                    direction = self.advance().text
                kind, range_, arg_signed, type_name, _ = self.parse_data_type()
                names: list[str] = []
                while True:
                    names.append(self.expect_ident().text)
                    if not self.accept(","):
                        break
                args.append(
                    A.Decl(
                        kind=kind or "logic",
                        names=names,
                        range=range_,
                        signed=arg_signed,
                        direction=direction,
                        type_name=type_name,
                    )
                )
                if not self.accept(","):
                    break
            self.expect(")")
        self.expect(";")
        body = self.parse_block(expect_end=("endfunction" if is_function else "endtask"))
        if is_function:
            return A.FunctionDecl(name=name, args=args, body=body, return_range=return_range,
                                  return_kind=return_kind, signed=signed, automatic=automatic,
                                  loc=start.loc)
        return A.TaskDecl(name=name, args=args, body=body, automatic=automatic, loc=start.loc)

    # ------------------------------------------------------------------ #
    # Statements
    # ------------------------------------------------------------------ #
    def parse_statement(self, require_semicolon: bool = True) -> A.Stmt:
        token = self.peek()
        if self.starts_type():
            return A.DeclStmt(declarations=self.parse_net_declaration(), loc=token.loc)
        if token.text == "foreach":
            self.advance()
            self.expect("(")
            name = self.expect_ident().text
            self.expect("[")
            index = self.expect_ident().text
            self.expect("]")
            self.expect(")")
            return A.ForeachStmt(array=name, index=index, body=self.parse_statement(), loc=token.loc)
        if token.text == "begin":
            return self.parse_block()
        if token.text == "fork":
            return self.parse_fork()
        if token.text == "if":
            return self.parse_if()
        if token.text in ("case", "casez", "casex"):
            return self.parse_case()
        if token.text == "for":
            return self.parse_for()
        if token.text == "while":
            self.advance()
            cond = self.parse_parenthesized_expr()
            return A.WhileStmt(cond=cond, body=self.parse_statement(), loc=token.loc)
        if token.text == "repeat":
            self.advance()
            count = self.parse_parenthesized_expr()
            return A.RepeatStmt(count=count, body=self.parse_statement(), loc=token.loc)
        if token.text == "forever":
            self.advance()
            return A.ForeverStmt(body=self.parse_statement(), loc=token.loc)
        if token.text == "@":
            event = self.parse_event_control()
            event.body = self.parse_statement()
            return event
        if token.text == "#":
            delay = self.parse_delay()
            return A.DelayStmt(amount=delay, body=self.parse_statement(), loc=token.loc)
        if token.text == "wait":
            self.advance()
            cond = self.parse_parenthesized_expr()
            return A.WaitStmt(cond=cond, body=self.parse_statement(), loc=token.loc)
        if token.text in ASSERTION_WORDS:
            assertion = self.parse_assertion()
            return assertion
        if token.text in ("force", "release"):
            self.advance()
            target = self.parse_expression(stop_assignment=True)
            value = None
            if token.text == "force":
                self.expect("=")
                value = self.parse_expression()
            self.expect(";")
            if token.text == "force":
                return A.ForceStmt(target=target, value=value, loc=token.loc)
            return A.ReleaseStmt(target=target, loc=token.loc)
        if token.text == "return":
            self.advance()
            value = self.parse_expression() if not self.at(";") else None
            self.expect(";")
            return A.ReturnStmt(value=value, loc=token.loc)
        if token.text == "break":
            self.advance(); self.expect(";")
            return A.BreakStmt(loc=token.loc)
        if token.text == "continue":
            self.advance(); self.expect(";")
            return A.ContinueStmt(loc=token.loc)
        if token.text == "->":
            self.advance()
            name = self.expect_ident().text
            self.expect(";")
            return A.TriggerEvent(name=name, loc=token.loc)
        if token.text == ";":
            self.advance()
            return A.Block(loc=token.loc)
        if token.kind in ("ident", "keyword") and self.peek(1).text == ":" and token.text.startswith("label_"):
            self.advance(); self.advance()
            return A.LabelStmt(name=token.text, body=self.parse_statement(), loc=token.loc)

        expr = self.parse_expression(stop_assignment=True)
        if self.at("=") or self.at("<="):
            op = self.advance().text
            delay = None
            if self.at("#"):
                delay = self.parse_delay()
            value = self.parse_expression()
            if isinstance(value, A.NewObject) and value.args:
                raise ParseError("class constructor arguments are not implemented", token)
            if require_semicolon:
                self.expect(";")
            else:
                self.accept(";")
            return A.Assign(target=expr, value=value, blocking=(op == "="), delay=delay, loc=token.loc)
        if self.at("++") or self.at("--"):
            op = self.advance().text
            if require_semicolon:
                self.expect(";")
            else:
                self.accept(";")
            return A.Assign(target=expr, value=A.Binary(op="+" if op == "++" else "-", left=expr,
                                                         right=A.Literal(value=Bits.from_int(1, 32))), loc=token.loc)
        if require_semicolon:
            self.expect(";")
        else:
            self.accept(";")
        return A.ExprStmt(expr=expr, loc=token.loc)

    def parse_block(self, expect_end: str = "end") -> A.Block:
        # Procedural blocks always start with `begin`. Function/task bodies may
        # use `begin`/`end`, or a single statement with `endfunction`/`endtask`.
        has_begin = self.at("begin")
        if expect_end == "end" or has_begin:
            start = self.expect("begin")
        else:
            start = self.peek()
        name = ""
        if has_begin and self.accept(":"):
            name = self.expect_ident().text
        statements: list[A.Stmt] = []
        while self.peek().kind != "eof" and not self.at(expect_end):
            before = self.pos
            try:
                statements.append(self.parse_statement())
            except ParseError as exc:
                self.report(exc)
                self.skip_to_semicolon()
            if self.pos == before:
                self.advance()
        self.expect(expect_end)
        if self.at(":") and name:
            self.advance()
            self.expect_ident()
        return A.Block(statements=statements, name=name, loc=start.loc)

    def parse_fork(self) -> A.ForkStmt:
        start = self.expect("fork")
        name = self.expect_ident().text if self.accept(":") else ""
        branches = []
        while self.peek().kind != "eof" and not self.at_any({"join", "join_any", "join_none"}):
            branches.append(self.parse_statement())
        if self.peek().kind == "eof":
            raise ParseError("unterminated fork; expected join/join_any/join_none", self.peek())
        mode = self.advance().text
        if self.accept(":"):
            closing = self.expect_ident()
            if not name or closing.text != name:
                raise ParseError("fork closing label does not match opening label", closing)
        return A.ForkStmt(branches=branches, mode=mode, name=name, loc=start.loc)

    def parse_if(self) -> A.IfStmt:
        start = self.expect("if")
        cond = self.parse_parenthesized_expr()
        then_body = self.parse_statement()
        else_body = None
        if self.accept("else"):
            # `else if` is handled naturally by parse_statement.
            else_body = self.parse_statement()
        return A.IfStmt(cond=cond, then_body=then_body, else_body=else_body, loc=start.loc)

    def parse_case(self) -> A.CaseStmt:
        start = self.advance()
        kind = start.text
        cond = self.parse_parenthesized_expr()
        items: list[A.CaseItem] = []
        default: A.Stmt | None = None
        while self.peek().kind != "eof" and not self.at("endcase"):
            if self.at("default"):
                self.advance()
                self.accept(":")
                default = self.parse_statement()
            else:
                exprs = [self.parse_expression()]
                while self.accept(","):
                    exprs.append(self.parse_expression())
                self.expect(":")
                items.append(A.CaseItem(exprs=exprs, body=self.parse_statement()))
        self.expect("endcase")
        return A.CaseStmt(cond=cond, items=items, default=default, kind=kind, loc=start.loc)

    def parse_for(self) -> A.ForStmt:
        start = self.expect("for")
        self.expect("(")
        init: A.Stmt | None = None
        if not self.at(";"):
            init = self.parse_statement()
        else:
            self.advance()
        cond = self.parse_expression() if not self.at(";") else None
        self.expect(";")
        step = None
        if not self.at(")"):
            step = self.parse_statement(require_semicolon=False)
        self.expect(")")
        return A.ForStmt(init=init, cond=cond, step=step, body=self.parse_statement(), loc=start.loc)

    def parse_assertion(self) -> A.AssertionStmt:
        start = self.advance()
        kind = start.text
        clock: tuple[str, A.Expr] | None = None
        is_property = False
        if self.accept("property"):
            is_property = True
            # Concurrent assertions wrap the sampling event and the property
            # in one set of parentheses: assert property (@(posedge clk) p);
            wrapped = self.accept("(")
            if self.at("@"):
                control = self.parse_event_control()
                if control.events:
                    clock = control.events[0]
            disable_iff = None
            if self.accept("disable"):
                if clock is None:
                    raise ParseError("disable iff requires a supported explicit property clock", self.peek())
                self.expect("iff")
                self.expect("(")
                disable_iff = self.parse_expression()
                self.expect(")")
            expr = self.parse_expression()
            if wrapped:
                self.expect(")")
        else:
            disable_iff = None
            expr = self.parse_expression()
        pass_action = None
        if not self.at("else"):
            pass_action = self.parse_statement()
        if self.at("else"):
            self.advance()
            action = self.parse_statement()
        else:
            action = None
        return A.AssertionStmt(kind=kind, expr=expr, action=action, pass_action=pass_action,
                               clock=clock, disable_iff=disable_iff, loc=start.loc,
                               is_property=is_property)

    def parse_event_control(self) -> A.EventControl:
        start = self.expect("@")
        events: list[tuple[str, A.Expr]] = []
        if self.accept("("):
            if self.accept("*"):
                events.append(("change", A.Identifier(name("*"))))
            else:
                while not self.at(")") and self.peek().kind != "eof":
                    kind = "change"
                    if self.at_any(EVENT_WORDS):
                        kind = self.advance().text
                    expr = self.parse_expression()
                    events.append((kind, expr))
                    if not self.accept("or") and not self.accept(","):
                        break
            self.expect(")")
        else:
            events.append(("change", self.parse_expression()))
        return A.EventControl(events=events, loc=start.loc)

    def parse_delay(self) -> A.Expr:
        self.expect("#")
        if self.accept("("):
            value = self.parse_expression()
            self.expect(")")
            return value
        number = self.expect_ident() if self.peek().kind != "number" else self.advance()
        if number.kind == "number" and isinstance(number.value, Bits):
            return A.Literal(value=number.value, raw=number.text, loc=number.loc)
        return A.Literal(value=Bits.from_int(int(number.text) if number.text.isdigit() else 0, 32),
                         raw=number.text, loc=number.loc)

    def parse_parenthesized_expr(self) -> A.Expr:
        self.expect("(")
        expr = self.parse_expression()
        self.expect(")")
        return expr

    # ------------------------------------------------------------------ #
    # Expressions
    # ------------------------------------------------------------------ #
    def parse_expression(self, min_prec: int = 0, stop_assignment: bool = False) -> A.Expr:
        left = self.parse_unary()
        while True:
            token = self.peek()
            op = token.text if token.kind == "symbol" else ""
            if stop_assignment and op == "<=":
                break
            prec = BINARY_PRECEDENCE.get(op)
            if prec is None or prec < min_prec:
                break
            self.advance()
            if op == "##":
                delay = self.parse_unary()
                if self._starts_expression(self.peek()):
                    consequent = self.parse_expression(prec)
                    sequence = A.Binary(op="##", left=delay, right=consequent, loc=token.loc)
                    # Keep a leading antecedent (`a ##1 b`) so the assertion
                    # engine can sample it separately from the delay.
                    left = (
                        A.Binary(op="##", left=left, right=sequence, loc=token.loc)
                        if not isinstance(left, A.Literal)
                        else sequence
                    )
                else:
                    left = A.Binary(op="##", left=left, right=delay, loc=token.loc)
                continue
            next_prec = prec + 1 if op == "**" else prec
            right = self.parse_expression(next_prec)
            left = A.Binary(op=op, left=left, right=right, loc=token.loc)
        if min_prec <= 0 and self.at("?") and not stop_assignment:
            token = self.advance()
            true_expr = self.parse_expression()
            self.expect(":")
            false_expr = self.parse_expression()
            left = A.Ternary(cond=left, true_expr=true_expr, false_expr=false_expr, loc=token.loc)
        return left

    @staticmethod
    def _starts_expression(token: Token) -> bool:
        if token.kind in ("number", "string", "ident"):
            return True
        return token.text in ("(", "{") or token.text in UNARY_OPS

    def parse_unary(self) -> A.Expr:
        token = self.peek()
        if token.kind == "symbol" and token.text in UNARY_OPS:
            self.advance()
            return A.Unary(op=token.text, operand=self.parse_unary(), loc=token.loc)
        return self.parse_postfix()

    def parse_postfix(self) -> A.Expr:
        expr = self.parse_primary()
        while True:
            if self.accept("."):
                field = self.expect_ident().text
                if isinstance(expr, A.Identifier):
                    expr = A.Identifier(name=expr.name + "." + field, loc=expr.loc)
                elif (
                    isinstance(expr, A.Select)
                    and isinstance(expr.base, A.Identifier)
                    and isinstance(expr.index, A.Literal)
                    and hasattr(expr.index.value, "to_uint")
                ):
                    index = expr.index.value.to_uint()
                    expr = A.Identifier(name=f"{expr.base.name}[{index}].{field}", loc=expr.loc)
                else:
                    raise ParseError("field select on non-identifier", self.peek())
            elif self.accept("["):
                left = self.parse_expression()
                if self.accept("+:"):
                    mode = "+:"
                elif self.accept("-:"):
                    mode = "-:"
                elif self.accept(":"):
                    mode = ":"
                else:
                    expr = A.Select(base=expr, index=left, loc=expr.loc)
                    self.expect("]")
                    continue
                right = self.parse_expression()
                self.expect("]")
                expr = A.Slice(base=expr, left=left, right=right, mode=mode, loc=expr.loc)
            elif self.accept("("):
                args: list[A.Expr] = []
                while not self.at(")") and self.peek().kind != "eof":
                    args.append(self.parse_expression())
                    if not self.accept(","):
                        break
                self.expect(")")
                if isinstance(expr, A.Call) and expr.name.startswith("$") and not expr.args:
                    # System tasks are created as zero-argument calls by the
                    # primary parser; attach the explicit argument list here.
                    expr.args = args
                elif isinstance(expr, A.Identifier):
                    expr = A.Call(name=expr.name, args=args, loc=expr.loc)
                else:
                    raise ParseError("function call on non-identifier", self.peek())
            else:
                break
        return expr

    def parse_primary(self) -> A.Expr:
        token = self.peek()
        if self.accept("new"):
            if self.accept("("):
                args = []
                while not self.at(")") and self.peek().kind != "eof":
                    args.append(self.parse_expression())
                    if not self.accept(","):
                        break
                self.expect(")")
                return A.NewObject(args=args, loc=token.loc)
            if not self.at("["):
                return A.NewObject(loc=token.loc)
            self.expect("[")
            size = self.parse_expression()
            self.expect("]")
            initial = None
            if self.accept("("):
                initial = self.parse_expression()
                self.expect(")")
            return A.NewArray(size=size, initial=initial, loc=token.loc)
        if self.accept("'"):
            self.expect("{")
            items = []
            if not self.at("}"):
                items.append(self.parse_expression())
                while self.accept(","):
                    items.append(self.parse_expression())
            self.expect("}")
            return A.ArrayLiteral(items=items, loc=token.loc)
        if token.kind == "number":
            self.advance()
            return A.Literal(value=token.value, raw=token.text, loc=token.loc)
        if token.kind == "string":
            self.advance()
            return A.Literal(value=str(token.value), raw=token.text, loc=token.loc)
        if token.kind in ("ident", "keyword"):
            self.advance()
            name = token.text
            if name == "null":
                return A.NullObject(loc=token.loc)
            if name == "$":
                return A.Identifier(name=name, loc=token.loc)
            if name.startswith("$"):
                # System tasks/functions are always calls, even with no
                # parentheses (e.g. ``$finish;`` and ``$time``).
                return A.Call(name=name, args=[], loc=token.loc)
            while self.at(".") or self.at("::"):
                delimiter = self.advance().text
                name += delimiter + self.expect_ident().text
            return A.Identifier(name=name, loc=token.loc,
                                default_nettype=token.default_nettype or self.default_nettype)
        if self.accept("{"):
            if self.accept("}"):
                return A.ArrayLiteral(items=[], loc=token.loc)
            # Replication: {count{expr}} versus concatenation: {a, b}
            if self.peek().kind == "number" or self.peek().text == "(":
                saved = self.pos
                count = self.parse_expression()
                if self.accept("{"):
                    item = self.parse_expression()
                    while self.accept(","):
                        item = A.Concat(items=[item, self.parse_expression()], loc=token.loc)
                    self.expect("}")
                    self.expect("}")
                    return A.Replicate(count=count, item=item, loc=token.loc)
                self.pos = saved
            items = [self.parse_expression()]
            while self.accept(","):
                items.append(self.parse_expression())
            self.expect("}")
            return A.Concat(items=items, loc=token.loc)
        if self.accept("("):
            expr = self.parse_expression()
            self.expect(")")
            return expr
        raise ParseError(f"unexpected token in expression: {token.text!r}", token)

    # ------------------------------------------------------------------ #
    def skip_to_semicolon(self) -> None:
        while self.peek().kind != "eof" and not self.at(";"):
            if self.at("endmodule") or self.at("end"):
                return
            self.advance()
        self.accept(";")

    def skip_to_comma_or_paren(self) -> None:
        while self.peek().kind != "eof" and not self.at(",") and not self.at(")"):
            self.advance()


def parse_tokens(tokens: list[Token], diag: DiagnosticBag | None = None) -> A.SourceFile:
    return Parser(tokens, diag).parse_source(tokens[0].loc.file if tokens else "<unknown>")
