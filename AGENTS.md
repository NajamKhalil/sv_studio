# Project direction

Read `DEVELOPMENT_STATUS.md` first when starting or resuming work. The user
explicitly requested a persistent development handoff because sessions/credits
may expire and they will ask to continue later. Update it after milestones,
test results, blockers and before ending a work session. Record exact next steps
and pending checks; distinguish completed implementation from planned features.

After each feature milestone, update `docs/audit/feature_matrix.json` and this
handoff, then run `python scripts/update_status.py` to regenerate root
`STATUS.html` and synchronize the packaged inventory. Use `--watch` during
development for immediate regeneration on saved metadata changes. CI checks
freshness with `--check`. See `docs/PROJECT_LAYOUT.md` for folder organization.

The user's explicit target is an exact replica of Synopsys VCS, including the
UI and all features. Treat comprehensive behavioral, command-line, workflow,
and visual parity as the long-term goal, with a proper native desktop DVE.
The user explicitly rejects HTML/browser viewers, web wrappers, and workaround
implementations as substitutes for DVE or actual VCS features. Do not reduce
the goal to a learning simulator or a waveform-only demo.

The requested UI is DVE. The specific reference release is not yet selected;
research public VCS/DVE guides without blocking on that choice, and record
release differences before making version-specific parity claims.
Track implemented, partial, and missing capabilities honestly; accepted command
flags and placeholder controls are not implemented features.
Use IEEE language standards and VCS command/user guides as implementation
references. See `docs/VCS_PARITY.md` for the research baseline and requirements.

## Current architecture

- Dependency-free Python 3.10+ package.
- `compiler.py`: preprocessing, lexing, parsing, and elaboration.
- `logic.py`, `signals.py`, `expressions.py`, `statements.py`, `kernel.py`:
  four-state values and event-driven simulation.
- `assertions.py`, `system_tasks.py`, `vcd.py`: assertions, system tasks, dumps.
- `cli.py`: `svstudio`, `vcs`, `simv`, and `dve` entry points.
- `desktop.py`: native Tk debugger with resumable simulation, hierarchy,
  objects, source listing, live waveforms, run/pause/time-step/restart and a
  small command console; also a native VCD post-processing window.
- `waveform.py`: VCD reader preserving scopes, aliases and time ticks.
- `gui.py`: legacy HTML exporter, no longer used by CLI GUI entry points.
- Snapshots store source paths/options and re-elaborate at runtime.
- VPD/FSDB-style command options do not establish native format support.

The README describes the current early-alpha subset. Major parity work remains
in language coverage, classes/UVM, constrained randomization, advanced SVA,
coverage, timing/backannotation, native compilation/performance, and integrated
interactive debugging/UI.

## Development

The user requires an installable product, not a checkout-dependent workflow.
Keep the standalone Windows installer, PATH commands, Start Menu entry,
bundled examples and uninstall working. Normal usage must not require changing
to the repository or an editable Python install. See `docs/INSTALL.md`.
`scripts/build_windows.ps1` builds the distributions; the standalone smoke
test copies the application outside the checkout and removes Python from PATH.

Follow `CONTRIBUTING.md` and surrounding code conventions. Keep simulation
semantics in runtime modules and diagnostics source-located.

Run the existing suite with `python -m unittest discover -s tests -v`.
The documented Windows interpreter is
`C:\Users\najam\AppData\Local\Programs\Python\Python312\python.exe`.
