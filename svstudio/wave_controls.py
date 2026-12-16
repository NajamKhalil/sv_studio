"""Waveform measurements, transition search and integral display formatting."""

from __future__ import annotations

from dataclasses import dataclass

from .logic import Bits

RADICES = frozenset(("binary", "hex", "octal", "unsigned", "signed"))


@dataclass(frozen=True)
class BitRange:
    """Bus slice of a concrete signal using Verilog bit indices."""

    msb: int
    lsb: int

    def width(self) -> int:
        return abs(self.msb - self.lsb) + 1

    def label(self) -> str:
        return f"[{self.msb}]" if self.msb == self.lsb else f"[{self.msb}:{self.lsb}]"

    def slice_bits(self, bits: Bits) -> Bits:
        if min(self.msb, self.lsb) < 0 or max(self.msb, self.lsb) >= bits.width:
            raise ValueError(
                f"bit range {self.label()} is outside width {bits.width}")
        indices = range(self.msb, self.lsb - 1, -1) if self.msb >= self.lsb else range(self.msb, self.lsb + 1)
        return Bits("".join(bits.bit(index) for index in indices))


def format_value(value: str, radix: str = "binary") -> str:
    """Format a recorded four-state bit vector without interpreting X/Z as zero."""
    if radix not in RADICES:
        raise ValueError(f"unsupported radix: {radix}")
    bits = Bits(value.lower())
    if radix == "binary":
        return bits.text
    if radix in ("signed", "unsigned"):
        integer = bits.to_int(signed=radix == "signed")
        if integer is None:
            return "X" if bits.has_x else "Z"
        return str(integer)
    size, prefix = (4, "0x") if radix == "hex" else (3, "0o")
    padded = bits.text.rjust((-bits.width % size) + bits.width, "0")
    digits = []
    for index in range(0, len(padded), size):
        group = padded[index:index + size]
        if "x" in group:
            digits.append("x")
        elif "z" in group:
            digits.append("z")
        else:
            digits.append(format(int(group, 2), "x" if size == 4 else "o"))
    return prefix + "".join(digits)


def find_transition(changes, after: int, kind: str, value: str | None = None) -> int | None:
    """Find the next matching recorded transition strictly after a time tick."""
    if kind not in ("edge", "rise", "fall", "value"):
        raise ValueError(f"unsupported search type: {kind}")
    if kind == "value" and value is None:
        raise ValueError("value search requires a bit-pattern")
    if value is not None:
        value = value.lower()
        Bits(value)
    for index, (time, current) in enumerate(changes):
        if time <= after:
            continue
        previous = changes[index - 1][1] if index else None
        if kind == "value" and current.lower() == value:
            return time
        if previous is None:
            continue
        if kind == "edge" and previous != current:
            return time
        if kind in ("rise", "fall") and len(current) == len(previous) == 1:
            if previous + current == ("01" if kind == "rise" else "10"):
                return time
    return None


class _WaveExpr:
    def refs(self) -> set[str]:
        raise NotImplementedError

    def eval(self, values: dict[str, Bits]) -> Bits:
        raise NotImplementedError


@dataclass(frozen=True)
class _Ref(_WaveExpr):
    path: str

    def refs(self) -> set[str]:
        return {self.path}

    def eval(self, values: dict[str, Bits]) -> Bits:
        if self.path not in values:
            raise ValueError(f"unknown waveform signal: {self.path}")
        return values[self.path]


@dataclass(frozen=True)
class _Lit(_WaveExpr):
    value: Bits

    def refs(self) -> set[str]:
        return set()

    def eval(self, values: dict[str, Bits]) -> Bits:
        return self.value


@dataclass(frozen=True)
class _Slice(_WaveExpr):
    base: _WaveExpr
    rng: BitRange

    def refs(self) -> set[str]:
        return self.base.refs()

    def eval(self, values: dict[str, Bits]) -> Bits:
        return self.rng.slice_bits(self.base.eval(values))


@dataclass(frozen=True)
class _Unary(_WaveExpr):
    op: str
    item: _WaveExpr

    def refs(self) -> set[str]:
        return self.item.refs()

    def eval(self, values: dict[str, Bits]) -> Bits:
        value = self.item.eval(values)
        if self.op == "~":
            table = str.maketrans("01xz", "10xx")
            return Bits(value.text.translate(table))
        raise ValueError(f"unsupported unary operator: {self.op}")


@dataclass(frozen=True)
class _Binary(_WaveExpr):
    op: str
    left: _WaveExpr
    right: _WaveExpr

    def refs(self) -> set[str]:
        return self.left.refs() | self.right.refs()

    def eval(self, values: dict[str, Bits]) -> Bits:
        left, right = self.left.eval(values), self.right.eval(values)
        width = max(left.width, right.width)
        left, right = left.resize(width), right.resize(width)
        if self.op in ("==", "!="):
            same = left.text.lower() == right.text.lower()
            result = "1" if (same == (self.op == "==")) else "0"
            return Bits(result)
        if self.op == "&":
            out = []
            for a, b in zip(left.text.lower(), right.text.lower()):
                if a == "0" or b == "0":
                    out.append("0")
                elif a == "1" and b == "1":
                    out.append("1")
                else:
                    out.append("x")
            return Bits("".join(out))
        if self.op in ("|", "^"):
            out = []
            for a, b in zip(left.text.lower(), right.text.lower()):
                known = a in "01" and b in "01"
                if not known:
                    out.append("x")
                elif self.op == "|":
                    out.append("1" if (a == "1" or b == "1") else "0")
                else:
                    out.append("1" if a != b else "0")
            return Bits("".join(out))
        raise ValueError(f"unsupported binary operator: {self.op}")


def _tokenize_wave_expr(text: str) -> list[str]:
    tokens = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if text.startswith("!=", i) or text.startswith("==", i):
            tokens.append(text[i:i + 2])
            i += 2
            continue
        if ch in "~&|^()[]:":
            tokens.append(ch)
            i += 1
            continue
        if ch.isdigit() or ch == "'":
            j = i
            saw_quote = ch == "'"
            while j < len(text):
                c = text[j]
                if c.isspace() or c in "~&|^()[]:":
                    break
                if text.startswith(("==", "!="), j):
                    break
                if c == "'":
                    saw_quote = True
                if not (c.isalnum() or c in "'_?"):
                    if saw_quote:
                        break
                    # could be part of identifier; but digit-started identifier is invalid anyway
                    break
                j += 1
            token = text[i:j]
            if "'" in token or (token.isdigit() and j < len(text) and text[j] == "'"):
                # include sized literal tail consumed above only when quote seen
                pass
            tokens.append(token)
            i = j
            continue
        if ch.isalpha() or ch in "_.$":
            j = i + 1
            while j < len(text) and (text[j].isalnum() or text[j] in "_.$"):
                j += 1
            tokens.append(text[i:j])
            i = j
            continue
        raise ValueError(f"unexpected character {ch!r} in waveform expression")
    return tokens


class _WaveParser:
    def __init__(self, text: str):
        self.tokens = _tokenize_wave_expr(text)
        self.pos = 0
        if not self.tokens:
            raise ValueError("waveform expression is empty")

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self, *values):
        token = self.peek()
        if token in values:
            self.pos += 1
            return token
        return None

    def parse(self):
        node = self._eq()
        if self.pos != len(self.tokens):
            raise ValueError(f"unexpected token {self.tokens[self.pos]!r} in waveform expression")
        return node

    def _eq(self):
        node = self._or()
        while True:
            op = self.take("==", "!=")
            if op is None:
                return node
            node = _Binary(op, node, self._or())

    def _or(self):
        node = self._xor()
        while self.take("|"):
            node = _Binary("|", node, self._xor())
        return node

    def _xor(self):
        node = self._and()
        while self.take("^"):
            node = _Binary("^", node, self._and())
        return node

    def _and(self):
        node = self._unary()
        while self.take("&"):
            node = _Binary("&", node, self._unary())
        return node

    def _unary(self):
        if self.take("~"):
            return _Unary("~", self._unary())
        return self._postfix()

    def _postfix(self):
        node = self._primary()
        while self.take("["):
            msb = self._index()
            if self.take(":"):
                lsb = self._index()
            else:
                lsb = msb
            if not self.take("]"):
                raise ValueError("unterminated bit selection in waveform expression")
            node = _Slice(node, BitRange(msb, lsb))
        return node

    def _index(self):
        token = self.peek()
        if token is None or not token.isdigit():
            raise ValueError("expected bit index in waveform expression")
        self.pos += 1
        return int(token)

    def _primary(self):
        token = self.peek()
        if token is None:
            raise ValueError("unexpected end of waveform expression")
        if self.take("("):
            node = self._eq()
            if not self.take(")"):
                raise ValueError("missing ')' in waveform expression")
            return node
        self.pos += 1
        if token in ("0", "1"):
            return _Lit(Bits(token))
        if "'" in token or token.isdigit():
            try:
                return _Lit(Bits.parse(token))
            except ValueError:
                pass
        if token[0].isalpha() or token[0] in "_.$":
            return _Ref(token)
        raise ValueError(f"unexpected token {token!r} in waveform expression")


def compile_wave_expression(text: str) -> _WaveExpr:
    return _WaveParser(text).parse()


def wave_expression_refs(text: str) -> set[str]:
    return compile_wave_expression(text).refs()


def _parse_bit_range(text: str) -> BitRange:
    text = text.strip()
    if not text.startswith("[") or not text.endswith("]"):
        raise ValueError("bit range must look like [msb:lsb] or [bit]")
    body = text[1:-1]
    if ":" in body:
        msb_text, lsb_text = body.split(":", 1)
        return BitRange(int(msb_text.strip()), int(lsb_text.strip()))
    bit = int(body.strip())
    return BitRange(bit, bit)


class Markers:
    def __init__(self):
        self.points: dict[str, int] = {}

    def set(self, name: str, tick: int, end: int) -> None:
        if name not in ("A", "B") or tick < 0 or tick > end:
            raise ValueError("marker must be A/B and within recorded time")
        self.points[name] = tick

    def delta(self) -> int:
        if "A" not in self.points or "B" not in self.points:
            raise ValueError("set both A and B markers before measuring")
        return self.points["B"] - self.points["A"]
