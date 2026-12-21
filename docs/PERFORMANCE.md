# Performance measurement and advanced runtime gaps

## Reproducible source-kernel microbenchmarks

The installed CLI includes:

```text
svstudio benchmark --lanes 8 --steps 100 --repeats 3 --output baseline.json
svstudio benchmark --lanes 32 --steps 1000 --repeats 3 --output scale32.json
svstudio benchmark --case nba --lanes 64 --steps 1000 --timeout 120
```

`--case` accepts `nba`, `hierarchy`, `fanout`, or `all` (default).
The generated workloads exercise:

- **nba:** independent 32-bit counters updated with nonblocking assignments.
- **hierarchy:** separate child instances with blocking counter processes.
- **fanout:** a toggling source driving multiple continuous assignments.

Each sample runs in a fresh subprocess. The default wall-clock timeout is
60 seconds per worker, including process startup. Workers run sequentially;
this is measurement isolation, not multicore simulation.

Before accepting a sample, the runner checks runtime diagnostics, exit code,
every expected final signal value, and the final simulation time. Failures and
timeouts produce a failed result and a nonzero command exit code. These final
state checks complement the scheduling regression suite; they are not exhaustive
event-by-event equivalence proofs.

The JSON report records:

- Separate compile/elaboration and kernel initialization/run/close elapsed
  seconds, individual trials and medians. Python process startup, initial
  package imports, source generation and source writing are outside the timed
  regions; lazy imports during compilation/simulation remain included.
- A separate correctness-checked `tracemalloc` run. Its peak traced Python
  allocations cover compilation, simulation and validation, excluding prior
  interpreter/package initialization. This is **not total process RSS**, native
  memory usage, or a commercial capacity measurement. Instrumented memory
  timings are deliberately excluded from the timing results.
- Platform, interpreter, CPU identity/count, UTC timestamp, workload parameters
  and source digests. `package_source_sha256` fingerprints available package
  Python files; it is null when a frozen bundle omits those source files.

No timing thresholds are asserted in unit tests. Run benchmarks on a quiet
machine and compare the same workload/source fingerprint and configuration.
There is no VCS reference run, automatic regression verdict, throughput claim,
large-design corpus, RSS cap measurement, or native-backend performance result.

## Recorded evidence (2026-12-19)

Windows x64, Python 3.12.10, six logical CPUs; source kernel, three timing trials
and one separate memory trial per case. Raw results, including all parameters:

- [8 lanes / 100 steps](audit/performance_baseline.json)
- [32 lanes / 1000 steps](audit/performance_scale32.json)

| Case | 8/100 median simulation seconds | 32/1000 median simulation seconds |
| --- | ---: | ---: |
| NBA | 0.0410 | 1.4354 |
| Hierarchy | 0.0392 | 1.3766 |
| Fanout | 0.0245 | 0.5334 |

All six configurations passed their correctness checks. Both lane count and
step count change between these configurations: this is not a single-variable
scaling experiment. Commercial-scale performance/capacity remains **Unverified**.

## Advanced runtime work still required

| Capability | Status and implementation prerequisites |
| --- | --- |
| Xprop/race elimination | Partial. Checked conditional `tmerge`/`xmerge` subset with shadow state and side-effect-free commits. Case/edge/net/array/UDP/glitch/race regions, config files, native backend and reference regressions remain missing. See `docs/ADVANCED_RUNTIME.md`. |
| UPF/native low power | Missing. Requires power-intent parsing, design binding, supply/domain state, isolation, retention and corruption semantics. |
| Multicore/HyperSim | Missing. Requires a parallel scheduler with deterministic cross-partition synchronization and equivalence tests. Separate benchmark workers do not implement this. |
| Save/restore/DPO/ICO | Partial. Deterministic replay checkpoints verify observable state before continuing; no suspended-process serialization. Existing snapshots re-elaborate sources and native partition builds are not DPO/ICO. Requires process-state serialization and independently validated optimization passes. See `docs/SAVE_RESTORE.md`. |
| SDC-aware simulation | Partial. Strict `create_clock` period binding/checking subset; no Tcl, generated clocks, exceptions or static timing. See `docs/ADVANCED_RUNTIME.md`. |
| Verdi/VIP/Formal/ZeBu integrations | Missing. Requires documented integration interfaces, supported versions and real peer-tool interoperability fixtures. |
| Commercial capacity | Unverified. Requires representative larger designs, total RSS/native-memory measurements and matched reference-tool runs beyond these microbenchmarks. |

Next performance work: independently vary lanes and steps, add full-process
memory measurements, profile measured hot paths, and retain correctness gates
for every optimization. Standalone Windows benchmark execution must be tested
after rebuilding the installer.
