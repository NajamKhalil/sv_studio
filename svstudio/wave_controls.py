"""Waveform measurements, transition search and integral display formatting."""

from __future__ import annotations

from .logic import Bits

RADICES = frozenset(("binary", "hex", "octal", "unsigned", "signed"))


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
