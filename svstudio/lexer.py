"""Tokenizer for Verilog / SystemVerilog source text."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from .diagnostics import DiagnosticBag, SourceLocation
from .logic import Bits

KEYWORDS = frozenset(
    """
    module endmodule interface endinterface program endprogram package endpackage
    import export parameter localparam defparam specparam
    input output inout ref
    wire wand wor tri triand trior trireg tri0 tri1 supply0 supply1
    reg logic bit byte shortint int longint integer time realtime real shortreal
    signed unsigned genvar
    assign deassign force release
    always always_ff always_comb always_latch initial final
    posegde negedge edge
    begin end fork join join_any join_none event mailbox semaphore
    if else case casez casex endcase unique unique0 priority
    for while repeat forever do break continue return
    function endfunction task endtask
    generate endgenerate
    assert assume cover restrict property sequence endproperty endsequence
    expect disable iff s_always s_eventually s_nexttime
    struct union enum typedef class endclass virtual extends new this super
    rand randc constraint endconstraint solve before
    modport clocking endclocking
    generate endgenerate
    nettype let
    """.split()
)

# Fix common misspellings/aliases in one place.
KEYWORDS = frozenset(set(KEYWORDS) | {"posedge", "negedge"}) - {"posegde"}

MULTI_CHAR_SYMBOLS = sorted(
    [
        "<<<", ">>>", "<<=", ">>=", "<<", ">>", "===", "!==", "==", "!=", "<=", ">=",
        "&&", "||", "++", "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=",
        "^=", "~&", "~|", "^~", "~^", "->", "=>", "|->", "|=>", "##",
        "::", ".*", "+:", "-:", "!!",
    ],
    key=len,
    reverse=True,
)

IDENT_RE = re.compile(r"[a-zA-Z_$][a-zA-Z0-9_$]*")


@dataclass
class Token:
    kind: str
    text: str
    loc: SourceLocation
    value: object = None
    default_nettype: str | None = None
    timescale: tuple[int, str, int, str] | None = None

    def is_(self, text: str) -> bool:
        return self.text == text

    def __str__(self) -> str:
        return f"{self.text!r}@{self.loc}"


class Lexer:
    """Turn processed source text into a flat token stream."""

    def __init__(
        self,
        text: str,
        filename: str,
        diag: DiagnosticBag | None = None,
        line_map: Sequence[tuple[str, int]] | None = None,
        nettypes: Sequence[str] | None = None,
        timescale_map: Sequence[tuple[int, str, int, str] | None] | None = None,
    ):
        self.text = text
        self.filename = filename
        self.diag = diag if diag is not None else DiagnosticBag()
        self.line_map = line_map
        self.nettypes = nettypes
        self.timescale_map = timescale_map
        self.pos = 0
        self.line = 1
        self.column = 1
        self.tokens: list[Token] = []

    # ------------------------------------------------------------------ #
    def location(self) -> SourceLocation:
        if self.line_map and 1 <= self.line <= len(self.line_map):
            file, line = self.line_map[self.line - 1]
            return SourceLocation(file, line, self.column)
        return SourceLocation(self.filename, self.line, self.column)

    def advance(self, count: int = 1) -> None:
        for _ in range(count):
            if self.pos >= len(self.text):
                return
            if self.text[self.pos] == "\n":
                self.line += 1
                self.column = 1
            else:
                self.column += 1
            self.pos += 1

    def peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        return self.text[idx] if idx < len(self.text) else ""

    def emit(self, kind: str, text: str, value: object = None, start: SourceLocation | None = None) -> None:
        nettype = self.nettypes[self.line - 1] if self.nettypes and self.line <= len(self.nettypes) else None
        timescale = self.timescale_map[self.line - 1] if self.timescale_map and self.line <= len(self.timescale_map) else None
        self.tokens.append(Token(kind, text, start or self.location(), value, nettype, timescale))

    # ------------------------------------------------------------------ #
    def tokenize(self) -> list[Token]:
        while self.pos < len(self.text):
            char = self.peek()
            if char.isspace():
                self.advance()
                continue
            if self.text.startswith("//", self.pos):
                while self.pos < len(self.text) and self.peek() != "\n":
                    self.advance()
                continue
            if self.text.startswith("/*", self.pos):
                self.skip_block_comment()
                continue
            if self.text.startswith("(*", self.pos):
                self.skip_attribute()
                continue
            start = self.location()
            if char == '"':
                self.lex_string(start)
                continue
            if char == "\\":
                self.lex_escaped_identifier(start)
                continue
            if char == "'" and self.peek(1).lower() in "01xz?":
                digit = self.peek(1).lower()
                self.advance(2)
                self.emit("number", "'" + digit, Bits.parse("'" + digit), start)
                continue
            if char.isdigit() or (char == "'" and self.peek(1).lower() in "sbodh"):
                self.lex_number(start)
                continue
            match = IDENT_RE.match(self.text, self.pos)
            if match:
                word = match.group(0)
                self.advance(len(word))
                kind = "keyword" if word in KEYWORDS else "ident"
                self.emit(kind, word, start=start)
                continue
            symbol = next((s for s in MULTI_CHAR_SYMBOLS if self.text.startswith(s, self.pos)), None)
            if symbol:
                self.advance(len(symbol))
                self.emit("symbol", symbol, start=start)
                continue
            if char in "()[]{};,:.#=+-*/%<>&|!~?@^'":
                self.advance()
                self.emit("symbol", char, start=start)
                continue
            self.advance()
            self.diag.error(f"unexpected character {char!r}", start)
        self.emit("eof", "<eof>")
        return self.tokens

    def skip_block_comment(self) -> None:
        self.advance(2)
        while self.pos < len(self.text):
            if self.text.startswith("*/", self.pos):
                self.advance(2)
                return
            self.advance()

    def skip_attribute(self) -> None:
        self.advance(2)
        while self.pos < len(self.text):
            if self.text.startswith("*)", self.pos):
                self.advance(2)
                return
            self.advance()

    def lex_string(self, start: SourceLocation) -> None:
        self.advance()  # opening quote
        chars: list[str] = []
        while self.pos < len(self.text):
            char = self.peek()
            if char == '"':
                self.advance()
                self.emit("string", "".join(chars), "".join(chars), start)
                return
            if char == "\\" and self.peek(1):
                escapes = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "0": "\0"}
                nxt = self.peek(1)
                chars.append(escapes.get(nxt, nxt))
                self.advance(2)
                continue
            chars.append(char)
            self.advance()
        self.diag.error("unterminated string literal", start)
        self.emit("string", "".join(chars), "".join(chars), start)

    def lex_escaped_identifier(self, start: SourceLocation) -> None:
        self.advance()
        chars: list[str] = []
        while self.pos < len(self.text) and not self.peek().isspace():
            chars.append(self.peek())
            self.advance()
        name = "".join(chars)
        self.emit("ident", "\\" + name, name, start)

    def lex_number(self, start: SourceLocation) -> None:
        begin = self.pos
        based = False
        if self.peek() == "'":
            self.advance()
            if self.peek().lower() == "s":
                self.advance()
            if self.peek().lower() not in "bodh":
                self.diag.error("malformed based literal", start)
                return
            based = True
        else:
            while self.peek().isdigit() or self.peek() == "_":
                self.advance()
            if self.peek() == "'":
                self.advance()
                if self.peek().lower() == "s":
                    self.advance()
                if self.peek().lower() not in "bodh":
                    self.diag.error("malformed based literal", start)
                    return
                based = True
            elif self.peek() == ".":
                self.advance()
                while self.peek().isdigit() or self.peek() == "_":
                    self.advance()
                if self.peek().lower() == "e":
                    self.advance()
                    if self.peek() in "+-":
                        self.advance()
                    while self.peek().isdigit():
                        self.advance()
                text = self.text[begin : self.pos].replace("_", "")
                self.emit("number", text, float(text), start)
                return
        if based:
            # Consume the base letter explicitly. It is not always a hex
            # digit (`h` and `o` would otherwise be left behind).
            self.advance()
        digits = "0123456789abcdefABCDEFxXzZ?_" if based else "0123456789_"
        while self.peek() and self.peek() in digits:
            self.advance()
        text = self.text[begin : self.pos]
        try:
            value: Bits | float = Bits.parse(text)
        except ValueError as exc:
            self.diag.error(str(exc), start)
            value = Bits("x")
        self.emit("number", text, value, start)
