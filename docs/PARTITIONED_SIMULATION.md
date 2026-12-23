# Deterministic partitioned simulation (`--partitions`, not true multicore)

## Scope

`--partitions N` (repeatable run-time option for the source kernel only) splits the
elaborated initial/procedural processes into `N` deterministic partition groups
(round-robin by process index) and services them in a fixed index order at every
time step. Each partition tracks its own active/inactive/reactive/NBA queues and
delayed-event heap, while all partitions share the global design, signals, time
wheel and RNG.

This is a **bounded multicore-equivalent subset**. It is single-threaded,
deterministic scheduling — not true parallel execution, not race-free, and not
VCS/HyperSim parity. It is provided so that a fixed configuration (same `N`,
same seed, same inputs) is repeatable across runs.

## Behavior

- Processes are assigned to partitions round-robin at elaboration.
- A master scheduler drains each partition's delta-cycle work (active, inactive,
  NBA, reactive regions) before moving to the next partition, in fixed index
  order.
- Time advances to the earliest delayed event across all partitions, then all
  due delayed callbacks fire in counter order.
- Results are deterministic for a fixed partition count and seed. Different
  partition counts may schedule delta-cycle work in a different order, so
  results are **not** asserted identical across counts (designs with races may
  differ).
- `--partitions` must be a positive integer. It is rejected by `--native`,
  `--gui` (DVE) and replay-checkpoint flows, which require the single-partition
  batch source kernel.
- Partition count is retained in `vcs`/`simv` snapshots and can be overridden at
  `simv` run time.

## Missing / not claimed

- True parallel or multicore execution (no worker processes, no thread
  synchronization, no shared-memory design partitions).
- Race elimination or deterministic results across different partition counts.
- VCS design-partition semantics, incremental partitioning, or distributed
  execution.
- Performance speedup (partitioning adds scheduling overhead).

See `tests/test_partition.py` for the verified determinism and finish behavior.
