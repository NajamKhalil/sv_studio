"""Minimal VCD waveform writer."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .logic import Bits


class VCDWriter:
    def __init__(self, path: str | Path, design, time_unit_fs: int):
        self.path = Path(path)
        self.handle = self.path.open("w", encoding="utf-8")
        self.design = design
        self.ids: dict[str, str] = {}
        self.last: dict[str, Bits] = {}
        self.last_time = -1
        for index, signal in enumerate(design.all_signals):
            identifier = f"n{index}"
            self.ids[signal.path] = identifier
        self.handle.write("$date\n    " + datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "\n$end\n")
        self.handle.write("$version\n    sv_studio open-source SystemVerilog simulator\n$end\n")
        self.handle.write("$timescale\n    1ps\n$end\n")
        self.handle.write("$scope module top $end\n")
        for signal in design.all_signals:
            name = signal.path.replace("\\", "").replace(".", "_")
            var_type = "reg" if signal.is_variable else "wire"
            self.handle.write(f"$var {var_type} {signal.width} {self.ids[signal.path]} {name} $end\n")
        self.handle.write("$upscope $end\n$enddefinitions $end\n")

    def dump_header(self) -> None:
        """Header is emitted by the constructor; kept for API compatibility."""
        return

    def dump_values(self, time_fs: int, signals, force: str | None = None) -> None:
        changed: list[tuple[str, Bits]] = []
        for signal in signals:
            identifier = self.ids.get(signal.path)
            if identifier is None:
                continue
            value = signal.value if force is None else Bits(force[0] * signal.width)
            if self.last.get(identifier) == value:
                continue
            self.last[identifier] = value
            changed.append((identifier, value))
        if not changed:
            return
        time_ps = time_fs // 1000
        if time_ps != self.last_time:
            self.handle.write(f"#{time_ps}\n")
            self.last_time = time_ps
        for identifier, value in changed:
            if value.width == 1:
                self.handle.write(f"{value.text}{identifier}\n")
            else:
                self.handle.write(f"b{value.text} {identifier}\n")
        self.handle.flush()

    def close(self) -> None:
        self.handle.close()
