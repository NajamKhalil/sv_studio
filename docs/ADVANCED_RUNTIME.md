# Bounded advanced-runtime subsets

This document records what was actually implemented for requested advanced
runtime areas. These are narrow native subsets, not VCS parity or static timing.
The separate `--upf` low-power subset is documented in `docs/LOW_POWER.md`.

## `-xprop[=tmerge|xmerge|vmerge]`

Default behavior remains the ordinary four-state Verilog/SV kernel (`vmerge`).
`vmerge` keeps the historical behavior for an unknown `if` condition: it warns
and takes the false branch.

With `tmerge` or `xmerge`, only a checked procedural subset is accepted when an
`if` condition resolves to `x`/`z`:

- Conditions and branch expressions must be integral and free of calls; a known
  `1` bit makes an SV integral vector true, as required by the language.
- Branches may contain nested `if`s, blocks and undelayed blocking assignments
  to whole module variables. Each branch is first validated. Then both shadow
  states are evaluated without touching real signals, listeners, monitors,
  coverage, files or system tasks.
- `tmerge` merges each target bit bit-by-bit: equal values are retained and any
  disagreement becomes `x`. An omitted `else` retains the entry value.
  `xmerge` assigns `x` to every affected target regardless of branch values.
- Shadow reads observe the current shadow state, so read-after-write behavior is
  included. The one merged result drives each real signal exactly once.
- Unsupported ambiguous branches or targets (case/loops, NBA or delayed
  assignments, calls, member/select/index writes, real/string values, forced
  signals, coverage or debugger instrumentation) fail with a source-located
  `xprop:` error before any signal is mutated. `-xprop` is rejected by the
  native compiled flow with a clear diagnostic.

Reference for terminology and the hazard being addressed:
<https://www.verilogpro.com/x-propagation-with-vcs-xprop/>. No reference VCS run
was available, and the checked subset is not the full VCS Xprop feature set: no
case/edge/UDP/net/array/glitch/race/region modes, no config files and no native
backend support. See `tests/test_xprop.py`.

## `--sdc FILE`

The source kernel accepts repeatable `--sdc FILE` paths at compile, run and
snapshot runtime. The file is parsed strictly; no Tcl is evaluated.

Supported syntax is limited to:

```tcl
create_clock -period <nanoseconds> [-name <clock_name>] [get_ports {<port>}]
create_clock -period <nanoseconds> [-name <clock_name>] [get_nets <path>]
```

The target must resolve to an existing scalar top-level port/signal. Periods
must be positive finite numbers with integral femtosecond precision. At parse
time, unknown syntax, unsupported options, duplicate clocks/names, unknown
targets and unreadable files fail with `FILE:LINE: SDC: ...` diagnostics. The
paths are stored in the snapshot and may be replaced by runtime `--sdc` options;
the native compiled flow rejects SDC checks.

During simulation, only fully known `0 -> 1` transitions are measured. Each
completed period is compared against the constraint; mismatches are reported
with the SDC source location and current simulation time and produce a nonzero
exit code. Unknown transitions reset the measurement and are counted but never
reported as verified periods. At close, each clock is reported as `CHECKED`,
`FAIL` or `UNOBSERVED`; a too-short run does not claim a pass.

This is not static timing analysis or full SDC support: no Tcl expressions,
`create_generated_clock`, `-waveform`, `-add`, clock groups, exceptions,
derived clocks, paths, arcs, checks or glassbox timing are interpreted. See
`tests/test_sdc.py`.
