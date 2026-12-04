"""VCD database reader for the native waveform window."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class WaveDatabase:
    widths: dict[str, int] = field(default_factory=dict)
    changes: dict[str, list[tuple[int, str]]] = field(default_factory=dict)
    timescale: str = "1 s"
    end: int = 0


def read_vcd(path: str | Path) -> WaveDatabase:
    db = WaveDatabase()
    tokens = iter(Path(path).read_text(encoding="utf-8").split())
    scopes = []
    aliases: dict[str, list[str]] = {}
    time = 0
    for token in tokens:
        if token.startswith("$") and token not in ("$dumpvars", "$dumpall", "$dumpon", "$dumpoff", "$end"):
            body = []
            for part in tokens:
                if part == "$end":
                    break
                body.append(part)
            if token == "$scope":
                scopes.append(body[1])
            elif token == "$upscope":
                scopes.pop()
            elif token == "$timescale":
                db.timescale = " ".join(body)
            elif token == "$var":
                _, width, ident, reference, *extra = body
                name = ".".join(scopes + [reference])
                db.widths[name] = int(width)
                db.changes[name] = []
                aliases.setdefault(ident, []).append(name)
        elif token.startswith("#"):
            time = int(token[1:])
            db.end = max(db.end, time)
        elif token and token[0].lower() in "01xzbr":
            if token[0].lower() in "br":
                value, ident = token[1:].lower(), next(tokens)
            else:
                value, ident = token[0].lower(), token[1:]
            for name in aliases.get(ident, []):
                db.changes[name].append((time, value))
    return db
