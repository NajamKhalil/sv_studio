# Development status and continuation handoff

Last updated: 2026-12-24.

## User requirements — preserve across sessions

- Build a complete Synopsys VCS-compatible simulator and proper native DVE,
  including CLI, scripting, behavior and UI parity.
- No HTML/browser UI substitutes, decorative features or silent no-op flags
  counted as implementation. Existing legacy compatibility shortcuts still need
  to be replaced.
- Deliver an installable application, not a repository-dependent workflow.
- Update this file as work progresses and before each handoff. The user may
  return after approximately five hours with "continue"; resume from here.
- Reference release not yet selected. Continue public manual research without
  blocking on that choice; distinguish verified behavior from intended parity.

## Current work

### 2026-12-24: implement missing matrix rows as bounded native subsets

Implemented 7 of the 10 previously `missing` rows from `STATUS.html` /
`docs/audit/feature_matrix.json` as explicitly bounded **Partial** subsets; 3
remain honestly **Missing**:

- **Memory/MDA (partial):** `Design.all_memories`/`memory_by_path`, hidden
  native Memory tab with radix formatting and cell edit dialog, plus console
  `memory list|show|get|set` and checked `write_memory_cell`. Static arrays
  only; no dynamic/associative/multidimensional arrays or struct MDA fields.
- **Process/thread and class object debugging (partial):** kernel
  `Process.started`/`location`/`scope_path`/`steps`, `svstudio/debug_inspect.py`
  (`inspect_processes`, `inspect_objects`, `parse_debug_literal`,
  `set_object_field`), hidden Threads/Objects tabs and console `threads`,
  `objects`, `object set ID FIELD VALUE`. No call stacks, VCS thread IDs, class
  arrays, method invocation or UVM semantics.
- **Multi-database comparisons (partial):** `WaveCompareSet`,
  `compare_wave_database_set`, `format_compare_set`, multi-file
  `wave-compare`, multi-select VCD `Compare...`; pairwise against one baseline.
- **Scalable trace loading (partial):** binary-search `WaveDatabase.value_at`
  and viewport-culled `draw` with horizontal scroll redraw; transitions still
  in memory, no persistent index or lazy loading.
- **Environment variables (partial):** `svstudio/environment.py`,
  `apply_environment`/`describe_environment`; `VCS_HOME`, `VC_HOME`, `VCS_LOG`,
  `VCS_CC`, `SNPS_SIM_DEFAULT_GUI`; `doctor` prints the bounded meanings.
- **DVE session startup (partial):** `validate_session_startup` in
  `debug_session.py`; `dve -session FILE` validates native JSON or bounded
  Tcl-list scripts, applies waves/zoom/radices subset to a VCD viewer, exits 0
  silently with no waveform, never executes simulation-control commands.
- **Utilities (partial):** `vlogan` analysis summary (`svstudio-analysis-v1`,
  `-work` accepted only there), `urg` native coverage text/JSON report
  (`svstudio-urg-report-v1`), `vcd2vpd`/`vpd2vcd` explicit unsupported exit-2
  diagnostics. Installed entry points/wrappers/smoke checks updated.

Still **Missing** and not faked: vendor integrations (Verdi/VIP/Formal/ZeBu),
native VPD read/write/live tracking, FSDB/FST interoperability. Also not
implemented: full Tcl/UCLI interpreter, true VPD/FSDB/FST binary formats,
setup `.exe` build (no `ISCC.exe`), installed Windows audit of the new
features beyond distribution smoke checks. See `docs/UTILITIES.md`,
`docs/DVE_CONTROLS.md`, `docs/COVERAGE.md`, `docs/WAVE_COMPARE.md`,
`docs/WAVE_CONTROLS.md`, `docs/VCS_DVE_AUDIT.md`.

Tests: `tests/test_inspect_tools.py` covers all seven additions (debug
literals, memory/thread/object inspection and GUI/console, environment
defaults, `vlogan`, `urg`, `dve -session` validation with VCD launch,
unsupported VPD converters, `value_at`, multi-database compare, WaveViewer
session restore and multi compare). Full suite passed: **268 tests run,
5 skipped, no failures** (`python -m unittest discover -s tests -v`).

Evidence and build: `scripts/audit_compatibility.py` source and rebuilt
portable probes both report `MATCH 63, REJECTED 2, UNVERIFIED_ACCEPTANCE 1`
with `dve_session_cli: MATCH` (updated `docs/audit/probe_results.json` and
`docs/audit/installed_probe_results.json`, whose runtime is the portable
release executable). `scripts/update_status.py` and `--check` pass after
regenerating `STATUS.html` and packaged inventory. `scripts/build_windows.ps1`
rebuilt `dist\SVStudio-0.1.0-windows-x64.zip` (SHA256
`0029EB427AE1D5BAF4C764AF8EF756E16050256EB98C67BCDDD8F16671E8B009`; no
ISCC.exe, so no setup `.exe`). `scripts/verify_distribution.py` passed outside
the checkout with Python removed from PATH, including new `vlogan`/`urg`/VPD
converter wrapper checks and `doctor` env output; frozen `svstudio.exe demo
-gui=dve` stayed alive in a 5-second GUI smoke test.

Next: implement true VPD/FSDB/FST only when proprietary specs/tools/fixtures
are available; add vendor integration interfaces/fixtures; deepen Memory/MDA
and class/thread debugging (dynamic/MDA arrays, call stacks, UVM semantics);
build the setup `.exe` when `ISCC.exe` is available and rerun
`scripts/verify_installer.ps1`; add differential runs against a selected VCS
release.

### 2026-12-23: DVE-style native desktop restyle from supplied screenshots

- Inspected the 29-image `Synopsys_VCS_DVE_Screenshots/` reference collection and
  restyled the native Tk application toward classic gray dense DVE chrome. Added
  `svstudio/dve_style.py` for shared theme/fonts, 13x13 pixel-art icon bitmaps,
  menu/toolbar helpers and tooltips. No HTML/browser UI or web wrapper was added.
- `Debugger` now has the nine Appendix A menus in order (File, Edit, View,
  Simulator, Signal, Scope, Trace, Window, Help), two compact icon toolbar rows,
  Hierarchy/Variables panes, right workspace tabs for Source/Wave/Schematic/
  Assertions/List, bottom Log/History console with `dve>` command entry, and a
  status bar. Public fields/methods, JSON session compatibility and hidden Wave/
  Watch tab behavior remain preserved.
- Added native dialogs/actions for Open Database, Open File, Save Current View,
  Search for Signals/Instances, Simulator Setup, Set Bus, Set Expressions,
  Signal Groups, Set/List Breakpoints, Force/Deposit/Release, Compare, Execute
  Tcl Script, Help/About, VCD dump start/stop, pane toggles and context menus.
  Source view has a line gutter, clickable breakpoint gutter, current-statement
  highlight, keyword/comment/number/string coloring and source context menu.
- Wave view now renders a DVE-style Name/Value table (Group1/New Group rows) and
  black canvas with green scalar traces, gray/cyan buses, red X/Z regions,
  markers/cursor and scroll/zoom. The native VCD `WaveViewer` was restyled with
  menus/toolbars, Signals Name/Value tree, black canvas and styled history/
  compare reports while preserving its tested API and `marker_A` tag behavior.
- Bounded native additions are explicitly **Partial**, not full DVE parity:
  Schematic renders instance hierarchy boxes with probed values; Assertions
  summarizes counters/failure records; List displays live selected-signal
  transitions; Trace Drivers/Loads/Value Change conservatively scans module
  continuous assigns, procedural assignments and force statements. No full
  connectivity/fanin/fanout or X-cause engine.
- Still missing/limitations: dockable targeted views and drag/drop/maximization
  (only child VCD windows), exact Synopsys icon/theme pixel parity, full menu/
  key command coverage, full Tcl/UCLI interpreter, memory/object/thread windows,
  true VPD/FSDB/FST databases, VCS session interchange and source next/finish/
  call-stack navigation. See `docs/DVE_UI_REFERENCE.md`.
- Added `tests/test_dve_ui.py` (menu order, chrome/views/dialogs/toggles, AST
  drivers/loads trace, styled `WaveViewer`). Full suite: **257 tests run,
  5 skipped, no failures**. Updated `docs/audit/feature_matrix.json`,
  `docs/VCS_DVE_AUDIT.md` and `docs/DVE_UI_REFERENCE.md`; regenerated status.
- Standalone rebuild and frozen smoke test passed: `scripts/build_windows.ps1`
  rebuilt the portable Windows distribution (SHA256
  `7AD83D44C9FCEDB1345B1E994FA1566D0D77CE90A1685074A6EAC1F9AB918D75`; no
  ISCC.exe was available, so no new setup executable was produced).
  `scripts/verify_distribution.py` passed outside the checkout with Python
  removed from PATH, and the frozen `svstudio.exe demo -gui=dve` native Tk GUI
  stayed running in a 5-second launch smoke test.
- Next: capture additional GUI parity gaps against the screenshots (docking/
  targeted TopLevel views, exact toolbar/menu glyphs, preference dialogs, stack/
  thread/memory views), then select a VCS/DVE reference release and obtain
  licensed differential runs. Rebuild the setup executable when ISCC.exe is
  available and rerun `scripts/verify_installer.ps1`.

### 2026-12-23: deterministic partitioned simulation subset

- Added `--partitions N` (source kernel, batch mode) in `svstudio/kernel.py` with CLI
  wiring in `svstudio/cli.py`. Processes are assigned round-robin to `N` partitions;
  each partition tracks its own active/inactive/reactive/NBA queues and delayed-event
  heap while all partitions share the global time wheel, signal set and RNG. A master
  scheduler services partitions in fixed index order at every time step, so a fixed
  count/seed/inputs is deterministic across runs.
- This is a bounded multicore-equivalent subset: single-threaded deterministic
  scheduling, not true parallelism, not race-free, results not asserted identical
  across different counts. Rejected by `--native`, `--gui` (DVE) and replay-checkpoint
  flows; retained in `vcs`/`simv` snapshots and overridable at `simv` run time.
- Six focused regressions (`tests/test_partition.py`) verify finish behavior across
  counts 1/2/4, count-independent staggered-write results, per-config determinism,
  positive-integer validation, and native/GUI rejection. Full suite: **254 tests run,
  5 skipped, no failures**.
- Matrix and audit mark Multicore/HyperSim-equivalent execution **Partial**. True
  parallel execution, race elimination, VCS/HyperSim performance/equivalence evidence,
  true process-state save/restore, DPO/ICO, vendor integrations and commercial-scale
  capacity remain Missing/Unverified. See `docs/PARTITIONED_SIMULATION.md`.
- Standalone rebuild and frozen smoke test passed: `scripts/build_windows.ps1`
  rebuilt the portable Windows distribution (SHA256
  `804E1E475FEEBECDCE6EEB5CDB829F09B0C09435B8DE72AB53D9E81105990856`;
  no ISCC.exe was available, so no new setup executable was produced). The
  extracted app ran outside the checkout with Python removed from PATH:
  `--partitions 1/2/4` all produced `x=5 y=7`, repeated runs were deterministic,
  and `--partitions 0` was rejected (exit 2).
- Next: rebuild the Windows setup executable when ISCC.exe is available and rerun
  `scripts/verify_installer.ps1`.

### 2026-12-22: bounded UPF-inspired low-power subset

- Added `--upf FILE` (repeatable) in `svstudio/power.py` with CLI, kernel, signal
  and snapshot wiring. Strictly parses `create_power_domain` and
  `set_domain_supply_net`, binding `-elements` to existing instance subtrees or
  signals and validating scalar supply nets; no Tcl evaluation.
- Runtime collapses a domain (forces controlled signals to X) when primary power
  is known `0` or primary ground is known `1`; powers it back on when power is
  `1` with unspecified or known `0` ground, releasing only monitor-installed
  forces. Unknown supplies retain the previous state; explicit user forces and
  overlapping-domain collapses are preserved. Reports final `ON`/`OFF`/`UNKNOWN`
  domain state at close. UPF paths persist in `vcs`/`simv` snapshots and can be
  replaced at runtime; GUI and native flows reject `--upf`.
- Seven focused regressions (`tests/test_upf.py`) verify collapse/restore,
  hierarchical subtree and ground-driven collapse, unknown supply, explicit
  force preservation, snapshot/runtime override, malformed intent rejection and
  GUI/native rejection. Full suite: **248 tests run, 5 skipped, no failures**.
- Matrix and audit mark UPF/native low power **Partial**. This is not IEEE 1801
  or VCS native low-power parity: no UPF library/scope binding, supply networks,
  switches, isolation, retention, level shifters, power-state tables or
  state-dependent corruption; no licensed VCS differential runs. See
  `docs/LOW_POWER.md`.
- Standalone rebuild and frozen smoke test passed: `scripts/build_windows.ps1`
  rebuilt the portable Windows distribution (SHA256
  `064E2C9125E2CE6762F3267799410BE9243F19EF629FCF2D737F3B7166FA0874`;
  no ISCC.exe was available, so no new setup executable was produced). The
  extracted app ran outside the checkout with Python removed from PATH:
  `--version`, `--upf` collapse/restore/report, `-xprop=tmerge`, `--sdc`
  checked periods, `--save-state`/`--restore-state` and `benchmark`
  (`frozen: true`) all passed.
- Next: rebuild the Windows setup executable when ISCC.exe is available and rerun
  `scripts/verify_installer.ps1`. For real UPF parity, select an IEEE 1801/VCS
  release and obtain reference intent fixtures covering isolation/retention/
  level shifters before extending semantics.

### 2026-12-21: deterministic replay checkpoint subset

- Added `--save-state FILE` and `--restore-state FILE` to the source-kernel CLI.
  Save records observable signal/forced values, RNG state, time and an embedded
  design snapshot at a quiescent boundary. Restore re-elaborates from the
  embedded snapshot, deterministically replays to that time, verifies every
  recorded value and RNG state, then continues normal execution.
- This is explicitly not VCS state checkpointing: suspended process/generator
  state is not serialized; `$save`/`$restore`/`$checkpoint`/`$incsave`/
  `$reseed` remain diagnosed; DPO/ICO optimizations remain missing. Changed
  external inputs are detected as replay mismatches rather than resumed.
  GUI/native flows reject checkpoints. See `docs/SAVE_RESTORE.md`.
- Five focused regressions cover successful replay/continue, value mismatch,
  embedded-snapshot-only restore with runtime-option rejection, invalid files
  and GUI/native rejection. Matrix/audit mark checkpoint/reseed **Partial** and
  the combined DPO/ICO row **Partial** with the optimization gap explicit.
- Full suite: 241 tests run, 5 skipped, no failures. Five focused checkpoint
  regressions passed. Status regeneration and `--check` passed after metadata
  updates.
- Standalone rebuild and frozen smoke test passed: `scripts/build_windows.ps1`
  rebuilt the portable Windows distribution (SHA256
  `9582BAC835AF8271479B13D55963DA371A24210F3FC1E1E940479B47CC39D72A`;
  no ISCC.exe was available, so no new setup executable was produced). The
  extracted app ran outside the checkout with Python removed from PATH:
  `--version`, SDC checking, checkpoint save/replay/continue, benchmark
  (frozen report with `frozen: true`) and `-xprop=tmerge` all passed.
- Next: rebuild the setup executable when ISCC.exe is available and rerun the
  installer/uninstall lifecycle script. For true VCS save/restore, obtain a
  named release's checkpoint format/semantics and process-state serialization
  requirements before making parity claims.

### 2026-12-21: bounded Xprop and SDC clock-check subsets

- Added a checked native `-xprop[=tmerge|xmerge|vmerge]` source-kernel subset.
  On an unknown integral `if` condition, supported branches execute in shadow
  state and assignment results merge without speculative writes, I/O, listeners
  or coverage. `tmerge` retains agreeing bits, `xmerge` writes X to targets,
  and a missing else retains the entry value. Unsupported ambiguous branches,
  targets and instrumentation fail with a source-located diagnostic before any
  mutation. This is not full VCS Xprop/race elimination: no case/edge/net/array/
  UDP/glitch/race-region modes, config files or native-backend support.
- Added `--sdc FILE` with a strict `create_clock` `get_ports`/`get_nets` subset.
  Constraints bind existing scalar signals, validate positive integral-fs
  periods, persist in snapshots and can be replaced at runtime. Known 0->1
  transitions are checked against the period; mismatches report the SDC file
  location and fail the run. Unknown/too-short traces are never reported as
  passes. No Tcl, generated clocks, exceptions or static timing analysis.
- Matrix and audit mark Xprop, SDC and bounded CLI flags **Partial**. UPF,
  multicore/HyperSim, true process-state save/restore, DPO/ICO, vendor
  integrations and commercial-scale performance/capacity remain
  **Missing/Unverified** with explicit prerequisites recorded in the matrix and
  `docs/ADVANCED_RUNTIME.md`; the later replay-checkpoint subset is separate.
- Verification: 12 focused Xprop/SDC regressions passed; full suite ran
  236 tests, 5 skipped, with no failures. Documentation/status were updated;
  status regeneration and `--check` passed after metadata updates.
- Next: rebuild and smoke-test the standalone installer (new CLI options and
  benchmark are source-tested only). A full UPF/race implementation needs
  selected VCS release semantics, fixtures or licensed differential runs;
  vendor integrations need documented APIs and testbenches.

### 2026-12-19: correctness-gated performance measurement

- Added installable `svstudio benchmark`: generated NBA, hierarchy and fanout
  workloads with configurable lanes/steps/repeats and isolated workers with
  timeouts. Validates final values, final time, diagnostics and runtime status.
  Reports compile/run timing samples and medians; a separate worker measures
  peak traced Python allocations (not process RSS). Records environment,
  workload/package source digests and UTC timestamp.
- Recorded all three cases at 8 lanes/100 steps and 32 lanes/1000 steps, three
  timing runs plus one memory run each. All validated. Raw JSON evidence is in
  `docs/audit/performance_baseline.json` and `performance_scale32.json`; semantics,
  results and limitations are documented in `docs/PERFORMANCE.md`.
- Commercial-scale performance remains Unverified. Xprop/race elimination,
  UPF, multicore execution, state save/restore/DPO/ICO, SDC and vendor-tool
  integrations remain Missing. Native object caching exists but is distinct
  from runtime optimization or state checkpointing.
- Five focused benchmark regressions passed, including wrong-value/time/error
  rejection, isolated CLI reports and timeout failure reporting. Full suite:
  224 tests run, 5 skipped, no failures. Counter example: 7 assertions passed.
  Status regenerated and freshness checked after metadata updates.
- Next: independently sweep lanes and steps; collect process RSS and profile
  bottlenecks before changing the scheduler. Define Xprop merge/side-effect
  semantics before implementing an instrumentation mode. Obtain documented
  vendor integration APIs/fixtures. Rebuild and smoke-test the standalone
  installer (benchmark command has not been tested frozen).
- Prior VCD hierarchy/precision/history work remains local and is preserved.
  No commit/push performed in this session.

### 2026-12-18: VCD hierarchy/precision and native value-history subset

- Writer emits nested ordinary scopes instead of flattened names and writes
  integer kernel femtoseconds with a 1fs header. Tested colliding flattened
  names, widths, X/Z and 1fs transitions through both writer/reader and kernel.
  Full escaped scope/range/type/alias writer fidelity remains unverified.
- VCD reader tokenizes line-by-line, avoiding a whole-file text/token copy.
  All transitions remain resident; scalable indexing is still Missing.
- Native VCD viewer Value history opens a scrollable selected-signal table;
  same-tick records are retained. Live history, pagination, cursor linking
  and editing are pending. Matrix marks list/value history Partial.
- Verification: 3 focused tests passed; full suite ran 219 tests, 5 skipped,
  no failures. Counter example passed (7 assertions). Status regeneration
  and freshness check are required after metadata edits.
- Remaining requested work: native VPD read/write/live tracking; FSDB/FST
  interoperability; persistent trace indexing and viewport rendering; memory/
  MDA editor; connectivity schematics and drivers/loads/X tracing; assertion
  attempt browser; class/process inspector; multiple-design comparison.
  These remain Missing, not implemented by the VCD changes.
- Next: add a persistent trace index and lazy range queries with bounded-memory
  tests, then use those queries for waveform drawing and paginated history.
  For binary formats, establish real format libraries/specifications and
  independent fixtures before implementing readers/writers. Rebuild and audit
  the standalone Windows installer; current changes are source-tested only.

### 2026-12-16: native VCD waveform comparison subset

- Added a native VCD-only comparison engine (`svstudio/waveform.py`): compares
  sampled values at change timestamps, detects width and missing-signal
  mismatches, and produces a deterministic text report. Available through
  `svstudio wave-compare <ref.vcd> <actual.vcd>` (exit `0` on match, `1` on
  differences; optional `--signal`, `--start`, `--end`, `--report`) and the
  VCD viewer **Compare…** action. See `docs/WAVE_COMPARE.md`.
- Focused regressions cover detected differences, matching traces, missing
  signals and CLI exit codes. Matrix/audit mark waveform comparison **Partial**.
  This is not VCS VPD waveform compare: no FSDB/FST/analog/transaction compare,
  no timing tolerance, rename mapping, glitch equivalence or diff overlay.
- VPD native read/write/live tracking and FSDB/FST interoperability remain
  **Missing** and explicitly rejected; VPD paths are still only limited legacy
  aliases where accepted, not supported databases.
- Verification completed: 216 tests run, 5 skipped; status freshness passed.
  Commit f8bc1f0 pushed successfully to main.

### 2026-12-16: native live waveform bus/virtual expression subset

- Native live debugger now supports basic bus inspection and virtual waveform
  rows over recorded signal history. New console commands:
  `expand SIGNAL` (adds bus + per-bit rows), `slice SIGNAL [msb:lsb]`,
  and `virtual NAME EXPR` (named expression row). Supported expression subset:
  signal references, `[bit]`/`[msb:lsb]`, `~`, `&`, `|`, `^`, `==`, `!=`.
  Virtual/slice rows participate in waveform drawing, radix formatting and
  `find ... edge|rise|fall|value`; names can be targeted as `expr:NAME`.
  Native JSON sessions persist `virtual_waves` and restore virtual/slice rows.
  See `docs/WAVE_CONTROLS.md`.
- Focused Tk regression covers bus expansion, slice rows, virtual expression
  evaluation, search and radix; session round-trip covers virtual/slice
  persistence. Full suite: **213 tests, 5 skipped**.
- Matrix/audit mark “Bus expansion / virtual signals / expressions”
  **Partial**. Not implemented: DVE expression language/virtual-bus editor,
  VCD post-process expression rows, analog/transaction/enum display,
  glitch-aware/delta-cycle-complete measurement, or VCS/DVE UI parity.
  Status freshness check passed.
- Next: extend expression model (concat/arith/conditionals) only with tests,
  add VCD-viewer expression/slice support if kept native, and compare against
  selected DVE reference behavior. Rebuild/audit standalone Windows install.

### 2026-12-16: native waveform markers, search and radix subset

- Live debugger and native VCD window now have named A/B markers, signed
  B−A measurement and forward edge/rise/fall/value search on recorded
  transitions. Live console supports `marker`, `delta`, `find` and `radix`;
  VCD window has search and radix selectors. Integral values display as
  binary/hex/octal/unsigned/signed; X/Z is preserved or shown as unknown,
  not silently treated as zero. Live Data/Watch panes use the selected
  radix, which persists in native JSON sessions. See
  `docs/WAVE_CONTROLS.md`.
- Four focused tests cover formatting, marker/search semantics and native
  live/VCD windows; full suite **212 tests, 5 skipped**. Matrix and DVE
  audit mark the two requested rows **Partial**. Freshness check passed.
- Enum-name, ASCII and analog/real plotting are still **Missing**. Live
  history collapses same-tick changes; no glitch, expression or conditional
  search, DVE measurement/UI parity or installed Windows build audit.
  Next: preserve delta-cycle records and implement full multi-cursor/glitch
  search; add enum metadata and true real/analog channels before claiming
  those display types. Compare against a selected DVE release and smoke-test
  a rebuilt standalone Windows installer outside the checkout.

### 2026-12-16: native debugger controls and session subset

- Native Tk console now drives live signals with `deposit`, `force` and
  `release`. Deposit is a one-time variable write superseded by the next
  HDL assignment; force overrides the resolved value until release. This
  reuses the signal kernel, not placeholder controls. Focused regression
  checks the behavior across scheduled assignments and rejects invalid
  signals/literals.
- Tcl-list-style quoting replaces whitespace splitting for single commands.
  Bounded `source` scripts execute supported native commands and stop at
  first error; Tcl evaluation, substitution, procedures and DVE Tcl APIs
  are **not** implemented. Native JSON session save/load (also File menu)
  restores signal groups, wave/watch selections, breakpoint configuration,
  active scope/view, zoom and window geometry; loader rejects invalid signal
  paths before changing the UI. This is not DVE session interchange or
  simulator-state persistence. See `docs/DVE_CONTROLS.md`.
- Matrix and DVE audit mark all three requested categories **Partial**,
  updating related source-view, layout and waveform-group notes. Full suite:
  **208 tests, 5 skipped**; 10 focused debugger/session tests passed. Status
  freshness check passed. No installed Windows build audit or differential
  VCS/DVE validation for these controls.
- Next: investigate actual DVE Tcl API and session formats for a selected
  reference release; implement supported Tcl semantics and session migration
  with explicit compatibility tests. Extend force/deposit to net/strength
  and scheduler semantics with reference behavior checks. Rebuild and test
  the standalone Windows installer outside the checkout.

### 2026-12-16: native debugger source stepping and breakpoint subset

- Added opt-in kernel `DebugController` / `DebugWait` that pauses a process
  before a procedural source statement, retaining source file/line and
  instance scope. Native Tk debugger has Step Source (F11), current-line
  highlighting, and console `break line N`, `break signal PATH`,
  `break time N`, `where`, `source-step`. Line stops are pre-execution;
  signal and time stops occur on observed kernel callbacks. Breakpoints
  survive debugger Restart. Batch simulation is unchanged when no debugger
  controller is attached.
- Three focused headless tests verify source resume and stepping, precise
  line/instance identification, signal/time pauses and invalid targets;
  a Tk integration test verifies console breakpoint, highlighted source
  and Step Source. Full suite **205 tests, 5 skipped** (external C compiler
  unavailable).
  Audit unchanged: **61 MATCH, 4 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across
  **66** probes; native debugger behavior is covered by tests, not CLI
  compatibility probes. Matrix Missing -> **Partial** for source stepping
  and breakpoints. See `docs/DEBUG_BREAKPOINTS.md`. Status check passed.
- No source next/finish or subroutine call stack, task/assertion/conditional
  breakpoint types, exact scheduling-region stops, VCS/DVE visual parity,
  or installed-Windows GUI verification. Next: add execution-frame tracking
  for functions/tasks, `next`/`finish` behavior and missing breakpoint
  classes with native UI tests and differential reference checks.

### 2026-12-16: measured functional covergroup subset

- Module-local `covergroup` declarations with a single posedge/negedge
  sampling event or explicit `handle.sample()` now work for declared
  integral-signal coverpoints with explicitly named constant-value bins
  and two-coverpoint crosses. `cg c = new;` creates a handle. Counts,
  including zero-hit cross bins, are written to a separate
  `functional_coverage.svstudio.json` at the end of a batch run.
  `vcs`/`simv` re-elaboration and direct run are tested; unsupported
  bins/cross syntax is source-located and rejected.
- Three focused tests pass. Full suite **201 tests, 5 skipped** (external
  C compiler unavailable). Source audit **61 MATCH, 4 REJECTED,
  1 UNVERIFIED_ACCEPTANCE** across **66** probes; `covergroup` verifies
  real JSON cross-bin counts. Matrix Missing -> **Partial**. See
  `docs/FUNCTIONAL_COVERAGE.md`. Status freshness check passed.
- This is not IEEE/VCS functional coverage parity: no automatic/range/
  transition/ignore bins, coverage options/get_coverage, sampling regions,
  VCS VDB or merge with code coverage; no installed Windows audit. Next:
  implement correctly sampled bin kinds and per-instance coverage options,
  integrate functional DB merge/reporting, verify against a selected VCS
  release, and run standalone installer smoke test.

### 2026-12-16: executable line/toggle coverage and JSON merge subset

- Source-kernel `-cm line+tgl` (also individual `line`/`tgl`) now counts
  executed procedural statement lines and known 0->1/1->0 signal bit
  transitions and writes a documented `svstudio-coverage-v1` JSON database
  via `--coverage-db`. `vcs` snapshots retain the selected modes for `simv`.
  `svstudio coverage-merge OUTPUT DB DB...` sums compatible inventories
  and rejects incompatible ones. Three focused tests verify measured hits,
  toggles, uncovered lines, snapshots, merges and explicit rejection of
  unsupported switches/native backend.
- Full suite **198 tests, 5 skipped** (C compiler unavailable); audit
  **60 MATCH, 5 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across **66** probes,
  with `coverage_cli` MATCH checking database content. Matrix changes only
  code coverage and coverage merge from Missing to **Partial**. See
  `docs/COVERAGE.md`. Generated status freshness check passed.
- Not VCS `.vdb` or URG; condition/branch/FSM coverage, functional
  covergroups, exclusion, source fingerprint, coverage planning/closure,
  GUI/native instrumentation remain missing. The other requested areas
  (Xprop/race modes, UPF, multicore/HyperSim, DPO/ICO, SDC, vendor APIs)
  also remain Missing. Next: implement and test functional covergroup/bin
  sampling or extend condition/branch coverage; verify database behavior
  against an authorized VCS release before parity claims. Installed
  Windows product not rebuilt/audited.

### 2026-12-16: SVA sampled-value and disable-iff subset

- Clocked `assert property (@(posedge/negedge clk) disable iff(expr) ...)`
  now suppresses disabled samples and cancels pending simple implication
  state when the disable signal changes between clocks. An unknown disable
  condition errors explicitly. Added one-argument integral `$past`, `$rose`,
  `$fell`, `$stable`, `$changed`, `$sampled` in clocked properties with
  per-instance/per-property history and sampling even across short-circuited
  expression branches; unsupported argument signatures fail explicitly.
- Four focused regression tests passed. Audit probes `sva_disable_iff` and
  `sva_sampled_values` MATCH; source audit **59 MATCH, 6 REJECTED,
  1 UNVERIFIED_ACCEPTANCE** across **66** probes. Full suite **195 tests,
  5 skipped** (external C compiler unavailable). Matrix Missing -> Partial;
  see `docs/SVA_SAMPLING.md`.
- **Not full IEEE SVA:** values are sampled after event resumption rather
  than the preponed region, and only one outstanding implication attempt is
  tracked; overlapping attempts, full clock/temporal arguments and VCS
  differential validation remain pending. Installed product not rebuilt.
  Next: preponed/observed sampling and multiple independent property
  attempts, then verify against a selected VCS reference release.

### 2026-12-15: authorized protected-source profile (partial)

- Added a strictly limited, project-owned `SVStudio`-key v1-shaped protected
  envelope decryptor using the `cryptography` package: RSA PKCS#1 v1.5
  unwraps a 16-byte AES key; AES-128-CBC with prefixed IV and PKCS#7 padding
  decrypts a base64 HDL block in memory. Active SV `pragma protect and VHDL
  `protect blocks compile after successful decryption. `--protect-key
  NAME=private.pem` supplies the key to direct runs and `vcs`; `simv` must
  receive it again. Snapshots contain encrypted source paths, not key paths,
  keys, or decrypted text. Packaging build installs the crypto dependency.
- Focused tests cover real encrypted SV direct/snapshot execution and include
  files, encrypted VHDL in mixed HDL, wrong key, malformed and rights-managed
  metadata. Full suite **191 tests, 5 skipped**;
  source audit **57 MATCH, 7 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across
  **65** probes, including `protected_ip_authorized` MATCH. These tests use
  our own generated key/format and do not establish VCS interoperability.
- Matrix Missing -> Partial, limited to the project-owned profile. No
  authenticated ciphertext, rights/license enforcement, vendor-key access,
  confidentiality guarantee against process/debugger/diagnostic access,
  vendor IP interoperability, or installed-product verification. `--native`
  with `--protect-key` is rejected to avoid generated-source exposure. See
  `docs/PROTECTED_IP.md`. Next: authorized external interoperability vectors,
  authenticity and rights policy, leak review, and standalone Windows smoke
  test. Never treat a plain CBC envelope as a secure licensing mechanism.

### 2026-12-14: protected-IP fail-closed boundary (still missing)

- Active IEEE 1735 Verilog/SystemVerilog `` `pragma protect `` and VHDL
  `` `protect `` directives now produce source-located errors. Included
  SV files report their original location; inactive preprocessor branches
  and comments do not falsely reject. Previously `pragma was silently
  discarded, risking simulation of an empty protected design.
- Four focused tests pass. Full suite **185 tests, 5 skipped** (no C
  compiler configured); source audit **56 MATCH, 7 REJECTED,
  1 UNVERIFIED_ACCEPTANCE** across **64** probes, including fail-closed
  `protected_ip_rejection` MATCH. `docs/PROTECTED_IP.md` records researched
  public IEEE 1735 interoperability references and missing behavior.
- Feature matrix remains **Missing**: there is no decryption, authorized
  key management, rights enforcement or protected compilation. An
  authorized key pair/fixture and a vetted cryptographic backend are
  needed before implementing and testing real IEEE 1735 flows. The VCS
  reference release is unselected; vendor private keys are not available.
  Installed Windows application has not been rebuilt/audited. Next: build
  an authorized project-owned encrypted-IP fixture, specify supported
  IEEE 1735 revision/rights, integrate vetted crypto into installer,
  then test encrypted source directly and via vcs/simv snapshots.

### 2026-12-14: VHDL concurrent logic and mixed-HDL subset

- Added strict `.vhd`/`.vhdl` frontend parsing one entity/architecture with
  scalar/vector `std_logic`/`bit` in/out ports, local signals, and concurrent
  combinational logic expressions. VHDL is case-insensitive and lowers to
  the existing four-state digital kernel. SV module instances can connect
  directly to VHDL entities in the same compile; `vcs`/`simv` snapshots
  re-elaborate both original source files.
- Source-located diagnostics reject processes, conditional assignments,
  unsupported types, undeclared signals, and SystemC/C++ input rather than
  accepting it as HDL. Five focused tests including mixed runtime and
  snapshot pass. Full suite **181 tests, 5 skipped** (C compiler unavailable).
  Source audit **55 MATCH, 7 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across
  **63** probes including `mixed_vhdl_gate` MATCH.
- Matrix Missing -> Partial for VHDL/mixed HDL *only*. IEEE nine-value
  resolution, VHDL processes/packages/generics, timing/type conversion,
  SystemC and AMS remain missing. See `docs/VHDL_MIXED.md`.
  Installed Windows product not rebuilt/audited. Next: add real VHDL
  sequential process scheduling and type resolution with VCS differential
  tests; SystemC/AMS require separate dedicated runtimes.

### 2026-12-14: native DPI-C integer import subset

- Added module-local `import "DPI-C" function int/void` and `task` declarations
  with signed 32-bit `int` inputs, loaded from native shared libraries through
  `-sv_lib` / `--dpi-lib`. Calls use `ctypes` with a real C ABI. The CLI records
  absolute library paths in `vcs` snapshots for `simv` reload; libraries must
  remain present at runtime. Missing libraries/symbols, x/z arguments and
  unsupported declarations fail explicitly. `--native` codegen rejects DPI.
- `tests/test_foreign_interfaces.py` includes native system C-runtime `abs()`
  calls in direct and snapshot flows, `srand()` void task and negative tests.
  Full suite **176
  tests, 5 skipped** (no external C compiler configured); audit **54 MATCH,
  7 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across **62** probes, including
  Windows native `dpi_c_int_import` MATCH. No VCS differential validation.
- Matrix Missing -> Partial for this narrow DPI-C input/return subset.
  PLI/ACC/VPI/DirectC, callbacks, DPI export, rich types, output/inout,
  context, aliasing, native backend and full VCS ABI remain missing. See
  `docs/FOREIGN_INTERFACES.md`. Installed product not rebuilt/audited.
  Next: implement ABI-accurate packed vector/string/open-array marshaling,
  output/inout and exported callbacks with compiled C fixture tests.

### 2026-12-08: specify timing-check subset

- Replaced silent `specify` token skipping with a parsed, diagnosed subset:
  constant-limit `$setup(data, posedge/negedge ref, limit)` and
  `$hold(posedge/negedge ref, data, limit)` over declared local signals.
  Runtime monitors issue source-located, nonfatal warnings on violated
  windows; exact boundaries pass. Unsupported specify paths fail.
- Known unsupported SDF/pulse switches reject explicitly, and
  `$sdf_annotate` fails rather than silently succeeding. Two timing probes
  MATCH, specify path REJECTED; source audit now **50 MATCH, 7 REJECTED,
  1 UNVERIFIED_ACCEPTANCE** across **58** probes. Five focused tests pass;
  full suite: **159 passed** with external Zig configured. Installed Windows
  build not rebuilt.
- Matrix Missing → Partial only for the timing-check subset. SDF, path
  delays, min:typ:max, other timing checks, notifiers and pulse control
  remain missing; `docs/TIMING.md` records limits. Next: implement
  real specify-path delay and pulse handling, SDF cell/interconnect
  annotation and min/typ/max with VCS differential tests.

### 2026-12-08: memory load task subset ($readmemh/$readmemb)

- Added narrow `$readmemh`/`$readmemb` support for declared memories: reads
  hex/binary token files, supports `@address` and `//`/`/* */` comments, and
  accepts optional start/finish address arguments. Missing files, invalid
  tokens, and non-memory targets are diagnosed (no silent success).
- New `readmemh_load` audit probe MATCHES; `missing_memory_file_diagnostic`
  remains MATCH. Source audit now **51 MATCH, 7 REJECTED,
  1 UNVERIFIED_ACCEPTANCE** across **59** probes. Four focused tests pass;
  full suite: **163 passed, 5 skipped** with external Zig configured.
  Installed Windows build not rebuilt.
- Matrix Missing -> Partial for memory load tasks only. `$writemem*`,
  hierarchical/plusarg/VCS path semantics, full memory-image edge cases, and
  VCS differential validation remain missing. `docs/MEMORY_IO.md` records
  limits. Next: add `$writemem*`/stricter address/range semantics and
  VCS-differential memory-image cases.

### 2026-12-10: seed/reseed and save/restore diagnostics (partial)

- Added `$srandom(seed)` reseed support for the simulator RNG and accepted
  `+ntb_random_seed=<n>` / `+ntb_random_seed+<n>` as seed-setting CLI plusargs
  (in addition to `-seed`). Desktop Restart remains a re-elaboration from time 0.
- `$save/$restore/$checkpoint/$restart/$incsave/$reseed` now fail with explicit
  unsupported diagnostics (no silent success, no fake state image).
- New `srandom_reseed` audit probe MATCHES. Source audit now **52 MATCH, 7 REJECTED,
  1 UNVERIFIED_ACCEPTANCE** across **60** probes. Four focused tests pass;
  full suite: **167 passed, 5 skipped** with external Zig configured.
  Installed Windows build not rebuilt.
- Matrix Missing -> Partial for save/restore/checkpoint/reseed only. No
  simulation-state save/restore/checkpoint, no incremental save, no VCS
  save/restore command/file compatibility, and no VCS-identical random-stream
  validation. `docs/SAVE_RESTORE.md` records limits. Next: only claim more if a
  real state-serialization/checkpoint format and restore semantics are
  implemented and differentially validated.

### 2026-12-10: PLI/VPI/DPI boundary made explicit (still missing)

- Kept foreign-interface support honest (missing): no PLI/ACC/VPI/DPI/DirectC
  runtime or native ABI. Added explicit diagnostics/boundaries instead of
  ambiguous behavior.
- `-P NAME=VALUE` remains a parameter override; added `-pvalue+NAME=VALUE+...`
  parsing. `-P <file>` (PLI/VPI table-file form) now fails with an explicit
  message. DPI-C `import`/`export` declarations are diagnosed as unsupported.
- Added `tests/test_foreign_interfaces.py` (4 tests) and `docs/FOREIGN_INTERFACES.md`.
  Full suite: **171 passed, 5 skipped** with external Zig configured. Source
  audit unchanged from prior probe set (**52 MATCH, 7 REJECTED,
  1 UNVERIFIED_ACCEPTANCE** across 60 probes). Installed Windows build not rebuilt.
- Matrix remains Missing for PLI/ACC/VPI/DPI/DirectC (clarified note). Next:
  only claim progress with a real native interface ABI/loader/callback model and
  differential tests; do not count syntax rejection as interface support.

### 2026-12-08: limited program/reactive scheduling

- Parsed/instantiated program blocks with initial/final processes; program
  processes and their fork children execute in reactive after design active,
  inactive and NBA work. Added re-inactive for program `#0` and re-NBA for
  program nonblocking updates; edge wake-ups remain reactive. Native backend
  explicitly rejects program tops.
- `program_reactive_nba` and `program_reactive_event` source probes MATCH.
  `clocking_block` remains REJECTED with explicit diagnostic. Source audit
  now **48 MATCH, 6 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across **55** probes;
  strict audit still fails for other gaps. Four focused tests pass. Full
  suite: **154 passed** with external Zig configured; generated status
  freshness and diff whitespace checks pass. Installed Windows build not
  rebuilt. Release parity requires a separate installed-product audit.
- Matrix Missing → Partial for scheduling/program subset; clocking blocks,
  preponed/observed/pre/post NBA and full IEEE region/race rules remain
  missing. `docs/SCHEDULING.md` records limits. Next: implement sampled
  assertion/clocking input and output skew using distinct regions, add
  race-oriented differential tests against selected VCS release.

### 2026-12-07: named events, mailboxes and semaphores

- Added runtime named-event trigger/wait and simple mailbox/semaphore
  resource models, with blocking waits driven by kernel callbacks rather
  than guessed delays. Integral mailbox `put/get/peek`, `try_*` and `num`
  and semaphore `get/put/try_get` work for declaration-initialized handles.
- Three new timing-sensitive source probes MATCH: event wake-up, bounded
  mailbox backpressure and semaphore two-key acquisition. Audit is now
  **46 MATCH, 5 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across **52** probes.
  Six focused tests pass. Full suite: **150 passed** with external Zig
  configured (including class constructor rejection regression); generated
  status freshness and diff whitespace checks pass.
  Installed Windows build not rebuilt; prior UVM/fork changes are source-side.
- Matrix Missing → Partial; `docs/SYNCHRONIZATION.md` records missing
  event aliases, `->>`, `.triggered`, typed mailboxes, handle assignment,
  full IEEE scheduling/fairness and process cancellation. Next: support
  handle aliasing and typed payloads, expand contention/lifetime tests,
  and compare with the chosen VCS release.

### 2026-12-07: fork/join process groups

- `fork` is no longer a sequential block. Each branch is a separate
  scheduled kernel process with completion-tracked group state; `join`
  waits for all, `join_any` resumes after the first while other branches
  continue, and `join_none` returns immediately. Supports nested forks,
  named matching labels, shared parent variables and child survival after
  parent completion.
- Strengthened `fork_join` audit to check actual concurrent time and added
  `fork_join_any`/`fork_join_none` timing probes: all three MATCH. Source
  audit now **43 MATCH, 5 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across 49
  probes; strict audit still fails elsewhere. Five focused tests pass.
  Full suite: **144 passed** with external Zig configured; generated status
  freshness and diff whitespace checks pass. Installed Windows build not
  rebuilt. This milestone and the prior UVM work are source-side only.
- Matrix Missing → Partial. `docs/FORK_JOIN.md` records remaining
  `wait fork`, `disable fork`, process handles, cancellation, exact
  automatic-variable and IEEE scheduling semantics. Next: implement
  process-group cancellation and wait semantics with lifecycle/race tests,
  then compare against a licensed VCS release.

### 2026-12-07: built-in UVM test phases and objections

- Added an intentionally narrow `uvm_pkg` subset: base object/component/test
  and phase classes, `run_test("Name")` or `+UVM_TESTNAME` selection, synchronous
  build/connect callbacks and a timed `run_phase` task. The kernel executes
  the run task with real delays; counted phase objections hold it open.
  Missing/ambiguous tests, malformed callback signatures and objection
  imbalance fail visibly.
- Added source audit `uvm_test_phases`: MATCH. Audit now **40 MATCH,
  6 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across **47** targeted probes; strict
  audit still fails for known gaps. Five focused regressions pass, including
  a `vcs` → `simv` snapshot workflow with `+UVM_TESTNAME`. Full suite:
  **139 passed** with external Zig configured; status freshness check passed.
  Installed Windows application not rebuilt.
- Matrix Missing → Partial; `docs/UVM.md` records absent full `uvm_pkg`
  library, macros, constructor args, factory overrides, component hierarchy,
  configuration DB, TLM, sequences, standard reporting and full phase graph.
  By-name test selection must not be counted as a UVM factory. Next:
  implement real component construction/parenting and the standard factory
  API, then expand phase scheduling and UVM acceptance cases against the
  selected release's library.

### 2026-12-07: bounded class constraint solving

- Implemented a bounded exhaustive solver for integral class `rand` fields:
  pure Boolean/arithmetic constraints, multiple variables, inherited
  constraints, seeded choice and UNSAT return `0` without modifying fields.
  Direct equality anchors support otherwise-large (<=32-bit) fields;
  unanchored fields >12 bits, >100k search candidates and unsupported
  constraint syntax fail explicitly rather than returning a false answer.
  Unconstrained `randc` fields <=8 bits cycle through all values.
- Existing `class_randomization` audit changed REJECTED → MATCH, alongside
  `class_handles_virtual`. Current source audit: **39 MATCH, 6 REJECTED,
  1 UNVERIFIED_ACCEPTANCE** across 46 probes; strict audit still fails for
  other gaps. Randomization-focused tests: **5 passed**. Full suite:
  **134 passed** with external Zig configured; status freshness check passed.
  Installed Windows application not rebuilt.
- Matrix Missing → Partial, with exact limits in `docs/RANDOMIZATION.md`.
  Missing: full constraint language (`inside`, `dist`, `solve before`,
  inline constraints, soft constraints, arrays), scalable solver, uniform
  solution distribution and VCS seed parity. Next: add richer constraint
  forms and a complete solver, verify with licensed VCS and an installed
  standalone build. Include `svstudio/objects.py`,
  `svstudio/randomization.py` and their tests/docs when committing this
  milestone; tracked source changes alone are not a usable release.

### 2026-12-07: class handles, inheritance and method dispatch

- Added a real class object model for a checked subset: independent
  allocations and integral fields, null/alias handles and typed
  derived-to-base assignment, single inheritance, integral-returning
  methods with input arguments, and virtual override dispatch through base
  handles. Nonvirtual calls use the declared handle type. Classes can be
  defined in another explicit source file. Unsupported class syntax and
  incompatible handle assignments fail rather than silently coercing.
- New `class_handles_virtual` audit MATCH; existing `class_randomization`
  remains REJECTED (no `rand`/constraint solver). Source audit now
  **38 MATCH, 7 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across **46 probes**;
  strict audit still fails for other gaps. Class-focused suite: **8 passed**.
  Full suite: **129 passed** with external Zig configured; status freshness
  check passed. Installed Windows package not rebuilt or audited.
- Matrix Missing → Partial; `docs/CLASSES.md` lists missing constructors,
  UVM, randomization, class arrays/ports, event tracking and native support.
  During verification, commit `22aa2bb` appeared in the working tree with
  tracked source edits but without new files including `svstudio/objects.py`,
  `tests/test_classes.py` and the new feature-limit docs. Those files remain
  untracked; the committed tree alone is not a complete class implementation.
  Next: implement class constructors and broader type/handle locations,
  class task scheduling, visibility rules and object inspection separately;
  add a constrained-randomization solver before accepting its audit probe.

### 2026-12-07: interface instance scopes and hierarchical signals

- Added interface definitions to the parser/elaborator as distinct
  instantiable scopes. Interface signals and procedural processes run as
  actual simulation objects; module code can read/write instance signals
  hierarchically. Interfaces are not auto-selected as top modules.
- `interface` audit moved REJECTED → MATCH. Source audit: **37 MATCH,
  7 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across 45 probes; strict audit
  still fails for remaining gaps. Full suite **121 passed** with external
  Zig configured; three new interface regressions. Installed binaries not
  rebuilt or audited.
- Matrix Missing → Partial; **modports, virtual interfaces and
  interface-typed module ports are still missing**. Modport/virtual syntax
  fails explicitly. See `docs/INTERFACES.md`. Next: design real
  interface-port binding and modport signal views with direction checks;
  implement virtual handles separately, then compare to VCS reference.

### 2026-12-07: package constants and file-local imports

- Package bodies are no longer skipped. Added a checked constant-only
  `parameter`/`localparam` package subset, `p::N` expressions, explicit and
  wildcard module imports, and compilation-unit imports scoped to one source
  file. Packages in explicit files resolve across files; invalid references
  and unsupported package items fail with diagnostics.
- `package_import` audit moved REJECTED → MATCH. Current source audit:
  **36 MATCH, 8 REJECTED, 1 UNVERIFIED_ACCEPTANCE** (45 targeted probes);
  strict audit still fails for other gaps. Full suite: **118 passed** with
  external Zig configured for native tests; 3 new package regressions.
  Installed Windows application not rebuilt or independently tested.
- Matrix Missing → Partial; `docs/PACKAGES.md` records missing package
  types/variables/routines, `$unit` declarations, complete precedence,
  and multi-file compilation-unit options. Next: implement scoped package
  types and routines, strengthen constant dependency/precedence validation,
  then compare behavior with a licensed VCS reference.

### 2026-12-07: native incremental cache and process object partitioning

- Implemented `--native -Mupdate` with generated-source, compiler identity
  and artifact hash verification. Unchanged native objects and executable
  are reused; changed generated code recompiles, and damaged executables
  relink. The HDL front end still reparses and elaborates every build.
- Implemented opt-in `--native-partition`: a runtime object and separate
  translation units/objects per supported `initial` process. With `-Mupdate`,
  editing one process rebuilds its object and relinks without rebuilding the
  unchanged objects. No distributed worker execution, VCS design partition
  semantics or general HDL incremental dependency graph.
- Native regression tests exercise reuse, source invalidation, damaged
  executable recovery, partition-selective recompilation, native artifact
  execution and explicit rejection of non-native `-Mupdate`/partition.
  Native-only suite: **8 tests passed** using external Zig. Full suite:
  **115 tests passed** with `SVSTUDIO_CC` set to Zig. Installed Windows
  package not rebuilt; compiler still external. Matrix now Partial; see
  `docs/NATIVE_COMPILATION.md`.
- Next: test source include/macro invalidation and concurrent build safety,
  then design front-end dependency
  cache and actual distributed/partition compilation independently. Compare
  reference release behavior before VCS parity claims.

### 2026-12-07: DVE UI parity work — live Watch and filtered Hierarchy

- Continued native UI work against supplied DVE U-2023.03-SP1 User Guide,
  Ch. 2 Fig. 2-1 and p. 2-16 (Watch), Ch. 3 pp. 3-3–3-5 (Hierarchy filter).
  Public UT Austin DVE walkthrough cross-checks hierarchy/signal/wave flow
  but is older than the target documentation.
- Added a real case-insensitive Hierarchy text filter matching paths or module
  types and preserving parent scopes; active-scope/status line now sits at
  the bottom. Added a native Watch tab that opens only when a selected Data
  signal is added, tracks actual signal values during simulation, survives
  restart by path, and can remove selections. Data context menu supports
  Add to Waves and Add to Watches. No fabricated signal values.
- Reviewed DVE User Guide Appendix A pp. A-1–A-8 (PDF 1285–1292);
  reordered supported, functional menu groups to File/Edit/View/Simulator/
  Signal/Scope/Window. Unsupported DVE actions (including Trace and Tcl)
  are not presented as fake menus. Menu coverage remains far from exact.
- `docs/DVE_UI_REFERENCE.md` records supported behavior and missing DVE
  filter types, dockable/targeted views, thread-scoped watches, Tcl commands,
  complete menus and exact styling. `STATUS.html` now links directly to it;
  source-side matrix and packaged inventory track the partial features.
- GUI test covers filtered hierarchy, Watch creation/value/restart/removal,
  source/wave activation, command History and simulation step. Full suite:
  **114 run, 110 passed, 4 skipped** (optional toolchain/display tests);
  installed Windows binaries not rebuilt. `STATUS.html` regenerated and
  `scripts/update_status.py --check` passed.
- Next: inspect guide menu/toolbar reference and full-resolution Fig. 2-1,
  implement actual docking and multiple views/session persistence (not static
  imitations), then test screenshot and workflows against a licensed DVE
  U-2023.03-SP1 reference when available.

### 2026-12-06: DVE U-2023.03-SP1 manual and default workspace

- User supplied `G:\ProfessionalBackup\DVE-Documentation`, containing the
  dedicated DVE User Guide, Release Notes and Installation Guide, all titled
  **U-2023.03-SP1**; matches the supplied VCS manual release. Actual installed
  reference binary version is still unverified.
- Guide Ch. 2 Fig. 2-1 (PDF p. 85) specifies a TopLevel window with Hierarchy,
  adjacent Data, right Source, bottom Console; Ch. 2 describes Console Log/
  History, Ch. 4 links scope and source, Ch. 5 adds selected signals to a
  Wave view. Captured page-specific evidence and gaps in
  `docs/DVE_UI_REFERENCE.md`.
- Native Tk workspace now arranges resizable Hierarchy/Data/Source/Console
  accordingly; Wave is initially hidden and opens on adding actual signals,
  Source and Wave can be selected, and submitted console commands appear in
  History. Scope > Show Source focuses the linked source. No placeholder
  Tcl/interpreter, docking, multiple TopLevel windows, or full DVE styling.
- GUI regression expanded to assert default layout/view activation and
  command History. Full suite **112 tests run, 109 pass, 3 compiler-dependent
  skips**. Installed binaries not rebuilt; status regenerated and `--check`
  passed.
- Next: inspect reference appendix menus and screenshots
  at full resolution, then implement docking/targeted views, session configs,
  and additional real workflows iteratively.

### 2026-12-06: native DVE view/workflow increment

- User supplied `G:\ProfessionalBackup\VCS\VCS-Documentation`. Its VCS User
  Guide and Release Notes have PDF titles U-2023.03-SP1. No dedicated DVE UI
  guide or release-matched DVE screenshot was found there. A historical public
  DVE walkthrough identifies hierarchy, signals, waves, time controls and
  source navigation; it does not establish U-2023.03-SP1 DVE appearance.
- Implemented native Simulator/Signal/View menus wired to simulation and wave
  actions, resizable hierarchy/objects split, instance-linked source view,
  waveform zoom/horizontal scroll/time cursor and F5/F6/F10 shortcuts.
- Still **PARTIAL**, not exact DVE: need a confirmed installed DVE release,
  full view/menu/keybinding inventory, docking, sessions, execution-line
  mapping/breakpoints, database formats and waveform fidelity.
- GUI smoke passed; full suite **112 tests run, 109 passed, 3 compiler-dependent
  skips** (compiler absent from PATH). Installed Windows binaries were not
  rebuilt. Status freshness check pending after regeneration.
- Next: obtain release-matched DVE reference
  screenshots/manual, map each view and interaction and implement in the native
  desktop with workflow regression tests.

### 2026-12-06: opt-in native compiled subset

- Implemented `--native` (`vcs` or `svstudio run`) in `svstudio/native.py`
  and CLI. Real C codegen for a **checked two-state single-module subset**
  produces a `.c`, native `.obj` and standalone `.exe` on Windows. It does
  not reparse HDL at runtime, launch Python, or write a simv JSON snapshot.
- Multiple `initial` processes, constant positive delays, blocking/NBA
  assignments, simple expressions, selected display formats and `$finish`
  run in generated C with an active/NBA time loop. Unsupported HDL/options
  fail explicitly; default non-native `vcs` stays snapshot-based.
- No preinstalled C compiler was available. For verification, installed
  portable Zig 0.13.0 under the approved temporary directory (not the
  product). **Five native tests** verify genuine Windows PE/COFF artifacts
  and execution after HDL source deletion, scheduler/NBA behavior, and
  explicit rejection. Toolchain-dependent tests skip without a C compiler.
  Full suite: **111 tests passed** with `SVSTUDIO_CC` set to Zig.
- Feature matrix Missing → Partial; limitations documented in
  `docs/NATIVE_COMPILATION.md`. Installed Windows binaries were not rebuilt;
  the compiler is **not bundled**, so this is not yet no-toolchain-required
  installed native compilation. Full four-state kernel, event/hierarchy
  semantics, debugger/waves, native debug metadata, and VCS artifact parity
  are pending. Strict audit probe counts remain those of the preceding
  milestone (native compilation is covered by direct artifact tests, not a
  reference VCS differential run).
- Next: develop a full native four-state/scheduling backend shared with
  interactive DVE, support ports/hierarchy and real native debug data,
  bundle/toolchain-provision the installer, and compare with selected VCS
  release. Do not claim full native parity from this subset.

### 2026-12-06: on-demand HDL library source resolution

- Implemented PARTIAL `-y <directory>`, `-v <file>`, and ordered
  `+libext+.sv+.v` module lookup in `svstudio/cli.py` and `compiler.py`.
  Explicit source modules take precedence; missing dependencies are loaded
  recursively on demand, with unused directory files left unopened.
- Relative `-y`/`-v` paths in `-f` filelists resolve from that filelist.
  `vcs` snapshots store resolved library paths/suffixes for `simv` runtime
  re-elaboration. Invalid library locations and suffixes are diagnosed.
- Strengthened the old `library_cli` audit (formerly a no-op acceptance probe)
  to require an actual library-defined module, and added `-v` and `+libext`
  probes; all three MATCH. Current strict source audit: **35 MATCH,
  9 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across **45 probes** (strict exit 1
  expected for remaining product gaps). **106 source tests pass** including
  seven new CLI library regressions.
- Matrix Missing → Partial, with limits in `docs/LIBRARIES.md`. No config/map
  libraries, work libraries, encrypted sources, complete compilation-unit
  precedence or VCS differential evidence. Installed Windows binaries were
  not rebuilt; source-side evidence only.
- Next: expand library semantics and error handling, then test against a
  licensed VCS release when available; other queued language and DVE gaps
  remain. Regenerate root status after metadata changes.

### 2026-12-06: module-scoped user-defined integral types

- Implemented a PARTIAL enum/typedef/packed struct/packed union subset.
  Module-scoped integral typedef aliases and enum constants (explicit values
  and implicit increments); packed member layouts, reads/writes, nested member
  traversal, whole aggregate copy, and combinational field sensitivity.
- `struct_enum` audit changed REJECTED → MATCH; source audit now **32 MATCH,
  10 REJECTED, 1 UNVERIFIED_ACCEPTANCE** (43 probes). Strict exit 1 remains
  expected for the remaining gaps. Added 7 end-to-end regressions.
- Fixed a prior container-milestone lexer regression: assignment patterns
  (`'{...}`) now tokenize; full suite **99 tests passed**. Installed Windows
  binaries were not rebuilt or independently audited.
- Feature inventory changed Missing → Partial; limitations in
  `docs/USER_TYPES.md`. Not yet supported: unpacked/tagged aggregates, typed
  arrays/ports/routine arguments, procedural typed declarations, enum methods,
  enum assignment/cast restrictions, full assignment patterns, DVE type views.
- Next: broaden typing across ports/procedural scopes and arrays, implement
  enum methods and type checking, then add reference-VCS differential checks.
  Previously queued macro defaults/token pasting and other parity gaps remain.

### 2026-12-05: dynamic arrays, queues and associative arrays

- User selected containers ahead of the previously queued macro-default task.
- Added runtime storage in `svstudio/collections.py`, AST/parser support,
  elaboration, evaluation, assignment and procedural execution integration.
- Implemented one-dimensional integral-element dynamic allocation (`new[n]`,
  retaining/resizing with `new[n](old)`), value copies, indexing, size and delete.
- Implemented bounded/unbounded queues, insertion/deletion, push/pop at both
  ends, `$` indexing, concatenation, assignment patterns and queue read slices.
- Implemented associative integer-family/string/wildcard keys, value copying,
  exists/num/size/delete and ordered first/last/next/prev for typed keys.
  Missing reads do not insert; unknown keys do not write.
- Added local container/scalar declarations, foreach indices, for-loop
  declarations, basic string variables for key traversal, NBA capture and
  change-event/combinational sensitivity. Fixed the pre-existing increment AST
  literal (i++ previously added zero) and signed decimal formatting.
- Full conformance remains PARTIAL. `docs/ARRAYS.md` lists the supported syntax
  and gaps: multidimensional/arbitrary types, ports/routine array arguments,
  advanced methods, full lifetime/ref semantics, hierarchical containers,
  iteration under mutation, packed-element writes and native DVE array views.
  Dynamic allocations currently have an explicit 1,000,000-element ceiling.
- Verification: **92 tests passed**, including **13 new container regressions**.
  Counter: count=6 at time=72, 7 assertion passes, 0 failures.
- Strict source audit: **31 MATCH, 11 REJECTED, 1 UNVERIFIED_ACCEPTANCE** across
  43 probes; strict exit 1 is expected for remaining product gaps. Formerly
  rejected dynamic_array now MATCH; two added probes (queue_operations and
  associative_array) both MATCH. No mismatch/timeout/harness error.
- Feature inventory changed Missing → Partial; source and packaged evidence,
  native-dashboard inventory and root HTML are refreshed. Installed binaries
  remain older; rebuilding/upgrading them is still pending.
- Exact next work: complete array ports/routine arguments and hierarchical
  container lookup before claiming full support; add mutation/alias/lifetime
  regressions and multidimensional/type coverage. Macro defaults/token pasting
  remain queued, along with the other parity gaps. Regenerate status after
  each milestone; preserve historical installed-audit evidence.

### 2026-12-05: repository organization and live HTML status

- Root entry point: `STATUS.html`, generated from the authoritative feature
  matrix, this handoff and recorded probe evidence. Includes searchable feature
  tables, counts, weighted inventory scores, latest milestone and full handoff.
- `scripts/update_status.py` regenerates the page and synchronizes the packaged
  matrix. `--watch` refreshes saved metadata changes within one second; the HTML
  reloads every 30 seconds. `--check` detects stale output and now runs in CI.
  Feature statuses must still be updated honestly after implementation/testing.
- Folder layout documented in `docs/PROJECT_LAYOUT.md`, linked from README and
  HTML. Loose root VCD outputs moved to ignored `build/simulation-output/`.
  Existing build tools, release distributions and editable-install metadata
  retained in their appropriate locations.
- Workflow added to AGENTS.md and Makefile (`status`, `status-watch`).
- Verification: **79 tests passed**, including HTML escaping and stale-output
  detection when the handoff, feature matrix or probe evidence changes.
  `git diff --check` passed with only Windows line-ending notices.
- Development status watcher is intended for this session (maximum 24 hours);
  restart `python scripts/update_status.py --watch` in future sessions.
- Source-side directive work from the preceding milestone is included in the
  requested Git publication. Installed binaries still await rebuilding.
- Exact next implementation task remains macro default arguments, followed by
  token pasting/multiline calls; regenerate STATUS.html at each milestone.

### 2026-12-05 continuation: source-position-aware directive enforcement

- Implemented per-emitted-line directive metadata carried through lexer tokens
  to identifiers/ports and module timescales. Repeated includes retain distinct
  expansion state even when original file/line locations are identical.
- `default_nettype wire/tri/none` now controls scalar implicit nets in supported
  continuous-assignment destinations, module connections, primitive terminals
  and untyped ports. `none` produces source-located elaboration errors; unresolved
  bare RHS/procedural references under `none` are also diagnosed, with routine
  arguments and return variables recognized.
- `resetall` restores wire and clears current timescale for subsequent modules,
  preserving macros. Simulation selects the top module's captured timescale
  unless overridden on the command line. Mixed-instance timing remains missing.
- Active includes share state; inactive/commented directives do not alter it.
  Invalid directives and unsupported default net resolution types fail visibly.
  Separate input files retain the existing separate preprocessing-unit behavior.
- Preserved and used the pre-existing Parser default_nettype parameter change.
- Updated README, audit summary, dashboard source matrix and packaged fallback.
  Status stays partial and inventory scores stay unchanged: inline directives,
  complete ANSI/non-ANSI port-kind rules, implicit-net generate scoping,
  hierarchical name validation and other net resolution types remain incomplete.
  Other ignored directives do not gain semantics merely through `resetall`.
- Verification: **77 tests passed** (14 new frontend regressions); counter example
  printed count=6 at time=72, 7 assertion passes, 0 failures. `git diff --check`
  passed with only Windows line-ending notices.
- Installed binaries have not been rebuilt; this milestone is source-side.
  Historical probe JSON was not regenerated; new evidence is in
  `tests/test_frontend.py`. No background work is pending.
- Exact next task: continue step 9 with function-like macro default arguments,
  including empty/omitted actuals and source-located invalid-call regressions;
  then token pasting/multiline calls. Re-run the suite and counter, update both
  dashboard matrices and this handoff. Port/generate scope conformance and
  frozen dashboard audit execution remain follow-ups before installer rebuild.

### 2026-12-05 continuation: function-like macro correctness

- Fixed macro invocation offsets that discarded source following inline calls.
- Argument scanning now handles nested parentheses/brackets/braces and quoted
  commas/escapes; invalid/missing argument lists and arity are source-diagnosed.
- Function-like definitions require adjacent `(`; object macros with parenthesized
  bodies stay object-like. Formal substitution is simultaneous and preserves
  ordinary quoted strings.
- Dashboard source and bundled matrix notes updated; macro status remains partial
  and the existing inventory score is unchanged. That score is an inventory
  heuristic, not an overall VCS replication measurement.
- Verification: 63 tests passed, including an end-to-end nested macro simulation;
  counter example printed count=6 at time=72 with 7 assertion passes, 0 failures.
  `git diff --check` passed (only Windows line-ending notices).
- Next at that checkpoint (now implemented above for the supported subset):
  source-position-aware `default_nettype`/`resetall` state and elaboration.
- Still outstanding: macro defaults/token pasting/multiline invocations,
  dashboard frozen audit re-run support, installed rebuild, and deeper
  force/release conformance (variable release retention/RHS tracking/bit masks).
  Previous force/release probe passing does not establish complete semantics.

**VCS/DVE audit completed: full compatibility FAILS.** Read
`docs/VCS_DVE_AUDIT.md` before choosing the next implementation task.
The audit identified correctness bugs in accepted code, not just absent
advanced features. It supersedes the earlier implication that the passing
44-test suite established a sound simulation baseline.

### Post-audit fixes and live dashboard (2026-12-04, same session)

Implemented and regression-tested fixes for high-impact correctness defects
found by the audit (source-side; installed binaries not rebuilt):

- $fopen read modes no longer truncate existing files; invalid/missing opens return 0.
- Unknown/unsupported system tasks now produce diagnostics and nonzero exit.
- logic/reg defaults initialize to X; bit defaults to 0 and coerces X/Z to 0.
- Integer type widths fixed (byte/shortint/int/longint = 8/16/32/64).
- Separate declarators keep independent initializers.
- Unbased unsized literals ('0/'1/'x/'z) fill by context width.
- Unknown-condition ternary merges bitwise when branches agree.
- Signed >>> uses arithmetic shift for signed operands.
- Scheduler/lifecycle: #0 inactive region, $strobe postponed, final runs at close,
  $finish stops current block, NBA/event ordering corrected.
- Task body delays suspend when called as statements; output args copied back.
- posedge/negedge treat X/Z edges conservatively.
- $test$plusargs prefix matching fixed.
- Timescale multiplier applied (e.g. 10ns/1ps).
- Assertion pass-action syntax (assert(...) stmt;, assert(...) else ...) accepted.
- Minimal unpacked memory storage/read/write and $bits(memory) support added.
- UCLI script handling: run [N], quit/exit/finish, dumpfile/dumpvars subset;
  invalid commands and native VPD/FSDB/FST dump requests are diagnosed.
- Non-yielding-process statement-limit guard added (prevents forever-zero-time hangs).
- force/release implemented for variables, nets and bit/part selects; forced value
  overrides drivers until release (first newly added missing feature).
- Basic gate primitives (and/nand/or/nor/xor/xnor/not/buf) lowered to continuous
  assigns; constant continuous assigns no longer loop forever (second new feature).

Live native feature dashboard added:
- svstudio dashboard opens a Tk window (no browser/HTML).
- Inventory: docs/audit/feature_matrix.json (117 features in 5 areas).
- Weighted score: implemented 1.0, partial 0.5, broken 0.25, missing/no-op/unverified 0.
- Current self-assessment: **32.1% overall**; Compiler/HDL 30.7%, Runtime 75.0%,
  Verification 7.7%, CLI 57.1%, DVE GUI 17.6%. This is not certified conformance.
- Refresh re-reads evidence; "Re-run audit" reruns bounded probes in background;
  Export CSV writes the full matrix. Packaged fallback copies live in
  svstudio/resources and are included in wheel and Windows build.

Current targeted probe status after container implementation: **31 MATCH, 11 REJECTED, 1 UNVERIFIED_ACCEPTANCE, 0 MISMATCH, 0 TIMEOUT** (43 probes).
Remaining REJECTED items are missing major subsystems (packages/imports, interfaces,
classes/randomization, structs/enums, fork/join/process control,
covergroups/coverage DB/CLI, full SVA/disable iff, switch primitives/UDP, coverage/library/Xprop
CLI flags, DVE sessions, etc.). Full VCS/DVE parity is still not achieved.

Productization of the native desktop/CLI application on Windows is complete for
this milestone. **The standalone application is built, verified and installed
at `C:\Users\najam\AppData\Local\Programs\SVStudio`.**

Open a new PowerShell window and run `svstudio demo -gui=dve`, or launch
**SV Studio** from the Start Menu. Python and a source checkout are not required.

### Implemented

- Python event-driven simulator, four-state values, partial SystemVerilog,
  elaboration, basic assertions and VCD output.
- Resumable `Kernel.advance(until_fs, budget)` preserving pending events/NBA work.
- Native Tk desktop debugger: run/pause/time-step/restart, hierarchy, signal
  inspection, source listing, live waveforms and a small command console.
- Native VCD post-processing: selection, zoom, cursor; VCD reader preserves
  scopes, aliases, timescale and raw time ticks.
- CLI `-gui=dve` uses native desktop; legacy `gui.py` exporter is not on that path.
- Installed resource commands: `svstudio demo`, `svstudio examples <directory>`,
  `svstudio doctor [--desktop]`, `svstudio desktop`.
- Desktop welcome window opens design sources, VCD files or packaged counter demo.
- Wheel packages example sources and desktop/CLI entry points.
- PyInstaller distribution bundles Python/Tk with separate console and windowed
  executables. Frozen `vcs` generates `.cmd` launchers using the installed runtime.
- Inno Setup per-user installer: native wizard, PATH, Start Menu, Installed Apps,
  standard uninstaller. ZIP is the portable distribution.
- Release workflow builds and checks wheel, portable application and installer.

### Verification completed

- Compatibility audit: 41 targeted probes run against both source and installed
  runtime, with identical results: **1 match, 22 mismatches, 16 rejected
  features/commands, 1 timeout, 1 accepted-but-unverified tool switch**.
- Full available O-2018.09-SP2 help transcript inventoried: 278 option headings
  (130 unsupported, 121 treated only as user plusargs, 13 ignored, 13 partial,
  1 conflicting meaning). These are static classifications, not semantic tests.
- Probe evidence: `docs/audit/probe_results.json` and
  `docs/audit/installed_probe_results.json`; option inventory:
  `docs/audit/command_catalog.csv`.
- Critical newly reproduced defects include `$fopen(...,"r")` truncating its
  input, silent unknown system tasks, wrong type widths/defaults, task delays
  ignored, incorrect scheduler/lifecycle behavior and an uninterruptible
  non-yielding process. The file-open probe used disposable temporary data.
- The 44 existing tests were rerun during this audit and still pass despite
  these failures. Do not equate that result with compatibility.
- Audit-only changes: no simulator fixes or rebuilt installed binaries.

- 44 unit/integration tests passed on Windows, including real Tk debugger
  stepping/restart and packaged-example/export tests.
- Counter example: `count=6 at time=72`, 7 assertions passed, 0 failed.
- Wheel, source archive, PyInstaller bundle and native Inno Setup installer built.
- Native installer lifecycle passed: actual install, PATH registration,
  Start Menu shortcut, windowed executable startup, counter demo and uninstall.
- Wheel installed successfully in a clean external virtual environment;
  both `demo` and `doctor --desktop` passed outside the checkout.
- Portable standalone application copied to a temporary path with spaces,
  with Python removed from PATH: runtime/Tk checks, example export,
  `vcs.cmd` compilation, generated simulator execution and CLI help all passed.
- Normal per-user installation completed. `Get-Command` resolves `svstudio`,
  `vcs`, `simv`, and `dve` to the installed application directory.
- Installed `svstudio doctor --desktop` and `svstudio demo` passed from outside
  the repository using the registered PATH.
- `git diff --check` passed (only normal Windows line-ending notices).

### Verification commands for future changes

1. Standalone smoke test (passed; Windows environment-variable case handling
   in the harness was fixed). It copies the application outside the checkout,
   removes Python from PATH, checks Tk/resources, exports a project, compiles it
   and runs its generated launcher:

   ```powershell
   & "C:\Users\najam\AppData\Local\Programs\Python\Python312\python.exe" scripts\verify_distribution.py dist\SVStudio-0.1.0-windows-x64\SVStudio
   ```

2. Native installer lifecycle (passed). Reproduction command
   **requires an account without SV Studio installed**; the current user now
   has the real application installed. Do not uninstall the user's product
   merely to rerun this check. Run in CI/a clean account instead:

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\verify_installer.ps1 -Installer G:\Git\sv_studio\dist\SVStudio-0.1.0-windows-x64-setup.exe -TestRoot C:\Users\najam\AppData\Local\Temp\opencode
   ```

   This checks install, PATH, shortcut, actual windowed executable launch, demo
   and uninstall; it removes its test installation afterward.

3. Installed wheel verification environment:
   `C:\Users\najam\AppData\Local\Temp\opencode\svstudio-wheel-check`.
   Wheel verification passed using `-m svstudio demo`
   and `-m svstudio doctor --desktop` from outside the checkout.
4. Rebuild and upgrade the installed application after future runtime changes.
   Source edits alone do not change the installed binaries.

The original 44-test suite and distribution checks pass, but the compatibility
audit has many unresolved failures. Fix the audit findings with meaningful
regressions. Repeat the affected checks after changes.

Audit reproduction:

```powershell
python scripts/audit_compatibility.py --strict
python scripts/audit_compatibility.py --executable "$env:LOCALAPPDATA\Programs\SVStudio\svstudio.exe" --output docs/audit/installed_probe_results.json --strict
```

`--strict` returns nonzero for any non-matching probe. Without it the script
writes an audit report and exits zero even when incompatibilities are found.

## Built artifacts (ignored by Git)

- `dist/SVStudio-0.1.0-windows-x64-setup.exe` — native Windows installer.
- `dist/SVStudio-0.1.0-windows-x64.zip` — portable application.
- `dist/SVStudio-0.1.0-windows-x64/SVStudio/` — staged application.
- `dist/sv_studio-0.1.0-py3-none-any.whl` — Python wheel.
- `dist/sv_studio-0.1.0.tar.gz` — source distribution.

The installed product is confirmed in the normal per-user installation location.
Current release ZIP SHA256:
`AD47A1667B0E931C05662BD395FA3CFABD620AF9752A839CF96E856C34988FEA`.
Regenerate hashes after rebuilding; they are not permanent identifiers.

## Build and environment

- Repository: `G:\Git\sv_studio`; PowerShell on Windows.
- Python: `C:\Users\najam\AppData\Local\Programs\Python\Python312\python.exe`.
- Build environment: `build/packaging-env`.
- Inno Setup 6.7.4 compiler installed as a build tool at
  `G:\Git\sv_studio\build\inno-setup\ISCC.exe`.
- Inno installer was downloaded from the official GitHub release and its
  Authenticode signature validated before installation.
- Local PowerShell execution policy requires `-ExecutionPolicy Bypass` for
  these build/test scripts; no global policy change is needed.
- Rebuild:

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Python "C:\Users\najam\AppData\Local\Programs\Python\Python312\python.exe" -InnoCompiler "G:\Git\sv_studio\build\inno-setup\ISCC.exe"
  ```

- No background jobs are pending at this checkpoint.
- Optional full VCS PDF download stalled and was stopped. The audit uses the
  accessible full help transcript, indexed manual excerpts and public product
  references; full manuals and a licensed reference run remain outstanding.
- Preserve existing work; do not reset/clean the repo.
- Release binaries are ignored by Git. Preserve/rebuild `dist` when handing
  an installer to the user; the repository contains the build recipes.

## Major remaining product gaps

- Full DVE visual/interaction parity, source breakpoints/stepping, driver tracing,
  session persistence and scalable waveform rendering.
- Full UCLI/Tcl interpreter and real force/release behavior.
- Native compiled design executables: snapshots still retain source paths and
  re-elaborate. Packaging the runtime is not native compilation of designs.
- Native VPD/FSDB/FST databases.
- Full IEEE language/scheduling conformance, interfaces/classes/UVM,
  constrained randomization, advanced SVA, coverage, SDF/timing, DPI/PLI/VPI,
  low-power and performance/multicore capabilities.
- Detailed, versioned requirements extraction from full VCS/DVE manuals.

See `docs/VCS_PARITY.md` for research sources and baseline requirements,
`docs/INSTALL.md` for installation, and `AGENTS.md` for development direction.

## Exact next development steps

Steps 1-6 below were completed in the post-audit fix session; keep them for
traceability. Continue from step 7 for new feature work.

1. DONE: `$fopen` read mode no longer truncates input; read/write/append regressions.
2. DONE: unsupported system tasks diagnosed; runtime errors set exit status.
3. DONE: type widths/defaults/coercion and declarator/memory basics.
4. DONE: scheduling/lifecycle/task suspension/timescales and bounded execution.
5. PARTIAL: shared debugger commands remain; force/release now implemented.
6. DONE: audit matrix and live dashboard created; installed binaries not rebuilt.

Next missing features, one at a time (update the dashboard matrix after each):

7. DONE: force/release for variables, nets and selects.
8. DONE: basic gate primitives (and/nand/or/nor/xor/xnor/not/buf).
9. Parameterized/function-like macros and `default_nettype/`resetall directives
   (PARTIAL: macro argument correctness and wire/tri/none/resetall enforcement
   tested; next implement macro default arguments, then token pasting/multiline
   calls; full directive/port/generate semantics remain incomplete).
10. `enum` and packed `struct` declarations with typedef (AST + elaboration tests).
11. PARTIAL: dynamic arrays, queues and associative arrays now have runtime
    storage, core methods, copy/iteration/events and 13 regressions. Continue
    from the latest container milestone above for full conformance gaps.
12. Coverage counters with `-cm` instrumentation and a minimal coverage DB/URG.
13. DVE source breakpoints and shared debugger command layer, then session save/load.
14. Rebuild/upgrade the installed Windows binaries after the relevant checks pass.

Keep updating this handoff and the dashboard matrix at each milestone. Do not
erase failed audit evidence without recording which change and regression resolves it.

Keep updating this handoff at each milestone. Do not erase failed audit evidence
without recording which implementation change and regression resolves it.
