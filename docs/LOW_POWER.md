# Low-power intent subset (`--upf`, not IEEE 1801)

## Scope

The source-kernel CLI accepts repeatable `--upf FILE` paths. This is a bounded,
strictly parsed **UPF-inspired** power-domain corruption subset, not IEEE 1801
or VCS native low-power simulation. No Tcl is evaluated.

Supported file syntax (one command per line; `#` starts a comment):

```tcl
create_power_domain <name> [-elements {<instance_or_signal_path> ...}]
set_domain_supply_net <name> -primary_power_net <signal_path> \
                             [-primary_ground_net <signal_path>]
```

Paths accept `/` or `.` separators. A domain with no `-elements` applies to the
top instance. Elements must resolve at elaboration to an existing instance
subtree or an existing signal path; supply control nets of the domain are never
corrupted.

## Runtime behavior

- Primary power `0`, or primary ground `1`, collapses the domain: all controlled
  signals are forced to `X` for their full width.
- Primary power `1` with unspecified or known `0` ground powers the domain: X
  forces installed by this monitor are released and ordinary driver resolution
  resumes.
- Unknown (`x`/`z`) supplies keep the previous domain power state; they are
  counted as `UNKNOWN` at close rather than treated as a powered state.
- An explicit user force on a controlled signal is not overridden, and overlapping
  domains keep the first collapse until every owning domain powers up.
- At close, `UPF domain <name>: ON|OFF|UNKNOWN, <n> controlled signal(s)` is
  reported. Unsupported syntax, unknown elements, non-scalar or missing supply
  nets, duplicate options and missing power nets fail with
  `FILE:LINE: UPF: ...` diagnostics.

UPF file paths persist in `vcs`/`simv` snapshots and can be replaced by runtime
`--upf` options. `-gui` and `--native` flows reject `--upf` explicitly.

## Missing

This subset does **not** implement UPF libraries/scopes, supply networks,
switches, isolation, retention, level shifters, power-state tables, `set_power_*`
commands, corruption semantics other than whole-domain X, power-state event
monitoring, or IEEE 1801/VCS file and behavioral compatibility. See
`tests/test_upf.py` for the verified subset.
