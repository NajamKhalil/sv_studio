"""Four-state (0, 1, x, z) logic values and operators.

Values are stored most-significant-bit first, which makes printing and
 Verilog-style bit numbering straightforward: ``bits.bit(i)`` reads bit i,
 with bit 0 being the least significant bit.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

LEGAL_BITS = frozenset("01xz")


@dataclass(frozen=True)
class Bits:
    """An immutable four-state vector."""

    text: str

    def __post_init__(self) -> None:
        if not self.text:
            raise ValueError("a Bits value must have at least one bit")
        bad = set(self.text) - LEGAL_BITS
        if bad:
            raise ValueError(f"invalid logic characters: {sorted(bad)}")

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    @staticmethod
    def from_int(value: int, width: int = 32, signed: bool = False) -> "Bits":
        if width < 1:
            raise ValueError("width must be positive")
        value &= (1 << width) - 1
        return Bits(format(value, f"0{width}b"))

    @staticmethod
    def scalar(char: str) -> "Bits":
        return Bits(char)

    @staticmethod
    def parse(text: str) -> "Bits":
        """Parse a Verilog number literal such as ``8'hFF`` or ``4'b10xz``."""
        cleaned = text.replace("_", "")
        low = cleaned.lower()
        if low in ("x", "z", "?"):
            return Bits("x" if low != "z" else "z")

        width: int | None = None
        base = "d"
        digits = cleaned
        quote = cleaned.find("'")
        if quote >= 0:
            size_part = cleaned[:quote]
            if size_part:
                width = int(size_part)
            rest = cleaned[quote + 1 :]
            if not rest:
                raise ValueError(f"malformed number literal: {text}")
            if rest[0].lower() == "s":
                rest = rest[1:]
                if not rest:
                    raise ValueError(f"malformed number literal: {text}")
            if quote == 0 and rest[0].lower() in "01xz?":
                digit = "x" if rest[0].lower() == "?" else rest[0].lower()
                return FillBits(digit)
            base = rest[0].lower()
            digits = rest[1:]
            if base not in "bodh":
                raise ValueError(f"unsupported number base in {text!r}")
        elif digits.lower().startswith("'b"):
            # unsized literals may be written as 'b101
            base, digits = "b", digits[2:]
        elif digits.lower().startswith("'d"):
            base, digits = "d", digits[2:]
        elif digits.lower().startswith("'h"):
            base, digits = "h", digits[2:]
        elif digits.lower().startswith("'o"):
            base, digits = "o", digits[2:]

        if base == "b":
            body = "".join({"0": "0", "1": "1", "x": "x", "z": "z", "?": "x"}.get(c.lower(), "x") for c in digits)
        elif base == "d":
            body = format(int(digits), "b")
        else:
            size = 3 if base == "o" else 4
            parts: list[str] = []
            for c in digits:
                if c.lower() in "xz?":
                    parts.append("x" * size)
                else:
                    parts.append(format(int(c, 8 if base == "o" else 16), f"0{size}b"))
            body = "".join(parts)

        if width is not None:
            if len(body) > width:
                body = body[-width:]
            elif len(body) < width:
                fill = "x" if "x" in body or "z" in body else "0"
                body = fill * (width - len(body)) + body
        # Unsized decimal values are 32 bits wide; unsized based literals
        # keep their written width (SystemVerilog's `'0`/`'1` are sized by
        # context and are handled as single bits here).
        if width is None and base == "d":
            body = body[-32:].rjust(32, "0")
        return Bits(body or "0")

    # ------------------------------------------------------------------ #
    # Properties / conversions
    # ------------------------------------------------------------------ #
    @property
    def width(self) -> int:
        return len(self.text)

    @property
    def is_fully_known(self) -> bool:
        return all(c in "01" for c in self.text)

    @property
    def has_x(self) -> bool:
        return "x" in self.text

    @property
    def has_z(self) -> bool:
        return "z" in self.text

    def bit(self, index: int) -> str:
        if index < 0 or index >= self.width:
            raise IndexError(f"bit index {index} out of range for {self.width}-bit value")
        return self.text[-1 - index]

    def to_uint(self) -> int | None:
        if not self.is_fully_known:
            return None
        return int(self.text, 2)

    def to_int(self, signed: bool = False) -> int | None:
        value = self.to_uint()
        if value is None:
            return None
        if signed and self.text[0] == "1":
            value -= 1 << self.width
        return value

    def resize(self, width: int, signed: bool = False) -> "Bits":
        if width < 1:
            raise ValueError("width must be positive")
        if width <= self.width:
            return Bits(self.text[-width:])
        fill = self.text[0] if signed else "0"
        return Bits(fill * (width - self.width) + self.text)

    def as_signed(self) -> "Bits":
        return SignedBits(self.text)

    def __len__(self) -> int:
        return self.width

    def __str__(self) -> str:
        return self.text

    def __repr__(self) -> str:
        return f"Bits('{self.text}')"

    def __bool__(self) -> bool:
        value = self.to_uint()
        return False if value is None else value != 0


class FillBits(Bits):
    """Unbased unsized literal extended to its assignment context."""

    __slots__ = ()

    def resize(self, width: int, signed: bool = False) -> Bits:
        return Bits(self.text * width)


class SignedBits(Bits):
    """Marker subclass used to carry signedness through expressions."""

    __slots__ = ()


# ---------------------------------------------------------------------- #
# Bitwise and reduction operators
# ---------------------------------------------------------------------- #
_TRUTH: dict[str, dict[str, str]] = {
    "&": {
        "0": {"0": "0", "1": "0", "x": "0", "z": "0"},
        "1": {"0": "0", "1": "1", "x": "x", "z": "x"},
        "x": {"0": "0", "1": "x", "x": "x", "z": "x"},
        "z": {"0": "0", "1": "x", "x": "x", "z": "x"},
    },
    "|": {
        "0": {"0": "0", "1": "1", "x": "x", "z": "x"},
        "1": {"0": "1", "1": "1", "x": "1", "z": "1"},
        "x": {"0": "x", "1": "1", "x": "x", "z": "x"},
        "z": {"0": "x", "1": "1", "x": "x", "z": "x"},
    },
    "^": {
        "0": {"0": "0", "1": "1", "x": "x", "z": "x"},
        "1": {"0": "1", "1": "0", "x": "x", "z": "x"},
        "x": {"0": "x", "1": "x", "x": "x", "z": "x"},
        "z": {"0": "x", "1": "x", "x": "x", "z": "x"},
    },
}
_NOT = {"0": "1", "1": "0", "x": "x", "z": "x"}


def bitwise(op: str, left: Bits, right: Bits) -> Bits:
    width = max(left.width, right.width)
    a, b = left.resize(width), right.resize(width)
    table = _TRUTH[op]
    return Bits("".join(table[x][y] for x, y in zip(a.text, b.text)))


def bitnot(value: Bits) -> Bits:
    return Bits("".join(_NOT[c] for c in value.text))


def reduce(op: str, value: Bits) -> Bits:
    result = value.text[0]
    for char in value.text[1:]:
        result = _TRUTH[op][result][char]
    return Bits(result)


def logical_not(value: Bits) -> Bits:
    truth = value.to_uint()
    return Bits("x") if truth is None else Bits("1" if truth == 0 else "0")


def logical_op(op: str, left: Bits, right: Bits) -> Bits:
    a, b = left.to_uint(), right.to_uint()
    if a is None or b is None:
        # Verilog's short-circuit behaviour is handled by the evaluator;
        # here we only need the conservative result.
        return Bits("x")
    result = (a != 0) and (b != 0) if op == "&&" else (a != 0) or (b != 0)
    return Bits("1" if result else "0")


# ---------------------------------------------------------------------- #
# Arithmetic operators
# ---------------------------------------------------------------------- #
def _align(values: Sequence[Bits], signed: bool = False) -> tuple[int, list[int]]:
    width = max(v.width for v in values)
    nums = [v.to_int(signed=signed) for v in values]
    return width, nums  # type: ignore[return-value]


def arithmetic(op: str, left: Bits, right: Bits, signed: bool = False) -> Bits:
    width, (a, b) = _align((left, right), signed)
    if a is None or b is None:
        return Bits("x" * width)
    if op == "+":
        result = a + b
    elif op == "-":
        result = a - b
    elif op == "*":
        result = a * b
    elif op == "/":
        if b == 0:
            return Bits("x" * width)
        result = abs(a) // abs(b) * (1 if (a >= 0) == (b >= 0) else -1)
    elif op == "%":
        if b == 0:
            return Bits("x" * width)
        result = abs(a) % abs(b) * (1 if a >= 0 else -1)
    elif op == "**":
        if b < 0 or (b > 1024):
            return Bits("x" * width)
        result = a**b
    else:
        raise ValueError(f"unknown arithmetic operator {op!r}")
    return Bits.from_int(result, width)


def unary_arithmetic(op: str, value: Bits, signed: bool = False) -> Bits:
    number = value.to_int(signed=signed)
    if number is None:
        return Bits("x" * value.width)
    if op == "+":
        result = number
    elif op == "-":
        result = -number
    else:
        raise ValueError(f"unknown unary operator {op!r}")
    return Bits.from_int(result, value.width)


def shift(op: str, value: Bits, amount: Bits, signed: bool = False) -> Bits:
    """Dispatch a shift operator to the left/right implementations."""
    if op in ("<<", "<<<"):
        return shift_left(value, amount)
    if op in (">>", ">>>"):
        return shift_right(value, amount, arithmetic=(op == ">>>"), signed=signed)
    raise ValueError(f"unknown shift operator {op!r}")


def _shift_left(value: Bits, count: int) -> Bits:
    if not value.is_fully_known:
        return Bits("x" * value.width)
    return Bits.from_int(int(value.text, 2) << count, value.width)


def shift_left(value: Bits, amount: Bits) -> Bits:
    count = amount.to_uint()
    return Bits("x" * value.width) if count is None else _shift_left(value, count)


def shift_right(value: Bits, amount: Bits, arithmetic: bool = False, signed: bool = False) -> Bits:
    count = amount.to_uint()
    if count is None or not value.is_fully_known:
        return Bits("x" * value.width)
    if arithmetic and signed and value.text[0] == "1":
        return Bits(("1" * count + value.text)[: value.width])
    return Bits(("0" * count + value.text)[: value.width])


def compare(op: str, left: Bits, right: Bits, signed: bool = False) -> Bits:
    width = max(left.width, right.width)
    a, b = left.to_int(signed), right.to_int(signed)
    if a is None or b is None:
        if op in ("===", "!=="):
            same = left.text.rjust(width, "0") == right.text.rjust(width, "0")
            return Bits("1" if (same if op == "===" else not same) else "0")
        return Bits("x")
    results = {
        "==": a == b, "!=": a != b, "<": a < b, "<=": a <= b,
        ">": a > b, ">=": a >= b,
    }
    return Bits("1" if results[op] else "0")


def case_compare(op: str, left: Bits, right: Bits) -> Bits:
    """Case equality used by case statements and ``===``/``!==``."""
    width = max(left.width, right.width)
    a, b = left.resize(width), right.resize(width)
    if op in ("===", "!=="):
        same = a.text == b.text
        return Bits("1" if (same if op == "===" else not same) else "0")

    mode = op if op in ("casex", "casez") else "case"
    result = "1"
    for x, y in zip(a.text, b.text):
        if x == y:
            continue
        if mode == "casex" and x in "xz" or mode == "casex" and y in "xz":
            continue
        if mode == "casez" and x == "z" or mode == "casez" and y == "z":
            continue
        return Bits("x")
    return Bits(result)


def concat(values: Iterable[Bits]) -> Bits:
    parts = list(values)
    return Bits("".join(v.text for v in parts))


def replicate(count: Bits, value: Bits) -> Bits:
    number = count.to_uint()
    if number is None:
        raise ValueError("replication count must be known")
    return Bits(value.text * number)


def select(base: Bits, index: Bits, width: int = 1, ascending: bool = False) -> Bits:
    start = index.to_uint()
    if start is None:
        return Bits("x" * width)
    if ascending:
        chunk = base.text[-1 - start : -1 - start - width]
        if len(chunk) < width:
            chunk = "x" * (width - len(chunk)) + chunk
        return Bits(chunk)
    bits: list[str] = []
    for i in range(start, start - width, -1):
        bits.append(base.bit(i) if 0 <= i < base.width else "x")
    return Bits("".join(bits))


def resolve(values: Sequence[Bits]) -> Bits:
    """Resolve multiple drivers of a net, following Verilog's table."""
    if not values:
        return Bits("z")
    width = max(v.width for v in values)
    out: list[str] = []
    for i in range(width):
        chars = {v.bit(width - 1 - i) for v in values if v.width > i}
        chars.discard("z")
        if not chars:
            out.append("z")
        elif len(chars) == 1:
            out.append(next(iter(chars)))
        else:
            out.append("x")
    return Bits("".join(out))


ZERO = Bits("0")
ONE = Bits("1")
X = Bits("x")
Z = Bits("z")
TRUE = ONE
FALSE = ZERO
