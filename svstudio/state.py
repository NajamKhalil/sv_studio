"""Deterministic replay checkpoints for the source kernel.

This is not VCS simulation-state save/restore: suspended process state is not
serialized. A checkpoint records observable state at a quiescent time boundary;
restoring deterministically replays the embedded snapshot to that time, verifies
the recorded values and RNG state, then continues execution.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FORMAT = "svstudio-replay-checkpoint-v1"
VERSION = 1


class StateError(ValueError):
    """Invalid checkpoint content or a failed replay verification."""


def _rng_state(state) -> list:
    version, words, gauss_next = state
    return [version, list(words), gauss_next]


def capture_state(kernel, snapshot: dict) -> dict:
    """Capture observable state before finalizers change the design."""
    signals = {}
    for signal in kernel.design.all_signals:
        signals[signal.path] = {
            "value": signal.value.text,
            "forced": signal.forced.text if signal.forced is not None else None,
        }
    return {
        "format": FORMAT,
        "version": VERSION,
        "time_fs": kernel.now,
        "time_unit_fs": kernel.time_unit_fs,
        "rng_state": _rng_state(kernel.rng.getstate()),
        "signals": signals,
        "snapshot": snapshot,
    }


def write_state(path: str | Path, state: dict) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def read_state(path: str | Path) -> dict:
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StateError(f"cannot read checkpoint {path}: {exc}") from exc
    if state.get("format") != FORMAT or state.get("version") != VERSION:
        raise StateError(f"unsupported checkpoint format in {path}")
    if not isinstance(state.get("time_fs"), int) or state["time_fs"] < 0:
        raise StateError("checkpoint time must be a non-negative integer")
    if not isinstance(state.get("rng_state"), list) or len(state["rng_state"]) != 3:
        raise StateError("checkpoint RNG state is malformed")
    if not isinstance(state.get("signals"), dict):
        raise StateError("checkpoint signals are malformed")
    snapshot = state.get("snapshot")
    if not isinstance(snapshot, dict) or snapshot.get("format") != 1:
        raise StateError("checkpoint does not embed a supported design snapshot")
    return state


def _restore_rng(kernel, state: Any) -> None:
    version, words, gauss_next = state
    if not isinstance(words, list) or not all(isinstance(word, int) for word in words):
        raise StateError("checkpoint RNG words are malformed")
    kernel.rng.setstate((int(version), tuple(words), gauss_next))


def verify_state(kernel, state: dict) -> None:
    """Verify replayed state against a checkpoint before continuing."""
    differences: list[str] = []
    if kernel.now != state["time_fs"]:
        differences.append(f"time {kernel.now} fs != {state['time_fs']} fs")
    if _rng_state(kernel.rng.getstate()) != state["rng_state"]:
        differences.append("RNG state differs")
    for path, expected in state["signals"].items():
        signal = kernel.design.signal_by_path(path)
        if signal is None:
            differences.append(f"signal {path} is absent")
            continue
        if signal.value.text != expected.get("value"):
            differences.append(f"{path}: {signal.value.text} != {expected.get('value')}")
        forced = signal.forced.text if signal.forced is not None else None
        if forced != expected.get("forced"):
            differences.append(f"{path}: forced {forced} != {expected.get('forced')}")
        if len(differences) >= 8:
            break
    if differences:
        raise StateError("checkpoint replay mismatch: " + "; ".join(differences))
