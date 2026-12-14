"""Narrow native DPI-C ABI: input int arguments and int/void returns only."""

from __future__ import annotations

import ctypes
from pathlib import Path

from .logic import Bits, SignedBits


class DPIHost:
    def __init__(self, paths: list[str]):
        self.libraries: list[ctypes.CDLL] = []
        self.signatures: dict[tuple[int, str], tuple[int, str]] = {}
        for filename in paths:
            path = Path(filename)
            if not path.is_file():
                raise ValueError(f"DPI-C library not found: {filename}")
            try:
                self.libraries.append(ctypes.CDLL(str(path.resolve())))
            except OSError as exc:
                raise ValueError(f"cannot load DPI-C library {filename!r}: {exc}") from exc

    def call(self, declaration, args: list[Bits]) -> Bits:
        if len(args) != len(declaration.args):
            raise ValueError(f"DPI-C {declaration.name}: expected {len(declaration.args)} arguments, got {len(args)}")
        values = []
        for value in args:
            number = value.to_int(signed=True)
            if number is None:
                raise ValueError(f"DPI-C {declaration.name}: x/z input int is unsupported")
            values.append(ctypes.c_int32(number))
        for library in self.libraries:
            try:
                function = getattr(library, declaration.c_name)
            except AttributeError:
                continue
            signature = (len(values), declaration.return_kind)
            key = (id(library), declaration.c_name)
            if key in self.signatures and self.signatures[key] != signature:
                raise ValueError(f"DPI-C symbol {declaration.c_name!r} has conflicting declarations")
            self.signatures[key] = signature
            function.argtypes = [ctypes.c_int32] * len(values)
            function.restype = ctypes.c_int32 if declaration.return_kind != "void" else None
            result = function(*values)
            return SignedBits.from_int(result, 32) if result is not None else Bits("0")
        raise ValueError(f"DPI-C symbol {declaration.c_name!r} not found in loaded libraries")
