# VCS / DVE compatibility audit

Date: 2026-12-04. Audited version: SV Studio 0.1.0, current source checkout
and installed Windows application.

## Verdict

**FAIL — all VCS/DVE features are not supported.**

SV Studio is an installable, native-desktop early prototype. It is not yet a
VCS-compatible replacement or a DVE replica. There are substantial language,
runtime, debugging and CLI gaps, including incorrect results for accepted
SystemVerilog programs.

The existing tests pass (54 total after adding audit regressions). They cover a
limited subset and do **not** establish compatibility. Initial targeted probes
found the same incorrect outcomes in source and installed builds (1 match, 22
mismatches, 16 rejected, 1 timeout, 1 unverified acceptance). After the
source-side fixes in this session, the same probe suite now reports:

| Targeted probes (source, post-fix) | Count |
| --- | ---: |
| Matched the specific expectation | 50 |
| Rejected required syntax/commands or unsupported format | 7 |
| Accepted without implementing the requested tool option | 1 |
| Mismatch / timeout | 0 |
| Total | 58 |

The installed Windows binaries were **not rebuilt** during this session; they
still correspond to the earlier audit behavior until rebuilt/reinstalled.

These probes deliberately target weak/missing areas; this is **not a percentage
of product completeness**. No licensed reference VCS execution was available:
expected behavior comes from language semantics, public product documentation
and explicit debugger/error-reporting requirements. In particular, the
non-yielding-loop timeout tests debugger robustness, not a claim that every
VCS zero-time loop automatically terminates.

2026-12-05 container milestone: the formerly rejected `dynamic_array` probe now
matches after adding allocation, storage and method execution. Added independent
`queue_operations` and `associative_array` probes, both matching. Thirteen new
end-to-end regressions cover copies, resizing, queue bounds, associative
traversal, foreach, invalid operations, NBA capture and change events.
The full suite now has 92 passing tests. Strict audit still fails for the
11 rejected major features and one unverified option. Installed evidence
remains historical; no installed binary rebuild/reference-VCS execution occurred.

2026-12-06 source milestone: `struct_enum` now MATCH after adding a
module-scoped integral typedef/enum/packed struct/union subset. Seven new
end-to-end type regressions bring the source suite to 99 passing tests.
Current strict source audit: 32 MATCH, 10 REJECTED, 1 UNVERIFIED_ACCEPTANCE;
strict exit 1 remains expected. This does not update historical installed
binary evidence or establish complete type conformance.

2026-12-06 library milestone: strengthened `library_cli` to require actual
module resolution, and added `library_file_cli` and `library_extension_cli`.
All three MATCH. Source suite: 106 passing tests (7 library CLI regressions).
Strict source audit: 35 MATCH, 9 REJECTED, 1 UNVERIFIED_ACCEPTANCE (45
probes). No installed binary rebuild or licensed VCS differential run.

2026-12-06 native milestone: an opt-in checked two-state subset generates C,
links a native PE executable and COFF object, and runs without source/Python.
Five tests (including real Windows artifact inspection using a temporary Zig
toolchain) bring the full suite to 111 passing tests. This is not a VCS
reference comparison and does not change the 45 source audit probe counts.
The installed Windows release still lacks this backend and does not bundle
the compiler. See `docs/NATIVE_COMPILATION.md` for explicit limits.

2026-12-07 package milestone: constant-only package declarations, module and
file-local unit imports, and qualified constant references make `package_import`
MATCH. Current strict source audit: 36 MATCH, 8 REJECTED, 1
UNVERIFIED_ACCEPTANCE (45 probes). Full source suite: 118 tests passed.
Installed binaries were not rebuilt; package types/routines and full
compilation-unit semantics remain missing. See `docs/PACKAGES.md`.

2026-12-07 interface milestone: instance scopes now hold real signals and
processes; the `interface` audit probe moved REJECTED → MATCH. Current source
audit: 37 MATCH, 7 REJECTED, 1 UNVERIFIED_ACCEPTANCE (45 probes). Source suite:
121 passed. Modports, virtual interfaces and interface-typed module ports are
still unsupported; installed binaries not rebuilt. See `docs/INTERFACES.md`.

2026-12-07 class milestone: added real object handles, independent integral
fields, inheritance and virtual/nonvirtual method dispatch. A new
`class_handles_virtual` probe MATCH; `class_randomization` remains REJECTED
because constrained randomization is not implemented. Current source audit:
38 MATCH, 7 REJECTED, 1 UNVERIFIED_ACCEPTANCE (46 probes). Source suite:
129 tests passed. Installed binaries were not rebuilt. See `docs/CLASSES.md`.

2026-12-07 randomization milestone: a bounded exhaustive solver supports
small integral class `rand` fields, pure constraints, unsatisfiable outcomes,
inherited constraints and unconstrained `randc`. The existing
`class_randomization` probe now MATCH. Current source audit: 39 MATCH,
6 REJECTED, 1 UNVERIFIED_ACCEPTANCE (46 probes). Full source suite:
134 tests passed. No licensed VCS differential run or installed binary
rebuild; solver limits are in `docs/RANDOMIZATION.md`.

2026-12-07 UVM test-phase milestone: a built-in minimal `uvm_pkg` recognizes
test classes, `run_test`, build/connect callbacks and an objection-held timed
run phase. `uvm_test_phases` MATCH; current source audit: 40 MATCH, 6 REJECTED,
1 UNVERIFIED_ACCEPTANCE (47 probes). Full suite: 139 passed with external
Zig configured. This is not a factory, component-tree
or complete UVM library implementation; installed build not rebuilt. See
`docs/UVM.md`.

2026-12-07 fork milestone: real kernel process groups now implement
`join`, `join_any` and `join_none`; the original fork audit was strengthened
to verify concurrent time, and two more timing probes were added. All three
MATCH. Current source audit: 43 MATCH, 5 REJECTED, 1
UNVERIFIED_ACCEPTANCE (49 probes). `wait fork`, `disable fork` and full
scheduling semantics remain missing. Source suite: 144 passed with external
Zig configured. See `docs/FORK_JOIN.md`.

2026-12-07 synchronization milestone: named events, bounded/unbounded
integral mailboxes and counting semaphores have real runtime wakeups.
`named_event`, `mailbox_blocking` and `semaphore_blocking` MATCH.
Current source audit: 46 MATCH, 5 REJECTED, 1 UNVERIFIED_ACCEPTANCE
(52 probes). Source suite: 150 passed with external Zig configured.
Full event/handle/scheduling semantics remain missing.
See `docs/SYNCHRONIZATION.md`.

2026-12-08 program/reactive scheduling milestone: program initial processes
are deferred until after design NBA; reactive edge wake-ups and re-inactive/
re-NBA queues have targeted tests. `program_reactive_nba` and
`program_reactive_event` MATCH; `clocking_block` remains REJECTED with an
explicit diagnostic. Current source audit: 48 MATCH, 6 REJECTED,
1 UNVERIFIED_ACCEPTANCE (55 probes). Source suite: 154 passed with external
Zig configured. Full IEEE regions/clocking remain
missing; see `docs/SCHEDULING.md`.

2026-12-08 specify timing-check milestone: `$setup` and `$hold` on local
signals with constant limits produce source-located, nonfatal violation
warnings. `timing_setup` and `timing_hold` MATCH; `specify_path` is still
REJECTED. Current source audit: 50 MATCH, 7 REJECTED,
1 UNVERIFIED_ACCEPTANCE (58 probes). Source suite: 159 passed with external
Zig configured. SDF annotation, path delays, pulse
control and the rest of the timing checks remain missing; see
`docs/TIMING.md`.

### Reproducible evidence

- [`audit/probe_results.json`](audit/probe_results.json): sources, arguments,
  expectations, exit codes, stdout/stderr and relevant file contents.
- [`audit/installed_probe_results.json`](audit/installed_probe_results.json):
  the same probes against the installed standalone executable.
- [`audit/command_catalog.csv`](audit/command_catalog.csv): 278 documented
  option headings, classified against the current parser.
- `scripts/audit_compatibility.py`: bounded subprocesses and temporary inputs.
- `scripts/audit_command_catalog.py`: regenerates the option inventory from
  the plain-text public help transcript.

Initial audit captured failing behavior only. This follow-up session fixed the
reproducible source-side correctness defects listed above and added regressions;
the probe JSON files were regenerated. The installed Windows binaries have not
been rebuilt/reinstalled, so installed behavior may lag source until rebuilt.

## Reference basis and limits

| ID | Reference | Used for |
| --- | --- | --- |
| R1 | [VCS-MX O-2018.09-SP2 help transcript](https://sopho-help-info.readthedocs.io/en/latest/vcs-help/index.html), build date 2019-02-28 | Full accessible compile/runtime option list, VPD utilities and environment variables. Third-party transcript; not a current-release completeness claim. |
| R2 | [VCS/VCSi User Guide, Y-2006.06-SP2, March 2008](https://users.ece.utexas.edu/~patt/10s.382N/handouts/vcs.pdf) | Search-indexed excerpts: compilation/native executables, basic options pp. 1-14 onward, UCLI chapter 8, legacy CLI chapter 9. Not a complete manual review. |
| R3 | [Discovery Visual Environment User Guide, 2005.06, August 2005](https://manuals.plus/m/50e9e3b01cf4fd7979dddbc4cf03612c4478944887755a4620eb7b81c24efc03.pdf), [indexed text mirror](https://studylib.net/doc/8252633/dve-user-guide) | Indexed excerpts: sessions pp. 2-26–27; breakpoints pp. 3-56–61; drivers/loads and memory pp. 3-62–65; waveform/list comparison chapter 6; schematics/X tracing chapter 7. Direct HTML access failed; full manual not reviewed. |
| R4 | [Synopsys VCS product page](https://www.synopsys.com/verification/simulation/vcs.html) and [datasheet](https://www.synopsys.com/content/dam/synopsys/verification/datasheets/vcs-datasheet.pdf) | Current feature families: constraint solver, coverage, native low power, Xprop, parallelism, save/restore, DTL, DPO, ICO and integrations. Product page/search-indexed datasheet evidence, not detailed command semantics. |
| R5 | [IEEE 1800-2023](https://standards.ieee.org/ieee/1800/7743), [Accellera standards access](https://www.accellera.org/downloads/ieee) | SystemVerilog conformance reference. Full clause-by-clause conformance remains unaudited. |

A target VCS/DVE release is still unspecified. Historical DVE and VCS manuals
must not be conflated with current Verdi capabilities. This audit covers major
documented feature families and every option heading in R1, not every feature
of every VCS edition/release. Vendor integrations and optional products need
separate, versioned acceptance criteria.

## Critical correctness findings

All rows marked **probe** are reproduced in both runtimes. Static findings are
identified separately.

| ID / priority | Finding | Evidence and observed behavior |
| --- | --- | --- |
| A01 / P0 | Read-only file open destroys input | **Probe** `fopen_read_preserves_input`: `$fopen("input.txt","r")` truncates `KEEP_INPUT_CONTENT` to empty. `system_tasks.py:203–211` chooses only append or write mode. Probe input was a disposable temporary file. |
| A02 / P0 | Silent unsupported system tasks | **Probes** `unsupported_system_task_diagnostic`, `missing_memory_file_diagnostic`: no diagnostic, exit 0. `system_tasks.py:317` defaults every unknown task to zero; this also masks unimplemented dump/SDF/memory tasks. |
| A03 / P0 | Incorrect type initialization and widths | **Probes** `uninitialized_logic` produces `0`, not `x`; module-level byte/shortint/int/longint all report width 1; `bit` retains X. `signals.py:35`, `elaboration.py:create_signals`. |
| A04 / P0 | Accepted memory/initializer declarations lose meaning | **Probes** 4×8-bit memory reports 8 bits, not 32; `a=1,b=2` initializes both to 2. `parser.py:305–319` stores one initializer/array range; elaboration does not allocate unpacked memory. |
| A05 / P0 | Scheduling and lifecycle are incorrect | **Probes** `final` executes before timed initial output; code after `$finish` still executes; `$strobe` observes pre-NBA value; `#0` runs after NBA. See `statements.py:252–276`, `kernel.py:235–276`, `system_tasks.py:223–277`. |
| A06 / P0 | Timing is discarded | **Probes** task `#5` prints time 0; `` `timescale 10ns/1ps `` produces a transition at VCD tick 1000 instead of 10000. `expressions.py:237` consumes task suspension objects without scheduling them; elaboration drops scale multipliers. |
| A07 / P0 | Pause/budget cannot bound a non-yielding process | **Probe** `initial forever begin end` exceeds the five-second process timeout. `execute_stmt` does not yield within such loops; `advance` budgets callbacks rather than statements. The GUI shares this execution thread, so responsiveness is not assured. |
| A08 / P1 | Four-state/value semantics are incomplete | **Probes** `'1` becomes `00000001`, not all ones; unknown-condition ternary fails bitwise merge; arithmetic right shift zero-fills; X→1 does not trigger posedge. `logic.py:66–68`, `expressions.py:135–141,169`, `kernel.py:EventWait`. |
| A09 / P1 | UCLI accepts scripts but does not execute them | **Probes** `run 1; quit` still prints time-11 output; invalid Tcl command succeeds without error. `-ucli` is ignored; `apply_ucli_script` only extracts dumpfile via regex. |
| A10 / P1 | Waveform format substitution | **Probe** `-vpd trace.vpd` writes textual VCD, not a native VPD database. `apply_ucli_script` also changes VPD/FST/FSDB suffixes to `.vcd`. DVE rejects native binary formats. |
| A11 / P1 | Assertion coverage/support overstatement | **Current probes** immediate pass/else action and a narrow `disable iff` clocked case match. **Static:** `assertions.py` maintains only one pending consequent and samples after clock events rather than in the IEEE preponed region; overlapping attempts and full SVA remain missing. See `docs/SVA_SAMPLING.md`. |
| A12 / P1 | Tool options silently become application plusargs | **Probe** `+notimingcheck` is accepted but no timing-check control exists. **Static:** unrecognized `+...` switches enter `CliConfig.plusargs`, including `+ntb_random_seed=...` and many dump controls. |
| A13 / P1 | CLI option meaning conflicts | **Static:** VCS `-P` means PLI table, but here means parameter assignment; `-f` and `-F` are identical; legacy runtime `-s` is parsed as a top-module option needing an argument. R1/R2 versus `cli.py:parse_options`. |
| A14 / P1 | Post-processing does not preserve writer hierarchy/precision | **Static:** `vcd.py:24–29` emits a synthetic `top` and flattens names; time is truncated to 1 ps at line 49. The newer VCD reader cannot recover information the writer discarded. |
| A15 / P1 | Runtime failure exit status is unreliable | **Static:** `Process.step` catches failures and `Kernel.report_error` records them without setting a nonzero exit status; batch `--assert-exit` only addresses assertion failures. |
| A16 / P2 | Native desktop is not a DVE UI replica | **Current:** DVE-style classic-gray native Tk layout now has the nine Appendix A menus, two compact icon toolbars, Hierarchy/Variables panes, Source/Wave/Schematic/Assertions/List tabs, Log/History console, dialogs and context menus, plus bounded schematic/probe view and conservative assign-based driver/load tracing. Memory window, full X-cause tracing, DVE Tcl APIs, dockable targeted views/preferences, VPD/FSDB and exact visual/pixel parity remain missing. See `desktop.py` and `docs/DVE_UI_REFERENCE.md`. |

P0 = fix before relying on simulation results or debugger responsiveness.
P1 = fundamental compatibility blocker. P2 = missing workflow/UI capabilities.

## Feature matrix

Status meanings:

- **Partial**: some functionality exists, but not complete compatible behavior.
- **Broken**: accepted behavior demonstrably violates the required semantics.
- **Missing**: no implementation found or required syntax rejected.
- **No-op/conflict**: accepted option is ignored or means something different.
- **Unverified**: requires specifications/reference execution not obtained.

### Compiler, HDL and runtime — R1, R2, R5

| Feature | Status | Evidence |
| --- | --- | --- |
| Lexing, source locations and syntax diagnostics | Partial | `lexer.py`, `diagnostics.py`; fork syntax now parses with source-located errors; broader syntax diagnostics incomplete |
| Macros, includes and conditional compilation | Partial | 2026-12-05: source-position-aware default_nettype wire/tri/none enforcement and resetall nettype/timescale reset, including include/conditional regressions. Other default net types rejected; per-source units, inline directives, full port/generate scope rules and `line remain incomplete |
| Filelists and nested lists | Partial | `cli.py:_read_filelist`; whole-line tokenization and merged `-f`/`-F` semantics |
| Modules, ports, parameters and hierarchy | Partial | `elaboration.py`; existing counter regression |
| Multiple root modules and config/library binding | Missing/partial | `select_top` picks one candidate; no config/library resolver |
| Library directories/files (`-y`, `-v`, `+libext`) | Partial | On-demand recursive resolution; 3 matching probes and 7 CLI regressions. See `docs/LIBRARIES.md` for unsupported library semantics |
| Native C/object/executable generation | Missing | JSON source/options snapshots and Python/frozen-runtime launchers |
| Incremental/partition/distributed compilation | Partial | Opt-in native object reuse and per-process object partitioning; no HDL front-end cache or distributed workers |
| Four-state defaults and two-state coercion | Broken | A03 |
| Integer types, real/shortreal/realtime | Broken/partial | A03; reals stored as vectors; `$realtime` returns integer time |
| Signedness, expression sizing and arithmetic | Broken/partial | A08; evaluator does not preserve all context/signed semantics |
| Packed vectors and selects | Partial | `logic.py`, `expressions.py`; declaration bounds/sizing not established as LRM-compliant |
| Static unpacked/multidimensional arrays | Broken/missing | A04; parsed dimension does not become storage |
| Dynamic/associative arrays and queues | Partial | 2026-12-05: allocation/copy/indexing, queue operations, integer/string associative keys/traversal, foreach and change events; 3 audit probes match, 13 runtime regressions. See `docs/ARRAYS.md` for remaining gaps |
| Structs, unions, enums and typedefs | Partial | `struct_enum` probe MATCH; module-scoped integral typedefs, enums and packed aggregates; remaining limitations in `docs/USER_TYPES.md` |
| Strings and string methods | Missing/partial | Literal byte vectors; no full SV string datatype/method system |
| Packages, imports and compilation-unit semantics | Partial | `package_import` MATCH; constant-only packages and file-local imports; no package types/routines or complete unit semantics |
| Interfaces, modports, virtual interfaces | Partial | `interface` MATCH for hierarchical instances and signals; modports, virtual interfaces and interface-typed module ports missing |
| Classes/inheritance/polymorphism | Partial | `class_handles_virtual` and narrow `class_randomization` MATCH; major class semantics and UVM still missing |
| Constraints/rand/randc/randomize | Partial | Bounded finite solver, seeded `rand`, unconstrained small `randc`; no general constraint language or IEEE/VCS solver parity |
| UVM libraries and methodology support | Partial | `uvm_test_phases` MATCH: built-in named test selection, build/connect/run and objections; no full UVM library, factory overrides, component tree, TLM or sequences |
| Tasks/functions, lifetime and argument directions | Partial/broken | Basic routines exist; task delays lost; no complete automatic/static/ref semantics |
| Sequential blocks/if/case/loops | Partial | Existing tests; A07; no full unique/priority semantics |
| Fork/join/join_any/join_none and process control | Partial | Three timing-sensitive fork probes MATCH using actual process groups; `wait fork`, `disable fork` and full process control missing |
| Named events/mailboxes/semaphores | Partial | Three timing probes MATCH using event wakeups, blocking bounded mailbox and counting semaphore; aliases, typed payloads and full scheduling remain missing |
| Initial/always/always_comb/always_ff/always_latch/final | Partial/broken | A05; process keywords do not establish all scheduling/driver rules |
| Blocking/NBA scheduling | Partial/broken | Basic NBA probe passes; zero-delay regions fail |
| Full IEEE scheduling regions and clocking blocks/programs | Partial | Two program reactive-order probes MATCH; clocking block REJECTED, observed/preponed and full region semantics missing |
| Edge events and event expressions | Partial/broken | A08; `build_triggers` reduces expressions to signal listeners |
| Timeunit/timeprecision/mixed timescales/fractional delay | Missing/broken | A06; global string units, multiplier loss, no per-instance precision |
| Gate/switch primitives and UDPs | Missing | `gate_primitive`; no primitive/UDP elaboration |
| Net strengths, charge storage and resolution varieties | Partial/missing | Basic four-state resolve only; no full strength/trireg model |
| Specify/timing checks/SDF/pulse/inertial/transport controls | Partial | Narrow `$setup`/`$hold` violation monitors MATCH; specify path probe REJECTED; no SDF or pulse model, known unsupported options rejected |
| Force/release/deassign | Missing | `force_release`; `Signal.force` is an initialization setter, not persistent force semantics |
| Finish/stop/final lifecycle | Broken | A05; `$stop` is also treated as termination |
| System tasks/functions and file I/O | Partial/broken | A01/A02; `$typename` grouped with width-returning functions; incomplete read/format support |
| Memory read/write tasks | Missing | `$readmemh` silently ignored; memory storage absent |
| Plusarg querying/seeding | Partial/broken | Prefix matching probe fails; VCS random-seed switch treated as plusarg |
| Save/restore/checkpoint/reseed | Partial | `-seed`/`+ntb_random_seed=` and `$srandom` reseed RNG. `--save-state`/`--restore-state` write and verify deterministic replay checkpoints (observable values, forced values, time and RNG) with an embedded snapshot, then continue; no suspended-process state or VCS file compatibility. `$save`/`$restore`/`$checkpoint`/`$incsave`/`$reseed` remain diagnosed. See `docs/SAVE_RESTORE.md`. |
| PLI/ACC/VPI/DPI/DirectC | Partial | Module-local DPI-C imported `int` input/return and `void` calls use real shared libraries via `-sv_lib` in the source kernel, including snapshots. PLI/ACC/VPI/DirectC, DPI exports, other types and full native ABI missing. See `docs/FOREIGN_INTERFACES.md`. |
| VHDL/mixed HDL/SystemC/AMS | Partial | Strict VHDL entity/architecture concurrent-logic subset executes through the four-state kernel; mixed SV/VHDL instance and snapshot tested. Processes/full VHDL, SystemC and AMS missing. See `docs/VHDL_MIXED.md`. |
| Encrypted/protected IP | Partial | Project-owned key RSA/AES-CBC v1-shaped envelope decrypts and compiles in the source kernel; no authenticated payload, rights/license enforcement, vendor IP or VCS interoperability. See `docs/PROTECTED_IP.md`. |
| Race detection/lint controls/profiling | Missing | No dedicated analysis engines/reports |

### Verification and advanced simulation — R1, R4, R5

| Feature | Status | Evidence |
| --- | --- | --- |
| Immediate assertions | Partial/broken | Simple expressions exist; action-block syntax probes rejected |
| Concurrent SVA/sequences/properties | Partial/broken | Minimal operators only; A11 |
| Sampled value functions, assertion attempts, vacuity controls | Missing/partial | No proper sampling history/attempt model; `-assert` ignored |
| Code coverage: line/branch/condition/toggle/FSM | Partial | `coverage_cli` now verifies real procedural line and signal toggle counts in a JSON database; branch/condition/FSM and VCS VDB remain missing. See `docs/COVERAGE.md`. |
| Functional coverage: covergroups/bins/crosses | Partial | `covergroup` probe now checks explicit-bin and two-point cross hit counts in source-kernel JSON. Automatic/transition/ignore bins and VCS VDB remain missing. See `docs/FUNCTIONAL_COVERAGE.md`. |
| Coverage merge/exclusions/URG/planning/closure | Partial | `svstudio coverage-merge` sums compatible JSON line/toggle runs; exclusions, VCS VDB/URG, planning and closure remain missing. See `docs/COVERAGE.md`. |
| Coverage / library / Xprop CLI flags | Partial | Bounded `-cm line+tgl` and `-xprop` handlers are implemented; `cond`/`branch`/`FSM`/`assert` coverage modes are rejected, and there is no VCS coverage DB/library management, `-xprop` config files or native Xprop. See `docs/COVERAGE.md` and `docs/ADVANCED_RUNTIME.md`. |
| PSL/OVL/OpenVera compatibility | Missing/unverified | No dedicated engines; `-ntb` ignored |
| Xprop and race-elimination modes | Partial | `-xprop[=tmerge|xmerge|vmerge]` merges unknown-condition blocking-assignment branches in a checked shadow-state subset without speculative side effects; unsupported branches fail before mutation. No case/edge/net/array/race-region modes and no native backend. See `docs/ADVANCED_RUNTIME.md`. |
| UPF/native low-power simulation | Partial | `--upf` strictly interprets a bounded `create_power_domain` / `set_domain_supply_net` subset bound to existing instances/signals, forcing controlled signals to X on known supply-off and releasing monitor forces on power-on; snapshots retain paths and GUI/native reject it. No IEEE 1801 UPF library/scopes, supply networks, isolation, retention, level shifters, power-state tables or VCS interoperability. See `docs/LOW_POWER.md`. |
| Multicore/FGP/HyperSim-equivalent execution | Partial | `--partitions N` deterministic partitioned scheduler (source kernel, batches only). Processes are assigned round-robin to partitions serviced in fixed index order at each time step, sharing one global time wheel, signal set and RNG. Deterministic for a fixed count and seed; single-threaded, not true parallelism, not race-free, no VCS/HyperSim performance or equivalence evidence. See `docs/PARTITIONED_SIMULATION.md`. |
| Dynamic test loading/reconfiguration/precompiled IP | Missing | No loadable compiled design/test infrastructure |
| Save/restore / DPO / ICO optimizations | Partial | Deterministic replay checkpoints verify state before continuing; not VCS state checkpointing and no process serialization. No DPO/ICO optimization passes; native partitions are build-only caches. See `docs/SAVE_RESTORE.md` and `docs/PERFORMANCE.md`. |
| SDC-aware simulation | Partial | `--sdc` strictly parses `create_clock` `get_ports`/`get_nets` constraints, binds scalar signals, checks observed known 0->1 periods with source-located reports and records constraints in snapshots. No Tcl, generated clocks, exceptions or static timing. See `docs/ADVANCED_RUNTIME.md`. |
| Verdi/VIP/VC Formal/ZeBu integrations | Missing | No integration APIs or interoperability tests |
| Commercial-scale performance/capacity parity | Unverified | Correctness-gated source-kernel microbenchmarks now record NBA/hierarchy/fanout timing and separate traced-Python memory at two small configurations. No commercial corpus, RSS or VCS reference runs. See `docs/PERFORMANCE.md`. |

### DVE GUI and debug — R2, R3

| Feature | Status | Evidence |
| --- | --- | --- |
| Native application launch | Partial | Real Tk windows and packaged runtime with DVE-style classic-gray desktop chrome; not full DVE interface parity |
| DVE menu/toolbar/keybinding/layout parity | Partial | Nine menus in Appendix A order, two compact pixel-icon toolbars, Hierarchy/Variables/Source/Wave/Schematic/Assertions/List panes, console tabs and status bar shaped from the supplied DVE screenshots; no dockable views, exact themes/icons, full keymap or complete menu command set |
| Docking, multiple linked views and persistent preferences | Partial | Linked hierarchy/variables/source/wave views, child VCD windows, JSON sessions restore window geometry and active view and save current wave view; docking, drag/drop and comprehensive preferences missing |
| Interactive simulation control | Partial | Run/pause/time-step/restart; A07 robustness issue |
| Absolute/relative time controls with units | Partial | Integer design-unit stepping only |
| Source-level step/next/finish/call-stack navigation | Partial | Native Tk debugger Step Source/F11 pauses before the next procedural AST statement and highlights its line; next/finish and call stack missing. See `docs/DEBUG_BREAKPOINTS.md`. |
| Line/signal/time/task/assertion/conditional breakpoints | Partial | Native debugger line, signal-change and time breakpoints pause/resume the kernel; task/assertion/conditional breakpoints missing. See `docs/DEBUG_BREAKPOINTS.md`. |
| Hierarchy browser and signal/object list | Partial | Hierarchy tree with module type column, filter, context menu and Search for Signals/Instances dialog; Variables pane shows formatted values and widths; List tab shows live recorded rows. No full DVE object categories, regex/type filters or memory editor |
| Source view with active line, search and annotations | Partial | Line-number gutter, clickable breakpoints, paused statement line highlight, syntax coloring and source context menu; no full search/cross-navigation or call stack |
| Interactive expression evaluation/watch lists | Missing/partial | `get` resolves a signal path only; virtual wave expressions are recorded-history waveforms, not an interactive expression evaluator |
| Deposit/force/release controls | Partial | Console and Force/Deposit/Release dialogs/context menus drive live kernel variables/signals; no full VCS force timing/strength. See `docs/DVE_CONTROLS.md`. |
| Native DVE Tcl command language/session scripts | Partial | Tcl-list-style arguments and bounded source scripts for native commands; no Tcl evaluation or DVE Tcl APIs; `dve -session` still rejected. See `docs/DVE_CONTROLS.md`. |
| Save/load session/layout/signal groups | Partial | Native JSON persists groups, watches, waves, zoom, view/scope, geometry and breakpoints, not DVE files or simulator state. See `docs/DVE_CONTROLS.md`. |
| Basic live waveform drawing | Partial | Black DVE-style canvas with green scalar traces, gray/cyan buses and red X/Z regions, Name/Value wave table and Group1/New Group rows; redraws selected history; no VPD or complete waveform tooling |
| Post-process waveform zoom/scroll/cursor | Partial | DVE-style VCD viewer with menus/toolbars, Signals Name/Value tree, black canvas traces, zoom/fit, cursor, markers and value history; not equivalent to full live-view/DVE tooling |
| Multiple markers/deltas/edge search/value search | Partial | Native live and VCD windows have A/B markers, signed delta, forward edge/value searches; no glitch/expression search and live same-tick changes collapse. See `docs/WAVE_CONTROLS.md`. |
| Radix, signed/enum/ASCII/analog display controls | Partial | Integral binary/hex/octal/unsigned/signed with X/Z preservation; enum-name, ASCII and analog/real plotting missing. See `docs/WAVE_CONTROLS.md`. |
| X/Z rendering fidelity and delta/glitch views | Broken/partial | Scalar Z drawn as low; same-timestamp history collapsed; no glitch view |
| Bus expansion/virtual signals/expressions | Partial | Live native debugger has bus expansion, bit slices and named virtual boolean/compare expressions over recorded history with Set Bus/Set Expressions dialogs; no DVE expression language, no VCD-viewer expressions, no transactions/analog. See `docs/WAVE_CONTROLS.md`. |
| Waveform grouping/reordering/save lists | Partial | Named signal groups with Signal Groups/Create Group dialogs, wave table grouping and native JSON persistence; no drag reordering or DVE interchange format |
| Waveform comparisons and difference reports | Partial | Native VCD-only compare engine reports sampled value/width/missing-signal differences (`svstudio wave-compare`, debugger Compare... dialog and VCD viewer Compare...). Not VCS VPD compare, no FSDB/FST/analog/transaction compare, no tolerance/rename mapping/diff overlay. See `docs/WAVE_COMPARE.md`. |
| VPD native read/write/live database tracking | Missing | A10. `-vpd` is only a limited alias/path in some flows; no native VPD reader/writer/live database tracking. |
| FSDB/FST database interoperability | Missing | Explicitly rejected; no readers/writers/conversion interop. |
| Full VCD read/write and hierarchy round trip | Partial | Writer preserves ordinary dotted scopes and integer femtosecond timestamps; tested through simulator and reader. Full escaped scope/range/type/alias writer fidelity remains unverified. |
| Scalable trace loading/indexing/streaming | Missing/unverified | Reader tokenizes line-by-line but retains all transitions; no index/lazy loading and draws all selected segments. |
| List/value history window | Partial | Live List tab shows selected signals' recorded transitions; VCD viewer Value history retains same-tick records in a styled table. No pagination, editing, linked cursor or DVE list-window parity. |
| Memory/MDA window/editor | Missing | No memory storage/view model |
| Design/path schematics and fanin/fanout | Missing | No connectivity renderer |
| Drivers/loads tracing and X-cause tracing | Missing | No tracing engine/UI |
| Assertion browser/attempt trace/coverage views | Missing | Only text messages and counters |
| Testbench object/process/thread debugging | Missing | No class model or process inspector |
| Multiple design/database comparisons | Missing | One design/database per window flow |
| Source edit/recompile/project management workflow | Partial | Welcome dialog opens files; no integrated edit/build project workflow |
| Help/documentation/preferences integration | Missing/partial | CLI help and external Markdown only |

2026-12-21 replay checkpoint milestone: `--save-state` records observable
signal/forced/RNG state and an embedded snapshot at a quiescent time boundary;
`--restore-state` deterministically replays to that time, verifies values and
RNG state, then continues. This is not VCS state checkpointing: suspended
process state is not serialized, `$save`/`$restore`/`$checkpoint` remain
diagnosed, and DPO/ICO optimizations are not implemented. Full-suite evidence
after this addition is 241 tests run, 5 skipped. See `docs/SAVE_RESTORE.md`.

2026-12-22 low-power milestone: `--upf` strictly parses a bounded UPF-inspired
power-domain collapse/restore subset with source-located diagnostics, snapshot
persistence and seven focused regressions. Full-suite evidence is 248 tests run,
5 skipped; a rebuilt portable Windows distribution (SHA256
`064E2C9125E2CE6762F3267799410BE9243F19EF629FCF2D737F3B7166FA0874`) passed a
frozen smoke test outside the checkout with Python removed from PATH. This is
not IEEE 1801 or VCS native low-power parity; isolation, retention, level
shifters, power-state tables and supply networks remain missing. No setup
executable was built (ISCC.exe unavailable). See `docs/LOW_POWER.md`.

2026-12-21 bounded advanced-runtime milestone: `-xprop` now implements a
checked conditional X-propagation subset over shadow state; ambiguous
unsupported branches fail before mutating real signals. `--sdc` now strictly
interprets a `create_clock` subset and checks observed known clock periods with
source-located diagnostics. Full-suite evidence is 236 tests run, 5 skipped.
These changes do not establish VCS Xprop/race/SDC parity, nor do they implement
UPF, multicore/HyperSim, simulation-state save/restore/DPO/ICO, vendor
integrations or commercial-scale capacity. See `docs/ADVANCED_RUNTIME.md`.

## CLI inventory result

R1 contains **278 option headings** across compile-time, runtime, VPD and
conversion sections; repeated options in different sections count separately.
Subargument combinations and aliases inside a heading are not separate rows.

| Current handling | Headings |
| --- | ---: |
| No option handler | 130 |
| Stored as ordinary user plusargs, not implemented tool controls | 121 |
| Ignored bare flag | 13 |
| Partial implementation | 13 |
| Conflicting meaning (`-P`) | 1 |

This is a static parser inventory, **not** 278 executed compatibility tests.
No row is certified fully VCS-compatible. A partially supported heading may
include unsupported aliases/suboptions. See the CSV for each signature.

Additional findings outside those headings:

- Missing utility/workflow entry points: `vlogan`, `vhdlan`, `urg`, `vcd2vpd`,
  `vpd2vcd`, and release-specific supporting tools.
- `SNPS_SIM_DEFAULT_GUI`, `VC_HOME`, `VCS_HOME`, `VCS_LOG`, `VCS_CC`, and similar
  product environment variables have no compatible handling. OS `PATH`
  installation is implemented, but is not equivalent to these tool variables.
- Help text still suggests `dve -vpd` although native VPD loading is unavailable.
- The `-assert`/`-diag` ignored-token approach does not consume their real
  argument grammar; following arguments can become source-file names.
- GUI logs go to an internal StringIO console rather than the CLI log stream.
- No-op license flags do not constitute licensing-behavior compatibility.

## Current milestone: bounded utility, debugger and waveform additions

Seven previously missing matrix rows were implemented as bounded **Partial**
subsets and three remain honestly **Missing**:

- **Memory/MDA inspection (partial):** native static memory arrays are listed
  and edited by cell through the hidden Memory tab and console
  (`memory list|show|get|set`), with width-checked literals including negative
  signed decimals. Dynamic/associative/multi-dimensional memories and struct
  MDA fields are not implemented.
- **Process/thread and class object debugging (partial):** kernel coroutine
  processes expose ID/name/scope/wait/location/step count in the Threads view;
  reachable class objects from module scopes and suspended process locals are
  browsed and scalar fields edited in the Objects view. No call stacks, thread
  IDs or UVM object semantics.
- **DVE session startup (partial):** `dve -session FILE` validates bounded
  native JSON sessions or restricted Tcl-list console scripts. With a VCD and
  JSON session it applies representable waves/zoom/radices; scripts are not
  executed and no GUI opens without a waveform. Full Tcl evaluation and
  simulation-state restore are not implemented.
- **Utilities (partial):** `vlogan` emits an `svstudio-analysis-v1` JSON
  analysis summary (no VCS work library); `urg` renders native text/JSON
  coverage reports from `svstudio-coverage-v1` JSON (no VDB/URG HTML);
  `vcd2vpd` and `vpd2vcd` intentionally exit 2 as unsupported. See
  `docs/UTILITIES.md`.
- **Environment variables (partial):** `VCS_HOME`/`VC_HOME` are reported by
  `doctor`, `VCS_LOG` and `VCS_CC` supply bounded defaults, and
  `SNPS_SIM_DEFAULT_GUI` selects the native debugger or validates rejection.
  No vendor libraries or tools are loaded.
- **Scalable trace loading (partial):** VCD `value_at` uses binary search and
  the waveform canvas culls drawing to the visible viewport; transitions are
  still held in memory with no persistent on-disk index or lazy loading.
- **Multi-database comparisons (partial):** `wave-compare` and the VCD viewer
  compare one baseline against multiple actual VCDs pairwise, reporting totals.

Still **Missing:** vendor integration APIs/interoperability
(Verdi/VIP/Formal/ZeBu), native VPD read/write/live tracking, and
FSDB/FST interoperability. True VPD/FSDB/FST binary formats, a full DVE
Tcl/UCLI interpreter, a setup `.exe` build (ISCC.exe unavailable) and vendor
differential runs remain blockers; accepted flags and placeholder controls are
not counted as implemented features.

## Recommended implementation order / acceptance gates

1. **P0 data integrity and truthful failures:** fix read-mode file handling;
   diagnose unsupported tasks and constructs; propagate runtime failures.
   Convert each audit reproducer into a regression with the correct expectation.
2. **P0 core semantics:** type widths/defaults, independent declarators,
   memory storage, sizing/signedness, scheduler regions, task suspension,
   final/finish/stop lifecycle, timing scale/precision and bounded execution.
3. **Debug/control foundation:** shared command API, real UCLI/Tcl, source
   mapping, breakpoints and persistent force/release; prove GUI and CLI drive
   identical simulator behavior.
4. **Language/verification expansion:** packages/types/interfaces/classes,
   process synchronization, constraints/UVM, full SVA and coverage.
5. **DVE workflows:** reference-layout work, source navigation, linked views,
   sessions, schematics, drivers, memory, waveform fidelity and database support.
6. **Native compiler/performance/integrations:** compiled executable pipeline,
   incremental build, benchmarks and versioned interoperability.

Full support may only be claimed after a named release/edition has a complete
requirements inventory, semantic tests/differential evidence and GUI/workflow
acceptance evidence. Passing a reduced test suite or accepting a switch is
insufficient.
