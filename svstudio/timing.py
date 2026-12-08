"""Supported subset of specify-block setup and hold timing monitors."""

from __future__ import annotations

from .context import Scope
from .expressions import Evaluator


def install_timing_checks(kernel) -> None:
    for instance in kernel.design.instances:
        for check in instance.timing_checks:
            data = instance.signals[check.data]
            reference = instance.signals[check.reference]
            limit = kernel.delay_to_fs(Evaluator(Scope(instance=instance)).integer(check.limit))
            state: dict[str, int | None] = {"reference": None}

            def violation(kind=check.kind, path=instance.path, item=check):
                message = f"${kind} timing violation in {path} at {kernel.now // kernel.time_unit_fs}"
                kernel.diag.warning(message, item.loc)
                kernel.stdout.write(f"warning: {message}\n")

            def on_reference(item=check, data_signal=data, ref_signal=reference,
                             window=limit, state_=state, report=violation):
                old = ref_signal.previous_value.text[-1]
                new = ref_signal.value.text[-1]
                if item.edge == "posedge":
                    changed = (old == "0" and new in "1xz") or (old in "xz" and new == "1")
                else:
                    changed = (old == "1" and new in "0xz") or (old in "xz" and new == "0")
                if not changed:
                    return
                if item.kind == "setup" and data_signal.last_change_fs is not None:
                    if kernel.now - data_signal.last_change_fs < window:
                        report()
                if item.kind == "hold":
                    state_["reference"] = kernel.now

            reference.add_listener(on_reference)
            if check.kind == "hold":
                def on_data(window=limit, state_=state, report=violation):
                    last_reference = state_["reference"]
                    if last_reference is not None and kernel.now - last_reference < window:
                        report()

                data.add_listener(on_data)
