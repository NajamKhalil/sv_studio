"""Bounded VCS environment-variable compatibility.

Only a small, documented set of variables is interpreted. Reporting a
variable in ``svstudio doctor`` does not imply Synopsys vendor tool or library
integration.
"""

from __future__ import annotations

import os
from typing import Mapping


class EnvironmentConfigError(ValueError):
    """Raised for an unsupported value of an interpreted environment variable."""


ENVIRONMENT_VARIABLES = (
    ("VCS_HOME", "reported only; Synopsys vendor libraries are not loaded"),
    ("VC_HOME", "reported only; Synopsys vendor libraries are not loaded"),
    ("VCS_LOG", "default compile/simulation log file when -l is omitted"),
    ("VCS_CC", "default C compiler for --native when --cc is omitted"),
    ("SNPS_SIM_DEFAULT_GUI", "set to dve to enable the native debugger by default; none disables"),
)


def _clean(value: str | None) -> str:
    return (value or "").strip()


def apply_environment(cfg, env: Mapping[str, str] | None = None):
    """Apply supported environment defaults to a parsed :class:`CliConfig`.

    Explicit command-line values always win. ``VCS_HOME``/``VC_HOME`` are
    accepted and reported but never used to load proprietary vendor content.
    """
    values = os.environ if env is None else env
    log = _clean(values.get("VCS_LOG"))
    if log and not cfg.log:
        cfg.log = log
    if getattr(cfg, "native", False) and not cfg.cc:
        compiler = _clean(values.get("VCS_CC"))
        if compiler:
            cfg.cc = compiler
    gui = _clean(values.get("SNPS_SIM_DEFAULT_GUI"))
    if gui:
        lowered = gui.lower()
        if lowered in ("none", "0", "false", "off"):
            pass
        elif lowered == "dve":
            cfg.gui = True
        else:
            raise EnvironmentConfigError(
                f"SNPS_SIM_DEFAULT_GUI={gui!r} is not supported; "
                "only the native dve debugger is implemented (use dve or none)")
    return cfg


def describe_environment(env: Mapping[str, str] | None = None) -> list[tuple[str, str, str]]:
    values = os.environ if env is None else env
    rows = []
    for name, meaning in ENVIRONMENT_VARIABLES:
        value = _clean(values.get(name))
        rows.append((name, value if value else "(unset)", meaning))
    return rows


def format_environment(env: Mapping[str, str] | None = None) -> str:
    lines = ["Environment compatibility (bounded; proprietary vendor tools/libraries are not loaded):"]
    for name, value, meaning in describe_environment(env):
        lines.append(f"  {name} = {value} — {meaning}")
    return "\n".join(lines) + "\n"
