# Save / restore / checkpoint / reseed (partial)

## Supported (narrow)

- `-seed <n>` sets the initial simulator RNG seed used by
  `$random`/`$urandom`/`$urandom_range`.
- `+ntb_random_seed=<n>` (and `+ntb_random_seed+<n>`) is accepted as a CLI
  plusarg and also sets the initial RNG seed.
- `$srandom(seed)` reseeds the simulator RNG during simulation.
- Desktop **Restart** re-elaborates and restarts the simulation from time 0
  (no saved runtime state).

## Deterministic replay checkpoints

The source-kernel CLI supports a bounded checkpoint subset:

```bash
svstudio run tb.sv --max-time 5 --save-state ck.json
svstudio run --restore-state ck.json
# or, from a compiled snapshot:
./simv --restore-state ck.json
```

`--save-state` records observable signal values, forced values, RNG state and
the simulation time at a quiescent boundary, together with an embedded design
snapshot. `--restore-state` uses that embedded snapshot only, deterministically
replays from time 0 to the recorded time, verifies every recorded value and the
RNG state, then continues to normal completion. A mismatch is an error and the
design does not continue. `--restore-state` cannot be combined with other
runtime options or source files, and is rejected by the GUI and native flows.
See `tests/test_state.py`.

This is **not** VCS simulation-state checkpointing: suspended generator/process
state is not serialized. It requires deterministic re-execution of the original
snapshot, seeds and plusargs, so external files or non-deterministic system
input changed between save and replay will be detected as a mismatch rather
than seamlessly resumed. It also does not provide incremental save or native
DPO/ICO optimization.

## Diagnosed / unsupported

- `$save`, `$restore`, `$restart`, `$checkpoint`, `$incsave`, `$reseed` are
  diagnosed as unsupported system tasks/functions. They do not silently succeed.
- No VCS `save/restore` command or file compatibility, no process-state image,
  and no incremental save.
- RNG reseed is only the Python simulator RNG state; it is not validated for
  VCS-identical random streams.

Full VCS save/restore/checkpoint parity remains missing.
