# Save / restore / checkpoint / reseed (partial)

## Supported (narrow)

- `-seed <n>` sets the initial simulator RNG seed used by `$random`/`$urandom`/`$urandom_range`.
- `+ntb_random_seed=<n>` (and `+ntb_random_seed+<n>`) is accepted as a CLI plusarg and also sets the initial RNG seed.
- `$srandom(seed)` reseeds the simulator RNG during simulation.
- Desktop **Restart** re-elaborates and restarts the simulation from time 0 (no saved runtime state).

## Diagnosed / unsupported

- `$save`, `$restore`, `$restart`, `$checkpoint`, `$incsave`, `$reseed` are diagnosed as unsupported system tasks/functions. They do not silently succeed.
- No simulation-state checkpoint image, no restore into a running process state, no incremental save, and no VCS `save/restore` command/file compatibility.
- RNG reseed is only the Python simulator RNG state; it is not VCS process-state save/restore and is not validated for VCS-identical random streams.

This is a narrow partial behavior. Full VCS save/restore/checkpoint parity remains missing.
