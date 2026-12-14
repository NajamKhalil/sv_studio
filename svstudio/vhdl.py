"""Strict VHDL entity/concurrent-logic frontend for a small mixed-HDL subset."""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import ast as A
from .diagnostics import DiagnosticBag, SourceLocation
from .logic import Bits


@dataclass
class Token:
    text: str
    loc: SourceLocation


_TOKEN = re.compile(
    r"\s+|--[^\n]*|<=|[A-Za-z][A-Za-z_0-9]*|'[01xXzZ]'|\"[01xXzZ_]+\"|"
    r"[0-9]+|[();,:.]|[^\s]"
)


class VHDLError(Exception):
    def __init__(self, message: str, loc: SourceLocation):
        super().__init__(message)
        self.loc = loc


class VHDLParser:
    def __init__(self, text: str, filename: str):
        self.tokens: list[Token] = []
        for match in _TOKEN.finditer(text):
            word = match.group()
            if word.isspace() or word.startswith("--"):
                continue
            line = text.count("\n", 0, match.start()) + 1
            col = match.start() - text.rfind("\n", 0, match.start())
            self.tokens.append(Token(word, SourceLocation(filename, line, col)))
        self.tokens.append(Token("<eof>", SourceLocation(filename, text.count("\n") + 1, 1)))
        self.pos = 0
        self.filename = filename

    def peek(self) -> Token:
        return self.tokens[self.pos]

    def at(self, word: str) -> bool:
        return self.peek().text.lower() == word

    def take(self) -> Token:
        token = self.peek()
        if token.text != "<eof>":
            self.pos += 1
        return token

    def accept(self, word: str) -> bool:
        if self.at(word):
            self.take()
            return True
        return False

    def expect(self, word: str) -> Token:
        if not self.at(word):
            raise VHDLError(f"expected {word!r}, found {self.peek().text!r}", self.peek().loc)
        return self.take()

    def ident(self) -> Token:
        token = self.peek()
        if not re.fullmatch(r"[A-Za-z][A-Za-z_0-9]*", token.text):
            raise VHDLError(f"expected identifier, found {token.text!r}", token.loc)
        return self.take()

    def data_type(self) -> A.Range | None:
        kind = self.ident()
        if kind.text.lower() in ("std_logic", "bit"):
            return None
        if kind.text.lower() not in ("std_logic_vector", "bit_vector"):
            raise VHDLError(f"unsupported VHDL type {kind.text!r}", kind.loc)
        self.expect("(")
        left = self.expect_number()
        direction = self.take()
        if direction.text.lower() not in ("downto", "to"):
            raise VHDLError("expected 'downto' or 'to'", direction.loc)
        right = self.expect_number()
        self.expect(")")
        return A.Range(left=A.Literal(value=Bits.from_int(left, 32)),
                       right=A.Literal(value=Bits.from_int(right, 32)), loc=kind.loc)

    def expect_number(self) -> int:
        token = self.take()
        if not token.text.isdecimal():
            raise VHDLError("expected nonnegative integer bound", token.loc)
        return int(token.text)

    def expr(self, minimum: int = 0) -> A.Expr:
        token = self.take()
        word = token.text.lower()
        if word == "not":
            value: A.Expr = A.Unary(op="~", operand=self.expr(4), loc=token.loc)
        elif word == "(":
            value = self.expr()
            self.expect(")")
        elif re.fullmatch(r"'[01xXzZ]'", token.text):
            value = A.Literal(value=Bits(token.text[1].lower()), loc=token.loc)
        elif re.fullmatch(r'"[01xXzZ_]+"', token.text):
            value = A.Literal(value=Bits(token.text[1:-1].replace("_", "").lower()),
                              loc=token.loc)
        elif re.fullmatch(r"[A-Za-z][A-Za-z_0-9]*", token.text):
            value = A.Identifier(name=word, loc=token.loc, default_nettype="none")
        else:
            raise VHDLError(f"unsupported VHDL expression token {token.text!r}", token.loc)
        operators = {"or": (1, "|"), "nor": (1, "|"), "xor": (2, "^"),
                     "xnor": (2, "^"), "and": (3, "&"), "nand": (3, "&")}
        while self.peek().text.lower() in operators:
            op = self.peek().text.lower()
            precedence, binary = operators[op]
            if precedence < minimum:
                break
            self.take()
            value = A.Binary(op=binary, left=value, right=self.expr(precedence + 1),
                             loc=token.loc)
            if op in ("nor", "nand", "xnor"):
                value = A.Unary(op="~", operand=value, loc=token.loc)
        return value

    def parse(self) -> A.SourceFile:
        for index, token in enumerate(self.tokens[:-1]):
            if token.text == "`" and self.tokens[index + 1].text.lower() == "protect":
                raise VHDLError(
                    "IEEE 1735 VHDL `protect IP is unsupported: no authorized decryption key",
                    token.loc)
        while self.at("library") or self.at("use"):
            kind = self.take()
            spelling = []
            while not self.at(";") and not self.at("<eof>"):
                spelling.append(self.take().text.lower())
            self.expect(";")
            clause = "".join(spelling)
            if (kind.text.lower(), clause) not in (
                    ("library", "ieee"), ("use", "ieee.std_logic_1164.all")):
                raise VHDLError(f"unsupported VHDL {kind.text} clause {clause!r}", kind.loc)
        start = self.expect("entity")
        name = self.ident().text.lower()
        self.expect("is")
        self.expect("port")
        self.expect("(")
        ports: list[A.Port] = []
        while not self.at(")"):
            names = [self.ident()]
            while self.accept(","):
                names.append(self.ident())
            self.expect(":")
            direction = self.take()
            if direction.text.lower() not in ("in", "out"):
                raise VHDLError("only VHDL in/out ports are supported", direction.loc)
            range_ = self.data_type()
            ports.extend(A.Port(name=item.text.lower(), direction="input" if direction.text.lower() == "in"
                                else "output", kind="wire", range=range_, loc=item.loc)
                         for item in names)
            if not self.accept(";"):
                break
        self.expect(")")
        self.expect(";")
        self.expect("end")
        self.accept("entity")
        if self.at(name):
            self.take()
        self.expect(";")
        self.expect("architecture")
        architecture = self.ident().text.lower()
        self.expect("of")
        self.expect(name)
        self.expect("is")
        items: list[A.ModuleItem] = []
        while self.at("signal"):
            self.take()
            names = [self.ident()]
            while self.accept(","):
                names.append(self.ident())
            self.expect(":")
            range_ = self.data_type()
            self.expect(";")
            items.extend(A.Decl(kind="wire", names=[item.text.lower()],
                                range=range_, loc=item.loc) for item in names)
        self.expect("begin")
        destinations: set[str] = set()
        declared = {port.name for port in ports} | {
            item.names[0] for item in items if isinstance(item, A.Decl)}
        while not self.at("end") and not self.at("<eof>"):
            target = self.ident()
            key = target.text.lower()
            if key in destinations:
                raise VHDLError(f"duplicate VHDL assignment to {key!r}", target.loc)
            if key not in {port.name for port in ports if port.direction == "output"} | {
                    item.names[0] for item in items if isinstance(item, A.Decl)}:
                raise VHDLError(f"VHDL assignment target {key!r} is not an output or signal", target.loc)
            destinations.add(key)
            self.expect("<=")
            value = self.expr()
            for node in A.walk_expr(value):
                if isinstance(node, A.Identifier) and node.name not in declared:
                    raise VHDLError(f"undeclared VHDL signal {node.name!r}", node.loc)
            self.expect(";")
            items.append(A.ContinuousAssign(
                target=A.Identifier(name=key, default_nettype="none", loc=target.loc),
                value=value, loc=target.loc))
        self.expect("end")
        self.accept("architecture")
        if self.at(architecture):
            self.take()
        self.expect(";")
        self.expect("<eof>")
        return A.SourceFile(filename=self.filename, loc=start.loc,
                            modules=[A.ModuleDef(name=name, ports=ports, items=items,
                                                 loc=start.loc)])


def parse_vhdl(text: str, filename: str, diag: DiagnosticBag) -> A.SourceFile:
    try:
        return VHDLParser(text, filename).parse()
    except VHDLError as exc:
        diag.error(str(exc), exc.loc)
        diag.raise_if_errors()
        raise
