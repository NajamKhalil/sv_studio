"""Strict UPF-inspired power-domain collapse subset (not IEEE 1801 conformant).

Supported commands (one per line, # comments):
  create_power_domain <name> -elements {<instance_or_signal_path> ...}
  set_domain_supply_net <name> -primary_power_net <signal_path> [-primary_ground_net <signal_path>]

Semantics (bounded):
  - Elements resolve to existing instance subtrees or signal paths at elaboration.
    Supply control nets of the domain itself are never corrupted.
  - Primary power == 0, or primary ground == 1, collapses the domain: all
    controlled signals are forced to X.
  - Primary power == 1 and (unspecified or known 0) ground powers the domain:
    X forces installed by this monitor are released and normal driver
    resolution resumes. Other explicit forces are left untouched.
  - Unknown supplies keep the previous power state. Overlapping domains keep
    the first collapse until every owning domain powers up.

No UPF library/scope binding, supply networks, isolation, retention, level
shifters, power-state tables, corruption semantics, or Tcl evaluation.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

from .logic import Bits


@dataclass
class PowerDomain:
    name: str
    elements: list[str] = field(default_factory=list)
    power: str | None = None
    ground: str | None = None
    location: str = ""
    powered: bool | None = None
    signals: list = field(default_factory=list)


def _resolve_instance(design, path: str):
    path = path.replace("/", ".").strip().rstrip(".")
    if path in ("", design.top.path):
        return design.top
    cur = design.top
    parts = path.split(".")
    if parts and parts[0] == design.top.name:
        parts = parts[1:]
    for part in parts:
        if not part or part not in cur.children:
            return None
        cur = cur.children[part]
    return cur


def _resolve_signal(design, path: str):
    path = path.replace("/", ".").strip()
    if "." not in path:
        path = f"{design.top.path}.{path}"
    return design.signal_by_path(path)


def read_power_intent(paths, design) -> list[PowerDomain]:
    """Parse and bind a strict low-power intent file to an elaborated design."""
    domains: dict[str, PowerDomain] = {}
    order: list[PowerDomain] = []
    for filename in paths:
        try:
            lines = Path(filename).read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise ValueError(f"UPF: cannot read {filename}: {exc}") from exc
        for number, raw in enumerate(lines, 1):
            text = raw.strip()
            if not text or text.startswith("#"):
                continue
            location = f"{filename}:{number}"

            def fail(message: str):
                raise ValueError(f"{location}: UPF: {message}")

            match = re.fullmatch(r"create_power_domain\s+(\w+)(?:\s+-elements\s+\{([^{}]*)\})?\s*", text)
            if match:
                name, elements_text = match.groups()
                if name in domains:
                    fail(f"duplicate power domain {name}")
                elements = [item.replace("/", ".") for item in (elements_text or "").split()]
                if "{" in text and not elements:
                    fail("-elements requires at least one design element")
                dom = PowerDomain(name=name, elements=elements, location=location)
                domains[name] = dom
                order.append(dom)
                continue
            match = re.fullmatch(r"set_domain_supply_net\s+(\w+)\s+(.+)", text)
            if match:
                name, rest = match.groups()
                dom = domains.get(name)
                if dom is None:
                    fail(f"unknown power domain {name}")
                try:
                    tokens = shlex.split(rest)
                except ValueError as exc:
                    fail(str(exc))
                if len(tokens) % 2:
                    fail("supply options require values")
                for i in range(0, len(tokens), 2):
                    key, value = tokens[i:i + 2]
                    if key == "-primary_power_net":
                        if dom.power is not None:
                            fail(f"duplicate {key} for domain {name}")
                        dom.power = value.replace("/", ".")
                    elif key == "-primary_ground_net":
                        if dom.ground is not None:
                            fail(f"duplicate {key} for domain {name}")
                        dom.ground = value.replace("/", ".")
                    else:
                        fail(f"unsupported option {key}")
                continue
            fail("unsupported UPF syntax; supported: create_power_domain NAME [-elements {path ...}] | "
                 "set_domain_supply_net NAME -primary_power_net SIGNAL [-primary_ground_net SIGNAL]")
    for dom in order:
        if not dom.elements:
            dom.elements = [design.top.path]
        if dom.power is None:
            raise ValueError(f"{dom.location}: UPF: domain {dom.name} requires -primary_power_net")
        power = _resolve_signal(design, dom.power)
        if power is None or power.width != 1:
            raise ValueError(f"{dom.location}: UPF: primary power net must be an existing scalar signal: {dom.power}")
        dom.power = power.path
        if dom.ground is not None:
            ground = _resolve_signal(design, dom.ground)
            if ground is None or ground.width != 1:
                raise ValueError(f"{dom.location}: UPF: primary ground net must be an existing scalar signal: {dom.ground}")
            dom.ground = ground.path
        controlled: list = []
        seen: set[str] = set()
        for elem in dom.elements:
            instance = _resolve_instance(design, elem)
            if instance is not None:
                candidates = [sig for sig in design.all_signals
                              if sig.path == instance.path or sig.path.startswith(instance.path + ".")]
            else:
                signal = _resolve_signal(design, elem)
                if signal is None:
                    raise ValueError(f"{dom.location}: UPF: unknown design element {elem}")
                candidates = [signal]
            for sig in candidates:
                if sig.path not in seen:
                    seen.add(sig.path)
                    controlled.append(sig)
        controls = {dom.power, dom.ground}
        dom.signals = [sig for sig in controlled if sig.path not in controls]
    return order


class PowerMonitor:
    def __init__(self, domains):
        self.domains = list(domains)
        self.watched = {d.power for d in domains} | {d.ground for d in domains if d.ground}
        self._power_forced: dict[str, str] = {}
        self.reported = False

    def observe(self, signal, kernel):
        if signal.path not in self.watched:
            return
        for domain in self.domains:
            if signal.path == domain.power or signal.path == domain.ground:
                self._apply(domain, kernel)

    def initialize(self, kernel):
        for domain in self.domains:
            self._apply(domain, kernel, initial=True)

    def _apply(self, domain, kernel, initial: bool = False):
        power = kernel.design.signal_by_path(domain.power)
        ground = kernel.design.signal_by_path(domain.ground) if domain.ground else None
        p = power.value.text if power else "x"
        g = ground.value.text if ground else "0"
        if p == "1" and g == "0":
            powered = True
        elif p == "0" or g == "1":
            powered = False
        else:
            return
        if powered == domain.powered and not initial:
            return
        domain.powered = powered
        for sig in domain.signals:
            if powered:
                if self._power_forced.get(sig.path) == domain.name:
                    del self._power_forced[sig.path]
                    sig.release_value()
            else:
                # Do not override a user force or another domain's collapse.
                if sig.path not in self._power_forced and sig.forced is None:
                    sig.force_value(Bits("x" * sig.width))
                    self._power_forced[sig.path] = domain.name

    def report(self, stream):
        if self.reported:
            return
        self.reported = True
        for domain in self.domains:
            state = "ON" if domain.powered else "OFF" if domain.powered is False else "UNKNOWN"
            stream.write(f"UPF domain {domain.name}: {state}, {len(domain.signals)} controlled signal(s)\n")
